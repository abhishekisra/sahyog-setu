"""Quiz sessions for every trainer (user 2026-12-04: "quiz session har trainer use kar sake").

Trainer: "Start a quiz session" -> one screen with a QR code and a short code -> participants join from their
own phone without login (name + mobile only) -> the trainer sees who joined and who finished, live, and the
topic-wise result with improvement points as soon as answers come in.

Every attempt made through a session is tied to the session's Training (so the trainer report, the email
report and Insights 360 all count it). The participant gets a separate light account for this session only
(no password, no mobile on the account) -- it can never clash with or open a real Sahyog Setu login. Only a
salted hash, the last 4 digits and (since 2026-12-04, for the FieldOps/MIS beneficiary sync only) the mobile on GuestIdentity are stored.
"""
import hashlib
import hmac
import random
import re
import secrets
from datetime import timedelta
from io import BytesIO

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import QuestionResponse, QuizAttempt, Quizzes, QuizSession, SessionParticipant, Training

SESSION_HOURS = 12
MAX_PEOPLE = 300
GUEST_PREFIX = "qs-"


# ---------------------------------------------------------------- helpers
def _can_start(user):
    return user.is_authenticated and (getattr(user, "user_type", 0) in (1, 3) or user.is_staff or user.is_superuser)


def _owner_ok(user, s):
    return user.is_authenticated and (s.started_by_id == user.id or user.is_staff or user.is_superuser
                                      or getattr(user, "user_type", 0) == 1)


def _ip_hash(request):
    ip = (request.META.get("HTTP_X_REAL_IP") or request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0]
          or request.META.get("REMOTE_ADDR") or "").strip()
    return hashlib.sha256((settings.SECRET_KEY[:16] + ip).encode()).hexdigest()[:32] if ip else "noip"


def _mobile_hash(session_id, mobile):
    return hmac.new(settings.SECRET_KEY.encode(), f"{session_id}:{mobile}".encode(), hashlib.sha256).hexdigest()


def _new_code(quiz):
    letters = re.sub(r"[^A-Z]", "", (quiz.title or "").upper())
    words = [w for w in re.split(r"\W+", (quiz.title or "").upper()) if w and w not in ("AND", "THE", "OF", "FOR", "QUIZ")]
    pre = (words[0][:3] if words else letters[:3]) or "SS"
    for _ in range(30):
        code = f"{pre}-{random.randint(1000, 9999)}"
        if not QuizSession.objects.filter(code=code).exists():
            return code
    return f"{pre}-{secrets.token_hex(3).upper()}"


def _join_url(request, s):
    return request.build_absolute_uri(reverse("quiz_session_join", kwargs={"code": s.code}))


def _languages(quiz):
    from .views import available_languages_for
    return available_languages_for(quiz)[0]


def _t(msg, lang):
    from languages.templatetags.ui import ui_text
    return ui_text(msg, lang or "en")


def _geo():
    from states.models import District, States
    return {"states": [{"id": x.id, "name": x.state} for x in States.objects.order_by("state")],
            "districts": [{"id": d.id, "s": d.state_id, "name": d.name} for d in District.objects.order_by("name")]}


# ---------------------------------------------------------------- trainer: start
def session_new(request):
    if not _can_start(request.user):
        messages.error(request, "Please log in as a trainer to start a quiz session.")
        return redirect(f"{reverse('trainer_login')}?next={reverse('quiz_session_new')}")
    if getattr(request.user, "user_type", 0) == 3 and not (getattr(request.user, "name", "") or "").strip():
        messages.error(request, "Please add your full name first. It is shown to participants and on reports.")
        return redirect("trainer_dashboard")
    quizzes = list(Quizzes.objects.filter(status=True).order_by("title"))
    mine = list(Training.objects.filter(trainer=request.user).select_related("quiz").order_by("-created_at"))
    error = ""
    form = request.POST if request.method == "POST" else {"quiz": request.GET.get("quiz", ""),
                                                            "training": request.GET.get("training", "")}
    if request.method == "POST":
        try:
            s = _create_session(request, quizzes)
            return redirect("quiz_session_live", pk=s.pk)
        except ValueError as e:
            error = str(e)
    recent = (QuizSession.objects.filter(started_by=request.user).select_related("quiz", "training")
              .annotate(n=Count("participants")).order_by("-created_at")[:10])
    return render(request, "custom_admin/quizzes/session_new.html", {
        "quizzes": quizzes, "mine": mine, "error": error, "form": form, "geo": _geo(), "recent": recent,
        "langs": {q.id: [{"code": l["code"], "name": l["name"], "native": l["native_name"]} for l in _languages(q)] for q in quizzes},
        "is_trainer": getattr(request.user, "user_type", 0) == 3,
    })


def _create_session(request, quizzes):
    from states.models import District, States
    p = request.POST
    try:
        quiz = next(q for q in quizzes if str(q.id) == p.get("quiz"))
    except StopIteration:
        raise ValueError("Please choose the quiz.")
    if not quiz.is_live:
        raise ValueError("This quiz is not open right now. Please choose another quiz.")
    st = States.objects.filter(id=p.get("state") or 0).first() if (p.get("state") or "").isdigit() else None
    if not st:
        raise ValueError("Please choose the state.")
    di = District.objects.filter(id=p.get("district") or 0, state=st).first() if (p.get("district") or "").isdigit() else None
    if not di:
        raise ValueError("Please choose the district.")
    village = " ".join((p.get("village") or "").split())[:120]
    tr_val = p.get("training") or "new"
    if tr_val != "new":
        training = Training.objects.filter(id=int(tr_val) if tr_val.isdigit() else 0, quiz=quiz).first()
        if not training or not (training.trainer_id == request.user.id or request.user.is_staff
                                or getattr(request.user, "user_type", 0) == 1):
            raise ValueError("Please choose one of your trainings for this quiz, or 'New training'.")
    else:
        name = " ".join((p.get("training_name") or "").split())[:200]
        if not name:
            from zoneinfo import ZoneInfo
            name = f"{quiz.title} — {village or di.name}, {timezone.localtime(timezone.now(), ZoneInfo('Asia/Kolkata')).strftime('%d %b %Y')}"
        training = Training.objects.create(quiz=quiz, trainer=request.user, name=name)
    langs = {l["code"] for l in _languages(quiz)}
    lang = p.get("lang") if p.get("lang") in langs else "en"
    return QuizSession.objects.create(
        quiz=quiz, training=training, started_by=request.user, code=_new_code(quiz), lang=lang,
        state=st, district=di, village=village, closes_at=timezone.now() + timedelta(hours=SESSION_HOURS))


# ---------------------------------------------------------------- trainer: live screen
def session_live(request, pk):
    s = get_object_or_404(QuizSession.objects.select_related("quiz", "training", "district", "state"), pk=pk)
    if not _owner_ok(request.user, s):
        messages.error(request, "Please log in as the trainer of this session.")
        return redirect("trainer_login")
    return render(request, "custom_admin/quizzes/session_live.html", {
        "s": s, "join_url": _join_url(request, s), "question_count": s.quiz.questions_per_attempt,
    })


def session_qr(request, pk):
    s = get_object_or_404(QuizSession, pk=pk)
    if not _owner_ok(request.user, s):
        return HttpResponse(status=403)
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from PIL import Image, ImageDraw
    w = QrCodeWidget(_join_url(request, s))
    w.qr.make()
    m, n = w.qr.modules, w.qr.moduleCount
    scale, border = 12, 3
    size = (n + border * 2) * scale
    img = Image.new("RGB", (size, size), "white")
    d = ImageDraw.Draw(img)
    for r in range(n):
        for c in range(n):
            if m[r][c]:
                x, y = (c + border) * scale, (r + border) * scale
                d.rectangle([x, y, x + scale - 1, y + scale - 1], fill="black")
    buf = BytesIO()
    img.save(buf, format="PNG")
    resp = HttpResponse(buf.getvalue(), content_type="image/png")
    resp["Cache-Control"] = "private, max-age=3600"
    return resp


def _attempts(s):
    users = list(s.participants.values_list("user_id", flat=True))
    return QuizAttempt.objects.filter(user_id__in=users or [0], quiz=s.quiz, training=s.training, is_demo=False)


def session_report(s):
    """Topic-wise result of this session's finished attempts against all participants of the quiz."""
    from . import insights as I
    done_ids = list(_attempts(s).filter(completed_at__isnull=False).values_list("id", flat=True))
    if not done_ids:
        return None
    ev, attempts, _, _ = I._events(attempt_ids=done_ids)
    qmap = I._questions({e["q"] for e in ev})
    topics = I.topic_table(ev, qmap)
    bev, _, _, _ = I._events(quiz_id=s.quiz_id)
    base_rows = I.topic_table(bev, I._questions({e["q"] for e in bev}))
    base = {t["topic"]: t["pct"] for t in base_rows}
    bn, bo = sum(t["n"] for t in base_rows), sum(t["ok"] for t in base_rows)
    for t in topics:
        t["avg"] = base.get(t["topic"])
        t["action"] = I.action_line(t)
    n = len(ev)
    ok = sum(e["ok"] for e in ev)
    pct = I._pct(ok, n)
    passed = sum(1 for a in attempts if a["passed"])
    tips = []
    weak = [t for t in topics if t["level"] == "weak"]
    for t in weak[:3]:
        tips.append(f"Explain \"{t['topic']}\" again before the group leaves: only {t['pct']}% right."
                    + (f" Many chose \"{t['worst']['top_wrong']}\"; the right answer is \"{t['worst']['right']}\"."
                       if t["worst"].get("top_wrong") else ""))
    rv = [t for t in topics if t["level"] == "revise"]
    if rv:
        tips.append("Quick recap (2 minutes each): " + ", ".join(t["topic"] for t in rv[:4]) + ".")
    if not weak and not rv and topics:
        tips.append("All topics are well understood. Congratulate the group and move to the next module.")
    return {"people": len(attempts), "answers": n, "pct": pct, "base_pct": I._pct(bo, bn),
            "passed": passed, "pass_pct": I._pct(passed, len(attempts)),
            "topics": [{"topic": t["topic"], "n": t["n"], "pct": t["pct"], "avg": t["avg"], "level": t["level"],
                        "label": t["label"], "action": t["action"]} for t in topics], "tips": tips}


def session_live_json(request, pk):
    s = get_object_or_404(QuizSession.objects.select_related("quiz", "training"), pk=pk)
    if not _owner_ok(request.user, s):
        return JsonResponse({"ok": False}, status=403)
    parts = list(s.participants.order_by("joined_at").values("user_id", "name", "mobile_last4", "joined_at"))
    att = {a["user_id"]: a for a in _attempts(s).values("id", "user_id", "completed_at", "percentage", "passed",
                                                          "total_questions")}
    answered = dict(QuestionResponse.objects.filter(attempt_id__in=[a["id"] for a in att.values()] or [0])
                    .values("attempt_id").annotate(n=Count("id")).values_list("attempt_id", "n"))
    per = s.quiz.questions_per_attempt or 10
    rows, joined, playing, done = [], len(parts), 0, 0
    for p in parts:
        a = att.get(p["user_id"])
        if a and a["completed_at"]:
            done += 1
            st, pct = "done", round(a["percentage"] or 0)
        elif a:
            playing += 1
            st, pct = "playing", None
        else:
            st, pct = "joined", None
        rows.append({"name": p["name"], "last4": p["mobile_last4"], "status": st, "pct": pct,
                     "passed": bool(a and a["passed"]),
                     "progress": answered.get(a["id"], 0) if a else 0, "of": (a and a["total_questions"]) or per})
    return JsonResponse({"ok": True, "open": s.is_open, "joined": joined, "playing": playing, "done": done,
                         "rows": rows, "report": session_report(s) if done else None})


@require_POST
def session_close(request, pk):
    s = get_object_or_404(QuizSession, pk=pk)
    if not _owner_ok(request.user, s):
        return HttpResponse(status=403)
    if request.POST.get("reopen") == "1":
        s.closed = False
        s.closes_at = max(s.closes_at, timezone.now() + timedelta(hours=2))
    else:
        s.closed = True
    s.save(update_fields=["closed", "closes_at"])
    return redirect("quiz_session_live", pk=s.pk)


# ---------------------------------------------------------------- participant: join
def session_enter(request):
    """Type the code shown by the trainer."""
    code = re.sub(r"[^A-Z0-9-]", "", (request.GET.get("code") or "").upper())
    if code:
        if "-" not in code and len(code) > 4:
            code = code[:-4] + "-" + code[-4:]
        if QuizSession.objects.filter(code=code).exists():
            return redirect("quiz_session_join", code=code)
        lg = request.GET.get("lang") or "hi"
        return render(request, "custom_admin/quizzes/session_join.html", {"enter": True, "lang": lg, "code": code,
                      "error": _t("This code was not found. Please check it with your trainer.", lg)})
    # 2026-12-04 (user: "session code auto fill, change nahi ho sakta"): no typing -- the open sessions are offered;
    # one open session = its code filled in and locked, several = tap the right one.
    from zoneinfo import ZoneInfo
    now = timezone.now()
    open_ = []
    for x in (QuizSession.objects.filter(closed=False, closes_at__gt=now, created_at__gte=now - timedelta(hours=12))
              .select_related("quiz", "district", "training__trainer").order_by("-created_at")[:20]):
        t = x.training.trainer
        open_.append({"code": x.code, "quiz": x.quiz.title,
                      "place": ", ".join(v for v in (x.village, x.district.name if x.district_id else "") if v),
                      "trainer": (getattr(t, "name", "") or t.get_full_name() or "").strip(),
                      "at": timezone.localtime(x.created_at, ZoneInfo("Asia/Kolkata")).strftime("%H:%M")})
    return render(request, "custom_admin/quizzes/session_join.html",
                  {"enter": True, "open_sessions": open_, "lang": request.GET.get("lang") or "hi"})



# ---------------------------------------------------------------- one guest account per mobile (2026-12-04)
def _is_guest(u):
    return u.is_authenticated and (u.username.startswith(("qs-", "qg-")) or hasattr(u, "guest_identity"))


def _guest_hash(mobile):
    return hmac.new(settings.SECRET_KEY.encode(), f"guest:{mobile}".encode(), hashlib.sha256).hexdigest()


def _guest_for(mobile, name, gender, age, state, district, prefix):
    """The one light account for this mobile: reused for every quiz and session; created the first time."""
    from .models import GuestIdentity
    mh = _guest_hash(mobile)
    gi = GuestIdentity.objects.filter(mobile_hash=mh).select_related("user").first()
    if gi:
        u, changed = gi.user, []
        for f, v in (("gender", gender), ("age", age), ("state", state), ("district", district)):
            if v and not getattr(u, f + ("_id" if f in ("state", "district") else ""), None):
                setattr(u, f, v); changed.append(f)
        if changed:
            u.save(update_fields=changed)
        if not gi.mobile:
            gi.mobile = mobile
            gi.save(update_fields=["mobile"])
        return u, mh
    U = get_user_model()
    try:
        with transaction.atomic():
            u = U(username=f"{prefix}{secrets.token_hex(5)}", user_type=2, first_name=name[:150], name=name,
                  gender=gender, age=age, state=state, district=district, consent_accepted_at=timezone.now())
            u.set_unusable_password()
            u.save()
            GuestIdentity.objects.create(user=u, mobile_hash=mh, mobile_last4=mobile[-4:], mobile=mobile)
    except IntegrityError:
        u = GuestIdentity.objects.get(mobile_hash=mh).user
    return u, mh


def _me(u):
    gi = getattr(u, "guest_identity", None)
    return {"name": u.name or u.first_name, "last4": gi.mobile_last4 if gi else ""}


def _guest_key(u):
    """Per-user key for participant rows when the guest is already logged in (no mobile typed)."""
    gi = getattr(u, "guest_identity", None)
    return gi.mobile_hash if gi else hmac.new(settings.SECRET_KEY.encode(), f"user:{u.id}".encode(), hashlib.sha256).hexdigest()

def session_join(request, code):
    s = QuizSession.objects.select_related("quiz", "training", "training__trainer", "district", "state").filter(
        code=code.upper()).first()
    if not s:
        return render(request, "custom_admin/quizzes/session_join.html", {"enter": True, "lang": "hi", "code": code,
                      "error": _t("This code was not found. Please check it with your trainer.", "hi")}, status=404)
    langs = _languages(s.quiz)
    lang_codes = {l["code"] for l in langs}
    from .views import quiz_lang_pref, quiz_lang_chosen
    show_lang = quiz_lang_pref(request, allowed=lang_codes, default=s.lang if s.lang in lang_codes else "en")
    ctx = {"s": s, "langs": langs, "form": {"lang": show_lang}, "lang": show_lang, "lang_chosen": quiz_lang_chosen(request), "quiz_title": s.quiz.title_for(show_lang),
           "trainer": (s.training.trainer.get_full_name() or getattr(s.training.trainer, "name", "") or "").strip()}
    if not s.is_open:
        ctx["error"] = _t("This quiz session has ended. Please ask your trainer for a new code.", ctx["lang"])
        ctx["closed"] = True
        return render(request, "custom_admin/quizzes/session_join.html", ctx)
    u = request.user
    # admins, and the trainer of THIS session, should not join it as a participant (others may: one account)
    if u.is_authenticated and not u.username.startswith(GUEST_PREFIX) and (
            getattr(u, "user_type", 2) == 1 or u.is_staff or s.training.trainer_id == u.id):
        ctx["error"] = _t("This phone is logged in as a trainer or admin. Please open the link in another browser "
                          "or a private tab, or log out first.", ctx["lang"])
        ctx["blocked"] = True
        return render(request, "custom_admin/quizzes/session_join.html", ctx)
    if request.GET.get("new") == "1" and _is_guest(u):
        from django.contrib.auth import logout
        logout(request)
        u = request.user
    if _is_guest(u) and request.method != "POST":
        ctx["me"] = _me(u)
        return render(request, "custom_admin/quizzes/session_join.html", ctx)
    if _is_guest(u) and request.POST.get("continue") == "1":
        # profile already given once on this phone: one tap, no form
        part = SessionParticipant.objects.filter(session=s, user=u).first()
        if not part:
            if s.participants.count() >= MAX_PEOPLE:
                ctx["error"] = _t("This session is full. Please ask your trainer.", ctx["lang"])
                return render(request, "custom_admin/quizzes/session_join.html", ctx)
            gi = getattr(u, "guest_identity", None)
            part, _ = SessionParticipant.objects.get_or_create(session=s, mobile_hash=_guest_key(u),
                      defaults={"user": u, "name": u.name or u.first_name, "mobile_last4": gi.mobile_last4 if gi else ""})
        from .views import _source_session_key
        request.session[_source_session_key(s.quiz_id)] = "session"
        return redirect(reverse("quiz_take", kwargs={"quiz_id": s.quiz_id}) + f"?lang={show_lang}&training={s.training_id}")
    if request.method != "POST":
        return render(request, "custom_admin/quizzes/session_join.html", ctx)

    p = request.POST
    name = " ".join((p.get("name") or "").split())[:120]
    mobile = re.sub(r"\D", "", p.get("mobile") or "")[-10:]
    gender = p.get("gender") if p.get("gender") in ("female", "male", "other") else None
    try:
        age = int(p.get("age") or 0) or None
    except ValueError:
        age = None
    lang = p.get("lang") if p.get("lang") in lang_codes else s.lang
    ctx["form"] = {"name": name, "mobile": mobile, "gender": gender or "", "age": age or "", "lang": lang}
    err = ""
    if len(name) < 2:
        err = "Please write your full name. It is printed on your certificate."
    elif not re.fullmatch(r"[6-9]\d{9}", mobile):
        err = "Please enter a 10-digit mobile number."
    elif age is not None and not 8 <= age <= 100:
        err = "Please enter your age in years (8 to 100), or leave it empty."
    elif not p.get("consent"):
        err = "Please tick the box to agree, then press Start."
    if err:
        ctx["error"] = _t(err, ctx["lang"])
        return render(request, "custom_admin/quizzes/session_join.html", ctx)

    part = None
    if s.participants.count() >= MAX_PEOPLE:
        ctx["error"] = _t("This session is full. Please ask your trainer.", ctx["lang"])
        return render(request, "custom_admin/quizzes/session_join.html", ctx)
    rk = f"qsjoin:{s.id}:{_ip_hash(request)}"
    n = cache.get(rk, 0)
    if n >= 120:
        ctx["error"] = _t("Too many people joined from this network in a short time. Please wait a few minutes.", ctx["lang"])
        return render(request, "custom_admin/quizzes/session_join.html", ctx)
    cache.set(rk, n + 1, 600)
    user, mh = _guest_for(mobile, name, gender, age, s.state, s.district, GUEST_PREFIX)
    part = SessionParticipant.objects.filter(session=s, user=user).first()
    if not part:
        part, _ = SessionParticipant.objects.get_or_create(session=s, mobile_hash=mh,
                  defaults={"user": user, "name": user.name or name, "mobile_last4": mobile[-4:]})
    user = part.user
    if not (request.user.is_authenticated and request.user.id == user.id):
        login(request, user, backend="accounts.EmailBackEnd.EmailBackEnd")
    from .views import _source_session_key
    request.session[_source_session_key(s.quiz_id)] = "session"
    return redirect(reverse("quiz_take", kwargs={"quiz_id": s.quiz_id}) + f"?lang={lang}&training={s.training_id}")


@require_POST
def trainer_profile(request):
    """Trainer completes their own profile (user 2026-12-04: reports showed 'trainer_87...' instead of a name)."""
    u = request.user
    if not (u.is_authenticated and getattr(u, "user_type", 0) == 3):
        return redirect("trainer_login")
    name = " ".join((request.POST.get("name") or "").split())[:120]
    org = " ".join((request.POST.get("organisation") or "").split())[:200]
    if len(name) < 3:
        messages.error(request, "Please write your full name.")
        return redirect("trainer_dashboard")
    u.name = name
    u.first_name = name[:150]
    u.last_name = ""
    if org:
        u.ngo_shg_name = org
    u.save(update_fields=["name", "first_name", "last_name", "ngo_shg_name"])
    messages.success(request, "Your profile is saved.")
    return redirect("trainer_dashboard")


# ---------------------------------------------------------------- trainer signature (2026-12-04)
SIGN_SALT = "ss-trainer-signature"


def trainer_signature(request):
    """Trainer uploads a signature image. It goes on certificates of their own trainings only after the CEO
    approves it (email with buttons). A new upload replaces the old one and needs approval again."""
    from PIL import Image, ImageOps
    from django.core.files.base import ContentFile
    from .models import TrainerSignature
    u = request.user
    if not (u.is_authenticated and getattr(u, "user_type", 0) == 3):
        return redirect("trainer_login")
    if request.method != "POST":
        return redirect("trainer_dashboard")
    if request.POST.get("remove"):
        TrainerSignature.objects.filter(user=u).delete()
        messages.success(request, "Your signature is removed. Certificates show only the CEO signature.")
        return redirect("trainer_dashboard")
    f = request.FILES.get("sign")
    if not f or f.size > 2 * 1024 * 1024 or not f.name.lower().endswith((".png", ".jpg", ".jpeg")):
        messages.error(request, "Please upload a PNG or JPG photo of your signature (up to 2 MB).")
        return redirect("trainer_dashboard")
    try:
        im = ImageOps.exif_transpose(Image.open(f)).convert("RGBA")
    except Exception:
        messages.error(request, "This file could not be read. Please upload a clear PNG or JPG photo.")
        return redirect("trainer_dashboard")
    im.thumbnail((1600, 1600))
    # white paper -> transparent, then trim to the ink and keep it small
    px = [(r, g, b, 0 if min(r, g, b) > 200 else a) for r, g, b, a in im.getdata()]
    im.putdata(px)
    box = im.getbbox()
    if not box:
        messages.error(request, "No signature was found in the photo. Please sign with a dark pen on white paper.")
        return redirect("trainer_dashboard")
    im = im.crop(box)
    im.thumbnail((900, 300))
    buf = BytesIO()
    im.save(buf, "PNG", optimize=True)
    sig, _ = TrainerSignature.objects.get_or_create(user=u, defaults={"image": ""})
    if sig.image:
        sig.image.delete(save=False)
    sig.image.save(f"trainer-{u.id}-{secrets.token_hex(4)}.png", ContentFile(buf.getvalue()), save=False)
    sig.status, sig.decided_at = "pending", None
    sig.save()
    _mail_ceo_signature(sig)
    messages.success(request, "Your signature is sent for approval. It is printed on certificates after approval.")
    return redirect("trainer_dashboard")


def _mail_ceo_signature(sig):
    import base64
    import logging
    from django.core import signing
    from .trainer_accounts import CEO_EMAIL, SITE, _btn, _send, _wrap
    from django.utils.html import escape
    t = sig.user
    link = lambda a: f"{SITE}{reverse('trainer_signature_decide')}?t=" + signing.dumps({"id": sig.id, "a": a, "v": sig.image.name}, salt=SIGN_SALT)
    try:
        with sig.image.open("rb") as fh:
            img = base64.b64encode(fh.read()).decode()
        _send(CEO_EMAIL, f"Approve a trainer signature: {t.name or t.username}", _wrap(
            f"<p><b>{escape(t.name or t.username)}</b>{(' (' + escape(t.ngo_shg_name) + ')') if t.ngo_shg_name else ''} "
            "uploaded a signature. After approval it is printed as a second signature (next to yours) on the "
            "certificates of this trainer's own trainings.</p>"
            f"<p style='background:#fff;border:1px solid #ddd;padding:10px;display:inline-block'>"
            f"<img src='data:image/png;base64,{img}' alt='Signature' style='max-height:90px;max-width:320px'></p><br>"
            + _btn(link("approve"), "Approve", "#1a8a4f") + _btn(link("reject"), "Reject", "#b3261e")))
    except Exception:
        logging.getLogger(__name__).exception("trainer signature %s: CEO email failed", sig.pk)


def trainer_signature_decide(request):
    from django.core import signing
    from django.http import Http404
    from .models import TrainerSignature
    from .trainer_accounts import LINK_DAYS
    tok = request.POST.get("t") or request.GET.get("t") or ""
    try:
        data = signing.loads(tok, salt=SIGN_SALT, max_age=LINK_DAYS * 86400)
    except signing.SignatureExpired:
        return render(request, "custom_admin/quizzes/trainer_sign_decide.html", {"msg": "This link has expired."})
    except signing.BadSignature:
        raise Http404
    sig = TrainerSignature.objects.select_related("user").filter(pk=data.get("id")).first()
    action = data.get("a")
    if not sig or action not in ("approve", "reject"):
        raise Http404
    ctx = {"sig": sig, "action": action, "t": tok}
    if sig.image.name != data.get("v"):
        ctx["msg"] = "The trainer has uploaded a newer signature since this email. Please use the newest email."
    elif sig.status != "pending":
        ctx["msg"] = f"This signature was already {sig.get_status_display().lower()}."
    elif request.method == "POST":          # opening the link never acts by itself
        sig.status, sig.decided_at = ("approved" if action == "approve" else "rejected"), timezone.now()
        sig.save(update_fields=["status", "decided_at"])
        ctx["done"] = True
    return render(request, "custom_admin/quizzes/trainer_sign_decide.html", ctx)


def trainer_signature_image(request):
    """The trainer's own signature preview (media is not listed publicly)."""
    from .models import TrainerSignature
    u = request.user
    sig = TrainerSignature.objects.filter(user=u).first() if u.is_authenticated else None
    if not sig or not sig.image:
        return HttpResponse(status=404)
    with sig.image.open("rb") as fh:
        return HttpResponse(fh.read(), content_type="image/png")


def trainer_sign_for(trainer):
    """Approved signature context for certificates, or {} (then only the CEO signs)."""
    from .models import TrainerSignature
    from .cert_v2 import _file_data_uri
    if not trainer or getattr(trainer, "user_type", 0) != 3:
        return {}
    sig = TrainerSignature.objects.filter(user=trainer, status="approved").first()
    if not sig or not sig.image:
        return {}
    uri = _file_data_uri(sig.image)
    if not uri:
        return {}
    from .cert_v2 import proper_name
    return {"c_tsig": uri, "c_tname": proper_name(trainer.name or trainer.first_name or "Trainer"),
            "c_torg": trainer.ngo_shg_name or ""}


# ---------------------------------------------------------------- session report (PDF / WhatsApp), 2026-12-04
def _report_token(s):
    return hmac.new(settings.SECRET_KEY.encode(), f"qsreport:{s.id}:{s.code}".encode(), hashlib.sha256).hexdigest()[:20]


def _report_ctx(request, s):
    from django.db.models import Count as _C
    rep = session_report(s)
    gender = dict(s.participants.values("user__gender").annotate(n=_C("id")).values_list("user__gender", "n"))
    t = s.training.trainer
    from zoneinfo import ZoneInfo
    return {"s": s, "rep": rep, "joined": s.participants.count(),
            "women": gender.get("female", 0), "men": gender.get("male", 0),
            "trainer": (getattr(t, "name", "") or t.get_full_name() or "").strip(),
            "org": getattr(t, "ngo_shg_name", "") or "",
            "date": timezone.localtime(s.created_at, ZoneInfo("Asia/Kolkata")),
            "share_url": request.build_absolute_uri(reverse("quiz_session_report_public",
                                                            kwargs={"pk": s.pk, "token": _report_token(s)}))}


def session_report_page(request, pk):
    s = get_object_or_404(QuizSession.objects.select_related("quiz", "training", "training__trainer", "district", "state"), pk=pk)
    if not _owner_ok(request.user, s):
        return redirect("trainer_login")
    return render(request, "custom_admin/quizzes/session_report.html", {**_report_ctx(request, s), "owner": True})


def session_report_public(request, pk, token):
    """Read-only link for WhatsApp: counts and topics only, no names or numbers."""
    s = get_object_or_404(QuizSession.objects.select_related("quiz", "training", "training__trainer", "district", "state"), pk=pk)
    if not hmac.compare_digest(token, _report_token(s)):
        return HttpResponse("This report link is not valid.", status=404)
    resp = render(request, "custom_admin/quizzes/session_report.html", {**_report_ctx(request, s), "owner": False})
    resp["X-Robots-Tag"] = "noindex"
    return resp


# ---------------------------------------------------------------- printable trainer kit, 2026-12-04
def session_poster(request, pk):
    s = get_object_or_404(QuizSession.objects.select_related("quiz", "district"), pk=pk)
    if not _owner_ok(request.user, s):
        return redirect("trainer_login")
    return render(request, "custom_admin/quizzes/trainer_kit.html", {"mode": "poster", "s": s})


def trainer_kit(request):
    if not _can_start(request.user):
        return redirect(f"{reverse('trainer_login')}?next={reverse('trainer_kit')}")
    mode = request.GET.get("print") if request.GET.get("print") in ("cards", "guide") else "home"
    return render(request, "custom_admin/quizzes/trainer_kit.html", {"mode": mode})


# ---------------------------------------------------------------- every quiz's own QR: scan -> quiz, no login (2026-12-04)
def _go_next(request, quiz, lang):
    """Where the no-login path continues: the quiz, or the Jaagruk Champion game when the player came from there
    (sq_next cookie set by quizzes.champion.champion_page, 2026-12-09)."""
    if request.COOKIES.get("sq_next") == "champion":
        return redirect(reverse("champion_page", kwargs={"slug": quiz.slug}) + f"?lang={lang}")
    return redirect(reverse("quiz_take", kwargs={"quiz_id": quiz.id}) + f"?lang={lang}")


def quiz_go(request, slug):
    from states.models import District, States
    from .models import QuizGuest
    quiz = get_object_or_404(Quizzes, slug=slug)
    langs = _languages(quiz)
    lang_codes = {l["code"] for l in langs}
    from .views import quiz_lang_pref, quiz_lang_chosen
    show_lang = quiz_lang_pref(request, allowed=lang_codes, default="hi" if "hi" in lang_codes else "en")
    ctx = {"quiz": quiz, "langs": langs, "lang": show_lang, "form": {"lang": show_lang}, "geo": _geo(), "lang_chosen": quiz_lang_chosen(request), "quiz_title": quiz.title_for(show_lang),
           "landing": reverse("quiz_landing", kwargs={"slug": quiz.slug})}
    if not quiz.status or not quiz.is_live:
        ctx["error"] = _t("This quiz is not available right now.", show_lang)
        ctx["closed"] = True
        return render(request, "custom_admin/quizzes/quiz_go.html", ctx)
    u = request.user
    if request.GET.get("new") == "1" and _is_guest(u):
        from django.contrib.auth import logout
        logout(request)
        u = request.user
    if _is_guest(u) and request.method != "POST":
        ctx["me"] = _me(u)
        return render(request, "custom_admin/quizzes/quiz_go.html", ctx)
    if u.is_authenticated and (not _is_guest(u) or request.POST.get("continue") == "1"):
        # a Sahyog Setu account (or the profile given once before) on this phone: no form again
        if _is_guest(u):
            gi = getattr(u, "guest_identity", None)
            QuizGuest.objects.get_or_create(quiz=quiz, mobile_hash=_guest_key(u),
                defaults={"user": u, "name": u.name or u.first_name, "mobile_last4": gi.mobile_last4 if gi else ""})
            from .views import _source_session_key
            request.session[_source_session_key(quiz.id)] = "qr"
        return _go_next(request, quiz, show_lang)
    if request.method != "POST":
        return render(request, "custom_admin/quizzes/quiz_go.html", ctx)
    p = request.POST
    name = " ".join((p.get("name") or "").split())[:120]
    mobile = re.sub(r"\D", "", p.get("mobile") or "")[-10:]
    gender = p.get("gender") if p.get("gender") in ("female", "male", "other") else None
    try:
        age = int(p.get("age") or 0) or None
    except ValueError:
        age = None
    st = States.objects.filter(id=p.get("state")).first() if (p.get("state") or "").isdigit() else None
    di = District.objects.filter(id=p.get("district"), state=st).first() if st and (p.get("district") or "").isdigit() else None
    ctx["form"] = {"name": name, "mobile": mobile, "gender": gender or "", "age": age or "", "lang": show_lang,
                   "state": st.id if st else "", "district": di.id if di else ""}
    err = ""
    if len(name) < 2:
        err = "Please write your full name. It is printed on your certificate."
    elif not re.fullmatch(r"[6-9]\d{9}", mobile):
        err = "Please enter a 10-digit mobile number."
    elif not st:
        err = "Please choose your state."
    elif not di:   # 2026-12-10 (user: "geo tagging jaruri har jagah"): district is mandatory for every participant
        err = "Please choose the district."
    elif age is not None and not 8 <= age <= 100:
        err = "Please enter your age in years (8 to 100), or leave it empty."
    elif not p.get("consent"):
        err = "Please tick the box to agree, then press Start."
    if err:
        ctx["error"] = _t(err, show_lang)
        return render(request, "custom_admin/quizzes/quiz_go.html", ctx)
    rk = f"qgo:{_ip_hash(request)}"
    n = cache.get(rk, 0)
    if n >= 60:
        ctx["error"] = _t("Too many people joined from this network in a short time. Please wait a few minutes.", show_lang)
        return render(request, "custom_admin/quizzes/quiz_go.html", ctx)
    cache.set(rk, n + 1, 600)
    user, mh = _guest_for(mobile, name, gender, age, st, di, "qg-")
    g = QuizGuest.objects.filter(quiz=quiz, user=user).first() or QuizGuest.objects.get_or_create(
        quiz=quiz, mobile_hash=mh, defaults={"user": user, "name": user.name or name, "mobile_last4": mobile[-4:]})[0]
    if not (request.user.is_authenticated and request.user.id == g.user_id):
        login(request, g.user, backend="accounts.EmailBackEnd.EmailBackEnd")
    from .views import _source_session_key
    request.session[_source_session_key(quiz.id)] = "qr"
    return _go_next(request, quiz, show_lang)


def quiz_go_qr(request, slug):
    """PNG QR of the quiz's no-login link (printable)."""
    quiz = get_object_or_404(Quizzes, slug=slug)
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from PIL import Image, ImageDraw
    w = QrCodeWidget(request.build_absolute_uri(reverse("quiz_go", kwargs={"slug": quiz.slug})))
    w.qr.make()
    m, n = w.qr.modules, w.qr.moduleCount
    scale, border = 12, 3
    size = (n + border * 2) * scale
    img = Image.new("RGB", (size, size), "white")
    d = ImageDraw.Draw(img)
    for r in range(n):
        for c in range(n):
            if m[r][c]:
                x, y = (c + border) * scale, (r + border) * scale
                d.rectangle([x, y, x + scale - 1, y + scale - 1], fill="black")
    buf = BytesIO()
    img.save(buf, format="PNG")
    resp = HttpResponse(buf.getvalue(), content_type="image/png")
    resp["Content-Disposition"] = f'inline; filename="quiz-{quiz.slug}-qr.png"'
    resp["Cache-Control"] = "public, max-age=86400"
    return resp


def quiz_go_poster(request, slug):
    quiz = get_object_or_404(Quizzes, slug=slug)
    return render(request, "custom_admin/quizzes/trainer_kit.html", {"mode": "quizposter", "quiz": quiz})


# ---------------------------------------------------------------- FieldOps link (2026-12-04)
def session_fo_feed(request):
    """One quiz session by code for upliftdata.cloud (Session Report attaches it). Server-to-server, shared key
    SAHYOG_FO_FEED_KEY in X-Feed-Key. Counts and topic results only: no names, mobiles or IP data."""
    import os
    from django.http import Http404
    key = os.environ.get("SAHYOG_FO_FEED_KEY", "")
    if not key or not hmac.compare_digest(request.headers.get("X-Feed-Key", ""), key):
        raise Http404
    code = (request.GET.get("code") or "").strip().upper()[:12]
    s = QuizSession.objects.select_related("quiz", "training", "training__trainer", "district", "state").filter(code=code).first()
    if not s:
        return JsonResponse({"ok": True, "session": None})
    rep = session_report(s)
    from django.db.models import Count as _C
    gender = dict(s.participants.values("user__gender").annotate(n=_C("id")).values_list("user__gender", "n"))
    t = s.training.trainer
    from zoneinfo import ZoneInfo
    return JsonResponse({"ok": True, "session": {
        "code": s.code, "date": timezone.localtime(s.created_at, ZoneInfo("Asia/Kolkata")).date().isoformat(),
        "quiz": s.quiz.title, "training": s.training.name,
        "trainer": (getattr(t, "name", "") or t.get_full_name() or "").strip(),
        "place": ", ".join(x for x in (s.village, s.district.name if s.district_id else "") if x),
        "joined": s.participants.count(), "women": gender.get("female", 0), "men": gender.get("male", 0),
        "finished": rep["people"] if rep else 0, "correctPct": rep["pct"] if rep else None,
        "passPct": rep["pass_pct"] if rep else None,
        "trained75": (_attempts(s).filter(completed_at__isnull=False, percentage__gte=75).count() if rep else 0),
        "topics": [{"topic": x["topic"], "pct": x["pct"], "label": x["label"]} for x in (rep["topics"] if rep else [])][:12],
    }}, json_dumps_params={"ensure_ascii": False})

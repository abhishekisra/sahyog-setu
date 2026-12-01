"""Group Quiz Show (user 2026-12-01: "group se sawal aur group jawab dega, individual nahi";
"group ke naam se certificate banega").

A trainer or admin runs the show from ONE screen (laptop / projector). Groups take turns; each group says its
answer aloud and the host clicks it. If a group answers wrongly, runs out of time or passes, the same question is
offered to the next group for half the points (bonus). Each group has two helps, once per show: 50:50 and Pass.

Rules live on the server: the host screen gets a question WITHOUT its correct option, the server checks the answer
and returns the result, and every turn is kept in GroupQuizShow.log. Certificates are issued in each group's name
with the same certificate design as the individual quiz.
"""
import base64
import random

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.html import escape
from django.views.decorators.http import require_POST

from .models import GroupQuizShow, Questions, Quizzes, Training

LADDER = [100, 200, 300, 500, 1000, 2000, 3000, 5000, 7500, 10000]
MAX_GROUPS = 8
CERT_PREFIX = "SS-GQS-"


# ---------------------------------------------------------------- access
def _is_staffish(user):
    return bool(user.is_staff or user.is_superuser or getattr(user, "user_type", 2) in (1, 3))


def _can_host(user):
    # 2026-12-01 (user chose "Koi bhi logged-in user"): any logged-in participant may run a group show
    return bool(user.is_authenticated)


DAILY_LIMIT = 5   # shows per day for a participant login (trainers/admins unlimited) -- keeps certificate misuse small


def _login_redirect(request):
    return redirect("trainer_login" if getattr(request.user, "user_type", 0) != 1 else "adminLogin")


def _get_show(request, pk):
    show = get_object_or_404(GroupQuizShow.objects.select_related("quiz"), pk=pk)
    u = request.user
    if not (u.is_staff or u.is_superuser or getattr(u, "user_type", 2) == 1 or show.host_id == u.id):
        raise Http404
    return show


# ---------------------------------------------------------------- helpers
def _points(round_no):
    return LADDER[min(round_no, len(LADDER)) - 1]


def _ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def ranking(show):
    """[(rank, group index, score)] -- equal scores share a rank."""
    sc = show.scores()
    order = sorted(range(len(sc)), key=lambda i: (-sc[i], i))
    out, prev, rank = [], None, 0
    for pos, i in enumerate(order, 1):
        if sc[i] != prev:
            rank, prev = pos, sc[i]
        out.append((rank, i, sc[i]))
    return out


def group_stats(show, g):
    asked = [e for e in show.log if e.get("g") == g and e.get("kind") == "main"]
    right = [e for e in asked if e.get("ok")]
    bonus = [e for e in show.log if e.get("g") == g and e.get("kind") == "bonus" and e.get("ok")]
    pct = round(len(right) * 100 / len(asked)) if asked else 0
    return {"asked": len(asked), "right": len(right), "bonus": len(bonus), "pct": pct}


def _question_payload(q, lang, hidden=()):
    return {
        "id": q.id,
        "text": q.text_for(lang),
        "options": [{"n": n, "text": t, "hidden": n in hidden} for n, t in q.options_for(lang)],
    }


def _state_payload(show):
    st, cfg = show.state, show.config
    n = len(show.groups)
    total = cfg["per_group"] * n
    data = {
        "ok": True,
        "groups": [{"name": g["name"]} for g in show.groups],
        "scores": show.scores(),
        "seconds": cfg["seconds"],
        "turn": st["turn"],
        "total": total,
        "phase": st["phase"],
        "finished": bool(show.finished_at),
        "ladder": [_points(r) for r in range(1, cfg["per_group"] + 1)],
        "lang": cfg.get("lang", "en"),
    }
    if st["phase"] == "done" or show.finished_at:
        data["ranking"] = [{"rank": r, "g": i, "score": s} for r, i, s in ranking(show)]
        return data
    q = Questions.objects.get(id=st["order"][st["turn"]])
    data.update({
        "round": st["turn"] // n + 1,
        "group": st["turn"] % n,
        "answering": st.get("bonus_group", st["turn"] % n) if st["phase"] == "bonus" else st["turn"] % n,
        "points": _points(st["turn"] // n + 1),
        "question": _question_payload(q, cfg.get("lang", "en"), st.get("hidden", [])),
        "lifelines": {k: (k not in st["used"].get(str(st["turn"] % n), [])) for k in ("5050", "pass")},
    })
    if st["phase"] == "bonus":
        data["first_choice"] = st.get("first_choice")
    if st["phase"] == "reveal":
        data["reveal"] = st["reveal"]
        data["explanation"] = q.explanation_for(cfg.get("lang", "en"))
    return data


# ---------------------------------------------------------------- pages
@login_required
def show_home(request):
    if not _can_host(request.user):
        return _login_redirect(request)
    from .views import available_languages_for
    quizzes = list(Quizzes.objects.filter(status=True).order_by("title"))
    langs = {q.id: available_languages_for(q)[0] for q in quizzes}
    trainings = Training.objects.filter(trainer=request.user).select_related("quiz") if getattr(request.user, "user_type", 0) == 3 else []
    mine = GroupQuizShow.objects.select_related("quiz")
    if not (request.user.is_staff or request.user.is_superuser or getattr(request.user, "user_type", 0) == 1):
        mine = mine.filter(host=request.user)
    error = ""
    if request.method == "POST":
        try:
            show = _create(request)
            return redirect("group_show_host", pk=show.pk)
        except ValueError as e:
            error = str(e)
    return render(request, "custom_admin/quizzes/group_show_home.html", {
        "quizzes": quizzes, "langs": langs, "trainings": trainings, "shows": mine[:30], "error": error,
        "form": request.POST if request.method == "POST" else {"quiz": request.GET.get("quiz", "")},
        "is_staffish": _is_staffish(request.user),
    })


def _create(request):
    p = request.POST
    if not _is_staffish(request.user):
        since = timezone.now() - timezone.timedelta(days=1)
        if GroupQuizShow.objects.filter(host=request.user, created_at__gte=since).count() >= DAILY_LIMIT:
            raise ValueError(f"You can start up to {DAILY_LIMIT} group shows in a day. Please try again tomorrow.")
    try:
        quiz = Quizzes.objects.get(id=int(p.get("quiz") or 0), status=True)
    except (Quizzes.DoesNotExist, ValueError):
        raise ValueError("Please choose a quiz.")
    names = []
    for line in (p.get("groups") or "").splitlines():
        line = " ".join(line.split())[:80]
        if line and line.lower() not in [x.lower() for x in names]:
            names.append(line)
    if not 2 <= len(names) <= MAX_GROUPS:
        raise ValueError(f"Enter between 2 and {MAX_GROUPS} group names, one per line.")
    try:
        per_group = max(1, min(int(p.get("per_group") or 5), len(LADDER)))
        seconds = max(10, min(int(p.get("seconds") or 30), 120))
    except ValueError:
        raise ValueError("Questions per group and seconds must be numbers.")
    ids = list(Questions.objects.filter(quiz=quiz).values_list("id", flat=True))
    if len(ids) < len(names):
        raise ValueError("This quiz does not have enough questions for that many groups.")
    per_group = min(per_group, len(ids) // len(names))
    random.shuffle(ids)
    from .views import available_languages_for
    lang = p.get("lang") or "en"
    if lang != "en" and lang not in available_languages_for(quiz)[1]:
        lang = "en"
    training = None
    if p.get("training"):
        training = Training.objects.filter(id=p.get("training"), trainer=request.user, quiz=quiz).first()
    return GroupQuizShow.objects.create(
        quiz=quiz, host=request.user, training=training,
        title=" ".join((p.get("title") or "").split())[:200], place=" ".join((p.get("place") or "").split())[:200],
        groups=[{"name": n} for n in names],
        config={"per_group": per_group, "seconds": seconds, "lang": lang},
        state={"order": ids[: per_group * len(names)], "turn": 0, "phase": "ask", "used": {}, "hidden": []},
    )


@login_required
def show_host(request, pk):
    show = _get_show(request, pk)
    if show.finished_at:
        return redirect("group_show_result", pk=show.pk)
    return render(request, "custom_admin/quizzes/group_show_host.html", {"show": show})


@login_required
def show_state(request, pk):
    return JsonResponse(_state_payload(_get_show(request, pk)))


@login_required
@require_POST
def show_act(request, pk):
    import json
    try:
        body = json.loads(request.body or b"{}")
    except ValueError:
        body = {}
    action = str(body.get("action") or "")
    with transaction.atomic():
        show = _get_show(request, pk)
        show = GroupQuizShow.objects.select_for_update().get(pk=show.pk)
        if show.finished_at:
            return JsonResponse(_state_payload(show))
        st, n = show.state, len(show.groups)
        g = st["turn"] % n
        q = Questions.objects.get(id=st["order"][st["turn"]]) if st["phase"] != "done" else None
        pts = _points(st["turn"] // n + 1)
        now = timezone.now().isoformat(timespec="seconds")

        def next_group():
            return (g + 1) % n

        if action == "5050" and st["phase"] == "ask" and "5050" not in st["used"].get(str(g), []):
            wrong = [k for k in (1, 2, 3, 4) if k != q.correct_option]
            st["hidden"] = random.sample(wrong, 2)
            st["used"].setdefault(str(g), []).append("5050")
        elif action in ("answer", "timeout", "pass") and st["phase"] in ("ask", "bonus"):
            if action == "pass" and (st["phase"] != "ask" or "pass" in st["used"].get(str(g), [])):
                return JsonResponse({"ok": False, "error": "Pass is not available."}, status=400)
            choice = None
            if action == "answer":
                try:
                    choice = int(body.get("choice"))
                except (TypeError, ValueError):
                    return JsonResponse({"ok": False, "error": "Choose an answer."}, status=400)
                if choice not in (1, 2, 3, 4) or choice in st.get("hidden", []):
                    return JsonResponse({"ok": False, "error": "Choose an answer."}, status=400)
            ok = choice == q.correct_option
            if st["phase"] == "ask":
                if action == "pass":
                    st["used"].setdefault(str(g), []).append("pass")
                show.log.append({"g": g, "q": q.id, "round": st["turn"] // n + 1, "choice": choice, "ok": ok,
                                 "points": pts if ok else 0, "kind": "main", "life": action if action == "pass" else None,
                                 "at": now})
                if ok or n < 2:
                    st.update(phase="reveal", reveal={"correct": q.correct_option, "choice": choice, "ok": ok, "by": g,
                                                      "points": pts if ok else 0})
                else:
                    st.update(phase="bonus", bonus_group=next_group(), first_choice=choice)
            else:  # bonus
                bg = st.get("bonus_group", next_group())
                if action == "pass":
                    action = "timeout"
                bp = pts // 2
                show.log.append({"g": bg, "q": q.id, "round": st["turn"] // n + 1, "choice": choice, "ok": ok,
                                 "points": bp if ok else 0, "kind": "bonus", "life": None, "at": now})
                st.update(phase="reveal", reveal={"correct": q.correct_option, "choice": choice, "ok": ok, "by": bg,
                                                  "points": bp if ok else 0, "bonus": True,
                                                  "first_choice": st.get("first_choice")})
        elif action == "skip_bonus" and st["phase"] == "bonus":
            st.update(phase="reveal", reveal={"correct": q.correct_option, "choice": None, "ok": False, "by": None,
                                              "points": 0, "first_choice": st.get("first_choice")})
        elif action == "next" and st["phase"] == "reveal":
            st["turn"] += 1
            for k in ("reveal", "bonus_group", "first_choice"):
                st.pop(k, None)
            st["hidden"] = []
            if st["turn"] >= len(st["order"]):
                st["phase"] = "done"
                show.finished_at = timezone.now()
            else:
                st["phase"] = "ask"
        elif action == "finish":
            st["phase"] = "done"
            show.finished_at = timezone.now()
        else:
            return JsonResponse({"ok": False, "error": "That step is not available now."}, status=400)
        show.state = st
        show.save(update_fields=["state", "log", "finished_at"])
    return JsonResponse(_state_payload(show))


@login_required
def show_result(request, pk):
    show = _get_show(request, pk)
    rows = []
    for rank, i, score in ranking(show):
        rows.append({"rank": rank, "rank_text": _ordinal(rank), "g": i, "name": show.groups[i]["name"], "score": score,
                     **group_stats(show, i), "cert_id": cert_id(show, i)})
    return render(request, "custom_admin/quizzes/group_show_result.html", {"show": show, "rows": rows})


# ---------------------------------------------------------------- certificates
def cert_id(show, g):
    return f"{CERT_PREFIX}{show.pk:04d}-{g + 1}"


def parse_cert_id(cid):
    """'SS-GQS-0007-2' -> (show, group index) or (None, None)."""
    if not str(cid or "").startswith(CERT_PREFIX):
        return None, None
    try:
        sid, g = cid[len(CERT_PREFIX):].split("-")
        show = GroupQuizShow.objects.select_related("quiz").get(pk=int(sid), finished_at__isnull=False)
        g = int(g) - 1
        if not 0 <= g < len(show.groups):
            return None, None
        return show, g
    except (ValueError, GroupQuizShow.DoesNotExist):
        return None, None


def _position(rank, n_groups):
    if rank == 1:
        return "Winner", "DISTINCTION"
    if rank <= 3:
        return f"{_ordinal(rank)} Place", "MERIT"
    return "Participant", "PASS"


def certificate_context_group(show, g):
    from .cert_v2 import VERIFY_BASE, _file_data_uri, _qr_data_uri, _role
    quiz = show.quiz
    rank = next(r for r, i, s in ranking(show) if i == g)
    position, grade = _position(rank, len(show.groups))
    cid = cert_id(show, g)
    where = f" at {escape(show.place)}" if show.place else ""
    if rank == 1:
        tail = "and is hereby awarded this certificate as the <b>winning team</b>."
    else:
        tail = "and is hereby awarded this certificate in recognition of the team's achievement."
    body = (f"participated as a team in the <b>{escape(quiz.title)}</b> Group Quiz Show conducted through Sahyog Setu"
            f"{where},<br>{tail}")
    return {
        "c_name": show.groups[g]["name"],
        "c_quiz": quiz.title,
        "c_group": True,
        "c_group_body": body,
        "c_points": show.scores()[g],
        "c_position": position,
        "c_score": group_stats(show, g)["pct"],
        "c_grade": grade,
        "c_date": (show.finished_at or timezone.now()).strftime("%d %b %Y"),
        "c_id": cid,
        "c_verify_text": "sahyogsetu.in/certificate/verify/" + cid,
        "c_qr": _qr_data_uri(VERIFY_BASE + cid + "/"),
        "c_logo_left": _file_data_uri(quiz.logo_1),
        "c_logo_right": _file_data_uri(quiz.logo_2),
        "c_sig1": _file_data_uri(quiz.authority1_sign_image),
        "c_sig2": _file_data_uri(quiz.authority2_sign_image),
        "c_auth1_name": quiz.authority1_name or "Authorized Signatory",
        "c_auth1_role": _role(quiz.authority1_designation),
        "c_auth2_name": quiz.authority2_name or "Authorized Signatory",
        "c_auth2_role": _role(quiz.authority2_designation),
    }


def _group_jpeg(show, g, scale=2.6, quality=90):
    from .cert_v2 import _cached, _shoot
    html = render_to_string("custom_admin/quizzes/_cert_standalone.html", certificate_context_group(show, g))
    return _cached(f"gqs{show.pk}-{g}", f"cert{scale}q{quality}", html, "jpg",
                   lambda: _shoot(html, ".cert", {"width": 1200, "height": 850}, scale, quality))


@login_required
def show_certificate(request, pk, g, fmt):
    show = _get_show(request, pk)
    g = int(g) - 1
    if not show.finished_at or not 0 <= g < len(show.groups):
        raise Http404
    jpeg = _group_jpeg(show, g)
    safe = "".join(c if c.isalnum() else "_" for c in show.groups[g]["name"])[:40] or "group"
    if fmt == "pdf":
        from io import BytesIO
        from PIL import Image
        from .cert_v2 import _cached

        def build():
            img = Image.open(BytesIO(jpeg)).convert("RGB")
            buf = BytesIO()
            img.save(buf, format="PDF", resolution=img.width / (297 / 25.4), title=f"Certificate {cert_id(show, g)}")
            return buf.getvalue()
        data, ctype, ext = _cached(f"gqs{show.pk}-{g}", "pdf", jpeg, "pdf", build), "application/pdf", "pdf"
    else:
        data, ctype, ext = jpeg, "image/jpeg", "jpg"
    resp = HttpResponse(data, content_type=ctype)
    resp["Content-Disposition"] = f'attachment; filename="Certificate_{safe}.{ext}"'
    resp["Cache-Control"] = "no-store"
    return resp

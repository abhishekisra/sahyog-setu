"""Trainers make their own quiz (user 2026-12-04: "trainer ko quiz upload ka link bhi do, but bina approval ke
live nahi"). The quiz is saved switched off (status=False). The CEO gets an email with Approve / Reject buttons
(same signed-link pattern as trainer sign-up); only Approve switches the quiz on. Until then nobody can take it.
"""
import csv
import io
import logging

from django.contrib import messages
from django.core import signing
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape

from .models import Questions, Quizzes, QuizSubmission
from .question_import import parse_upload, validate_rows
from .trainer_accounts import CEO_EMAIL, LINK_DAYS, SITE, _btn, _send, _wrap

log = logging.getLogger(__name__)
SALT = "ss-trainer-quiz-approval"
MIN_Q, MAX_Q = 10, 200
COPY_FIELDS = ("logo_1", "logo_2", "authority1_name", "authority1_designation", "authority1_sign_image",
               "authority2_name", "authority2_designation", "authority2_sign_image", "certificate_text")


def _trainer(request):
    u = request.user
    return u if u.is_authenticated and getattr(u, "user_type", 0) == 3 else None


def _template_quiz():
    """Logos, signatures and certificate wording come from Uplift's own live quiz (the CEO sees this in the email)."""
    return Quizzes.objects.filter(status=True, submission__isnull=True).exclude(logo_1="").order_by("id").first()


def sample_csv(request):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["question", "option_1", "option_2", "option_3", "option_4", "correct_option", "explanation", "topic",
                "level", "practical"])
    w.writerow(["How many members can an SHG usually have?", "2 to 5", "10 to 20", "50 to 60", "100 or more", "B",
                "An SHG usually has 10 to 20 members.", "SHG Basics", "easy", "no"])
    w.writerow(["Savita took an SHG loan of ₹2,000 at 1% interest a month. What is the interest for 6 months?",
                "₹12", "₹120", "₹200", "₹1,200", "B", "1% of ₹2,000 = ₹20 a month; 6 months = ₹120.",
                "Internal Loans", "hard", "yes"])
    resp = HttpResponse("﻿" + buf.getvalue(), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="sahyog-quiz-questions-template.csv"'
    return resp


def _typed_rows(P):
    rows = []
    qs = P.getlist("q_text")
    for i, q in enumerate(qs):
        get = lambda k: (P.getlist(k)[i] if i < len(P.getlist(k)) else "")
        if not (q or "").strip():
            continue
        rows.append({"question": q, "option_1": get("q_o1"), "option_2": get("q_o2"), "option_3": get("q_o3"),
                     "option_4": get("q_o4"), "correct_option": get("q_ok"), "explanation": get("q_ex"),
                     "topic": get("q_topic"), "level": get("q_level"), "practical": get("q_prac")})
    return rows


def my_quizzes(request):
    t = _trainer(request)
    if not t:
        return redirect(f"{reverse('trainer_login')}?next={reverse('trainer_quizzes')}")
    subs = (QuizSubmission.objects.filter(submitted_by=t).select_related("quiz").order_by("-created_at"))
    rows = [{"s": s, "n": s.quiz.questions.count()} for s in subs]
    return render(request, "custom_admin/quizzes/trainer_quizzes.html", {"rows": rows, "mode": "list"})


def new_quiz(request):
    t = _trainer(request)
    if not t:
        return redirect(f"{reverse('trainer_login')}?next={reverse('trainer_quiz_new')}")
    ctx = {"mode": "new", "f": {}, "errors": []}
    if request.method != "POST":
        return render(request, "custom_admin/quizzes/trainer_quizzes.html", ctx)
    P = request.POST
    f = {"title": " ".join((P.get("title") or "").split())[:200], "description": (P.get("description") or "").strip()[:2000],
         "per_attempt": P.get("per_attempt") or "10", "minutes": P.get("minutes") or "10"}
    ctx["f"] = f
    errors = []
    if len(f["title"]) < 5:
        errors.append("Please write a clear quiz title (at least 5 letters).")
    elif Quizzes.objects.filter(title__iexact=f["title"]).exists():
        errors.append("A quiz with this title already exists. Please choose another title.")
    try:
        per = max(5, min(int(f["per_attempt"]), 50))
        minutes = max(2, min(int(f["minutes"]), 60))
    except ValueError:
        per, minutes = 10, 10
    raw = []
    up = request.FILES.get("file")
    if up:
        if up.size > 2 * 1024 * 1024 or not up.name.lower().endswith((".csv", ".xlsx")):
            errors.append("Please upload a .csv or .xlsx file (up to 2 MB).")
        else:
            try:
                raw = parse_upload(up)
            except Exception:
                errors.append("The file could not be read. Please use the template.")
    raw += _typed_rows(P)
    clean, row_err, warns = validate_rows(raw, set()) if raw else ([], [], [])
    errors += [(f"Row {r}: {m}" if r else m) for r, m in row_err]
    if not errors and len(clean) < MIN_Q:
        errors.append(f"Please add at least {MIN_Q} questions (you have {len(clean)}).")
    if len(clean) > MAX_Q:
        errors.append(f"Please keep it to {MAX_Q} questions or fewer.")
    if not P.get("confirm"):
        errors.append("Please tick the box to confirm the questions are correct and in formal English.")
    tmpl = _template_quiz()
    if not tmpl:
        errors.append("Quiz creation is not available right now. Please contact Uplift.")
    if errors:
        ctx["errors"] = errors
        return render(request, "custom_admin/quizzes/trainer_quizzes.html", ctx)
    with transaction.atomic():
        q = Quizzes(title=f["title"], description=f["description"], status=False, quiz_time=minutes,
                    questions_per_attempt=min(per, len(clean)), pass_threshold=60, one_attempt_only=True,
                    group_enabled=False, pretest_enabled=False)
        for k in COPY_FIELDS:
            setattr(q, k, getattr(tmpl, k))
        q.save()
        Questions.objects.bulk_create([Questions(quiz=q, **r) for r in clean])
        sub = QuizSubmission.objects.create(quiz=q, submitted_by=t, status="pending", submitted_at=timezone.now())
    _mail_ceo(sub, len(clean), tmpl)
    messages.success(request, "Your quiz is sent for approval. It goes live only after approval; you will get an email.")
    return redirect("trainer_quizzes")


def _mail_ceo(sub, n, tmpl):
    t = sub.submitted_by
    link = lambda a: f"{SITE}{reverse('trainer_quiz_decide')}?t=" + signing.dumps({"id": sub.id, "a": a}, salt=SALT)
    sample = list(sub.quiz.questions.all()[:5])
    qhtml = "".join(f"<li>{escape(x.question)}<br><span style='color:#14663b'>Right answer: "
                    f"{escape(getattr(x, f'option_{x.correct_option}'))}</span></li>" for x in sample)
    try:
        _send(CEO_EMAIL, f"Approve a trainer quiz: {sub.quiz.title}", _wrap(
            f"<p><b>{escape(t.name or t.username)}</b>{(' (' + escape(t.ngo_shg_name) + ')') if t.ngo_shg_name else ''} "
            f"made a new quiz on Sahyog Setu. It is <b>not live</b> until you approve it.</p>"
            f"<p><b>{escape(sub.quiz.title)}</b><br>{escape(sub.quiz.description or '')}<br>{n} questions · "
            f"{sub.quiz.questions_per_attempt} per attempt · {sub.quiz.quiz_time} minutes</p>"
            f"<p>First questions:</p><ol>{qhtml}</ol>"
            f"<p style='color:#777'>The certificate will use the logos and signatures of \"{escape(tmpl.title)}\". "
            f"The Approve page shows all questions before you confirm.</p>"
            + _btn(link("approve"), "Approve", "#1a8a4f") + _btn(link("reject"), "Reject", "#b3261e")))
    except Exception:
        log.exception("trainer quiz %s: CEO email failed", sub.pk)


def quiz_decide(request):
    tok = request.POST.get("t") or request.GET.get("t") or ""
    try:
        data = signing.loads(tok, salt=SALT, max_age=LINK_DAYS * 86400)
    except signing.SignatureExpired:
        return render(request, "custom_admin/quizzes/trainer_quizzes.html",
                      {"mode": "decide", "msg": "This link has expired. Please switch the quiz on from the admin panel."})
    except signing.BadSignature:
        raise Http404
    sub = QuizSubmission.objects.select_related("quiz", "submitted_by").filter(pk=data.get("id")).first()
    action = data.get("a")
    if not sub or action not in ("approve", "reject"):
        raise Http404
    ctx = {"mode": "decide", "sub": sub, "action": action, "t": tok, "questions": sub.quiz.questions.all()}
    if sub.status != "pending":
        ctx["msg"] = f"This quiz was already {sub.get_status_display().lower()}."
        return render(request, "custom_admin/quizzes/trainer_quizzes.html", ctx)
    if request.method != "POST":
        # opening the link never acts by itself
        return render(request, "custom_admin/quizzes/trainer_quizzes.html", ctx)
    note = (request.POST.get("note") or "").strip()[:500]
    with transaction.atomic():
        sub = QuizSubmission.objects.select_for_update().select_related("quiz").get(pk=sub.pk)
        if sub.status != "pending":
            ctx["msg"] = f"This quiz was already {sub.get_status_display().lower()}."
            return render(request, "custom_admin/quizzes/trainer_quizzes.html", ctx)
        sub.status = "approved" if action == "approve" else "rejected"
        sub.note, sub.decided_at = note, timezone.now()
        sub.save()
        if action == "approve":
            sub.quiz.status = True
            sub.quiz.save(update_fields=["status"])
    t = sub.submitted_by
    if t.email:
        try:
            if action == "approve":
                _send(t.email, f"Your quiz is live: {sub.quiz.title}", _wrap(
                    f"<p>Dear {escape(t.name or '')},</p><p>Your quiz <b>{escape(sub.quiz.title)}</b> is approved and live. "
                    "Start a quiz session from your trainer page, or print its QR poster.</p>"
                    + _btn(f"{SITE}{reverse('trainer_quizzes')}", "My quizzes", "#1a8a4f")))
            else:
                _send(t.email, f"Your quiz was not approved: {sub.quiz.title}", _wrap(
                    f"<p>Dear {escape(t.name or '')},</p><p>Your quiz <b>{escape(sub.quiz.title)}</b> was not approved."
                    + (f"</p><p>Note: {escape(note)}" if note else "") +
                    "</p><p>You can delete it, correct the questions and send a new one from your trainer page.</p>"))
        except Exception:
            log.exception("trainer quiz %s: trainer email failed", sub.pk)
    ctx.update({"sub": sub, "done": True})
    return render(request, "custom_admin/quizzes/trainer_quizzes.html", ctx)


def delete_quiz(request, pk):
    """A trainer may remove their own quiz while it is not live (pending or rejected) and nobody took it."""
    t = _trainer(request)
    if not t or request.method != "POST":
        return redirect("trainer_quizzes")
    sub = get_object_or_404(QuizSubmission.objects.select_related("quiz"), pk=pk, submitted_by=t)
    if sub.status == "approved" or sub.quiz.status or sub.quiz.attempts.exists():
        messages.error(request, "A live quiz cannot be deleted. Please contact Uplift.")
    else:
        sub.quiz.delete()
        messages.success(request, "The quiz is deleted.")
    return redirect("trainer_quizzes")

"""Trainer self sign-up with CEO approval by email, trainers adding their own trainings, and the weak-topic
report emailed to the trainer (user 2026-12-01: "trainer ke mail par report jaye", "trainer bhi quiz mein apna
account banaye", chose "Aapki manzoori ke baad").

Approval links follow the MIS pattern: a signed, time-limited token (9 days); opening the link shows the
application and posts the decision from the page, never on a plain GET.
"""
import datetime
import hashlib
import logging
import re

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.hashers import check_password, make_password
from django.core import signing
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape
from django.views.decorators.http import require_POST

from accounts.models import User
from .models import Quizzes, Training, TrainerApplication, TrainerReportMail

log = logging.getLogger(__name__)

CEO_EMAIL = "aabhishek218@gmail.com"     # internal approvals go to the CEO's own inbox (user rule 2026-12-01)
SITE = "https://sahyogsetu.in"
SALT = "ss-trainer-approval"
LINK_DAYS = 9
DAILY_LIMIT = 3                           # applications per network per day
MOBILE_RE = re.compile(r"^[6-9]\d{9}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


def _ip_hash(request):
    ip = (request.META.get("HTTP_X_REAL_IP") or request.META.get("REMOTE_ADDR") or "").strip()
    return hashlib.sha256(("trainer-signup|" + ip + "|" + settings.SECRET_KEY[:16]).encode()).hexdigest()


def _send(to, subject, html):
    text = re.sub(r"<[^>]+>", "", html.replace("<br>", "\n").replace("</p>", "\n\n"))
    msg = EmailMultiAlternatives(subject, text, settings.DEFAULT_FROM_EMAIL or settings.EMAIL_HOST_USER, [to])
    msg.attach_alternative(html, "text/html")
    msg.send()


def _wrap(body):
    return ('<div style="font-family:Arial,sans-serif;font-size:14px;color:#17281f;max-width:620px">'
            '<div style="font-size:18px;font-weight:700;margin-bottom:12px">Sahyog Setu</div>' + body +
            '<p style="color:#777;font-size:12px;margin-top:24px">This is an automatic message from Sahyog Setu.</p></div>')


def _btn(url, label, color):
    return (f'<a href="{escape(url)}" style="display:inline-block;padding:10px 22px;margin:0 8px 8px 0;border-radius:8px;'
            f'background:{color};color:#fff;text-decoration:none;font-weight:700">{label}</a>')


# ---------------------------------------------------------------- sign-up

def _is_light_guest(u):
    return u.username.startswith(("qs-", "qg-")) or hasattr(u, "guest_identity")


def trainer_signup(request):
    """2026-12-04 (user: "trainer aur user ke account mein sirf ye antar"; chose ONE account + ONE login):
    a trainer is a normal Sahyog Setu account with trainer tools added. Anybody logged in to their own
    account asks "Become a trainer" here; the CEO approves by email; the same account then gets the trainer
    tools (quiz upload, signature, own session reports). No separate trainer password or login."""
    u = request.user
    if u.is_authenticated and getattr(u, "user_type", 0) == 3:
        return redirect("trainer_dashboard")
    here = reverse("trainer_signup")
    if not u.is_authenticated or _is_light_guest(u):
        return render(request, "custom_admin/quizzes/trainer_signup.html", {"mode": "login", "next": here})
    if getattr(u, "user_type", 2) != 2:
        return render(request, "custom_admin/quizzes/trainer_signup.html", {"mode": "admin"})
    pending = TrainerApplication.objects.filter(user=u, status="pending").first()
    if pending:
        return render(request, "custom_admin/quizzes/trainer_signup.html", {"mode": "pending", "app": pending})
    quizzes = list(Quizzes.objects.filter(status=True, submission__isnull=True).order_by("title").values("id", "title"))
    full_name = (u.get_full_name() or u.name or "").strip()
    ctx = {"mode": "form", "quizzes": quizzes, "errors": [], "need_email": not (u.email or "").strip(),
           "f": {"name": full_name, "organisation": u.ngo_shg_name or "", "topics": []}}
    if request.method != "POST":
        return render(request, "custom_admin/quizzes/trainer_signup.html", ctx)
    P = request.POST
    f = {k: " ".join((P.get(k) or "").split()) for k in ("name", "organisation", "place", "email")}
    f["experience"] = (P.get("experience") or "").strip()
    f["topics"] = [t for t in P.getlist("topics") if t.isdigit()]
    ctx["f"] = f
    email = (u.email or "").strip() or f["email"]
    errors = []
    if P.get("website"):
        return render(request, "custom_admin/quizzes/trainer_signup_done.html", {})
    if len(f["name"]) < 3:
        errors.append("Please enter your full name.")
    if not EMAIL_RE.match(email):
        errors.append("Please enter a valid email address. Your training reports will be sent to it.")
    elif ctx["need_email"] and User.objects.filter(email__iexact=email).exclude(pk=u.pk).exists():
        errors.append("This email is already used by another account. Please write a different email.")
    if not f["topics"]:
        errors.append("Please choose at least one training topic.")
    if not P.get("agree"):
        errors.append("Please confirm that the details are correct.")
    iph = _ip_hash(request)
    if not errors and TrainerApplication.objects.filter(
            ip_hash=iph, created_at__gte=timezone.now() - datetime.timedelta(days=1)).count() >= DAILY_LIMIT:
        errors.append("Too many requests from this network today. Please try again tomorrow.")
    if errors:
        ctx["errors"] = errors
        return render(request, "custom_admin/quizzes/trainer_signup.html", ctx)
    titles = dict((str(q["id"]), q["title"]) for q in quizzes)
    app = TrainerApplication.objects.create(
        user=u, name=f["name"][:120], mobile=(u.mobile or "")[:15], email=email[:255],
        organisation=f["organisation"][:200], place=f["place"][:200], experience=f["experience"][:2000],
        topics=", ".join(titles[t] for t in f["topics"] if t in titles)[:500], password_hash="", ip_hash=iph)
    try:
        _mail_ceo(app)
    except Exception:
        log.exception("trainer application %s: CEO email failed", app.pk)
    return render(request, "custom_admin/quizzes/trainer_signup_done.html", {})


def _token(app, action):
    return signing.dumps({"id": app.pk, "a": action}, salt=SALT)


def _mail_ceo(app):
    link = lambda a: f"{SITE}{reverse('trainer_application_decide')}?t={_token(app, a)}"
    rows = "".join(f"<tr><td style='padding:4px 12px 4px 0;color:#666'>{k}</td><td><b>{escape(v or '-')}</b></td></tr>"
                   for k, v in (("Name", app.name), ("Mobile", app.mobile), ("Email", app.email),
                                ("Organisation", app.organisation), ("Place", app.place), ("Topics", app.topics),
                                ("Experience", app.experience)))
    _send(CEO_EMAIL, f"Trainer account request: {app.name}", _wrap(
        f"<p>A new trainer has asked for a Sahyog Setu trainer account. Nothing is created until you approve.</p>"
        f"<table style='font-size:14px;margin-bottom:16px'>{rows}</table>"
        + _btn(link("approve"), "Approve", "#1a8a4f") + _btn(link("reject"), "Reject", "#b03a2e") +
        f"<p style='color:#777;font-size:12px'>These buttons work for {LINK_DAYS} days.</p>"))


def trainer_application_decide(request):
    t = request.POST.get("t") or request.GET.get("t") or ""
    try:
        data = signing.loads(t, salt=SALT, max_age=LINK_DAYS * 86400)
    except signing.SignatureExpired:
        return render(request, "custom_admin/quizzes/trainer_decide.html", {"msg": "This link has expired. Please approve from the admin panel."})
    except signing.BadSignature:
        raise Http404
    app = TrainerApplication.objects.filter(pk=data.get("id")).first()
    action = data.get("a")
    if not app or action not in ("approve", "reject"):
        raise Http404
    if app.status != "pending":
        return render(request, "custom_admin/quizzes/trainer_decide.html",
                      {"app": app, "msg": f"This request was already {app.get_status_display().lower()}."})
    if request.method != "POST":
        # Opening the link never acts by itself: the page shows the request and posts the decision.
        return render(request, "custom_admin/quizzes/trainer_decide.html", {"app": app, "action": action, "t": t})
    with transaction.atomic():
        app = TrainerApplication.objects.select_for_update().get(pk=app.pk)
        if app.status != "pending":
            return render(request, "custom_admin/quizzes/trainer_decide.html",
                          {"app": app, "msg": f"This request was already {app.get_status_display().lower()}."})
        if action == "approve" and app.user_id:
            # one account (2026-12-04): the applicant's own account gets the trainer tools
            u = User.objects.select_for_update().get(pk=app.user_id)
            from .cert_v2 import proper_name
            u.user_type = 3
            u.name = proper_name(app.name)
            if not (u.first_name or "").strip():
                u.first_name = app.name.split()[0][:150]
            if app.organisation:
                u.ngo_shg_name = app.organisation
            if not (u.email or "").strip() and not User.objects.filter(email__iexact=app.email).exclude(pk=u.pk).exists():
                u.email = app.email
            u.save()
        elif action == "approve":
            if User.objects.filter(Q(mobile=app.mobile) | Q(email__iexact=app.email)).exists():
                app.status, app.decided_note = "rejected", "Mobile or email already registered"
                app.decided_at = timezone.now()
                app.save()
                return render(request, "custom_admin/quizzes/trainer_decide.html", {"app": app, "msg":
                              "Could not approve: this mobile number or email is already registered on Sahyog Setu."})
            u = User(username=f"trainer-{app.mobile}", user_type=3, name=app.name, mobile=app.mobile, email=app.email,
                     ngo_shg_name=app.organisation or None, first_name=app.name.split()[0][:150])
            u.password = app.password_hash
            u.save()
            app.user = u
        app.status = "approved" if action == "approve" else "rejected"
        app.decided_at = timezone.now()
        app.save()
    try:
        if app.status == "approved":
            _send(app.email, "Your Sahyog Setu trainer account is ready", _wrap(
                f"<p>Dear {escape(app.name)},</p><p>You are now a Sahyog Setu trainer. Log in with your usual Sahyog Setu "
                f"account, the same one as before. Your account menu now has <b>Trainer tools</b>.</p>"
                + _btn(f"{SITE}{reverse('trainer_dashboard')}", "Open trainer tools", "#1a8a4f") +
                "<p>After logging in, add your training so that participants can choose it before taking the quiz. "
                "You will receive a report by email showing which questions participants found difficult.</p>"))
        else:
            _send(app.email, "Your Sahyog Setu trainer account request", _wrap(
                f"<p>Dear {escape(app.name)},</p><p>Thank you for your interest. We are unable to approve your trainer "
                f"account request at this time. For any question, please reply to this email.</p>"))
    except Exception:
        log.exception("trainer application %s: applicant email failed", app.pk)
    return render(request, "custom_admin/quizzes/trainer_decide.html", {"app": app, "done": True})


# ---------------------------------------------------------------- trainer adds a training

@login_required(login_url="trainer_login")
@require_POST
def trainer_add_training(request):
    if getattr(request.user, "user_type", None) != 3:
        return redirect("trainer_login")
    quiz = Quizzes.objects.filter(pk=request.POST.get("quiz") or 0).first()
    title = (request.POST.get("name") or "").strip()
    place = (request.POST.get("place") or "").strip()
    day = (request.POST.get("date") or "").strip()
    try:
        d = datetime.date.fromisoformat(day) if day else None
    except ValueError:
        d = None
    if not quiz or len(title) < 3 or not place or not d:
        messages.error(request, "Please choose the quiz and enter the training name, place and date.")
        return redirect("trainer_dashboard")
    name = f"{title} — {place}, {d.strftime('%d %b %Y')}"[:255]
    if Training.objects.filter(trainer=request.user, quiz=quiz, name=name).exists():
        messages.error(request, "This training is already in your list.")
        return redirect("trainer_dashboard")
    Training.objects.create(quiz=quiz, trainer=request.user, name=name)
    messages.success(request, "Training added. Participants can now choose it before they start the quiz.")
    return redirect("trainer_dashboard")


# ---------------------------------------------------------------- weak-topic report by email

QUIET_MINUTES = 45   # wait this long after the last answer, so one session = one email


def send_due_reports(dry_run=False, force_training=None):
    """Email the trainer the weak-topic report of their training only when people have taken part in it
    (user 2026-12-01: "roj nhi ... jab log participate kare tabhi"). Cron checks every 15 minutes; a report
    goes out once new answers have come in AND nobody has answered for QUIET_MINUTES (the session is over),
    so a whole training session gives one email, not one per participant.
    Returns a list of (training id, trainer email, result, weak count) for the log."""
    from .weak_topics import question_report
    out = []
    qs = Training.objects.select_related("quiz", "trainer").filter(trainer__user_type=3)
    if force_training:
        qs = qs.filter(pk=force_training)
    for tr in qs:
        email = (tr.trainer.email or "").strip()
        if not EMAIL_RE.match(email):
            continue
        rep = question_report(tr)
        total = sum(r["answers"] for r in rep["rows"])
        last = TrainerReportMail.objects.filter(training=tr).first()
        if total == 0 or (last and total <= last.answers_covered and not force_training):
            continue
        act = rep.get("last_activity")
        if not force_training and act and timezone.now() - act < datetime.timedelta(minutes=QUIET_MINUTES):
            out.append((tr.pk, email, "waiting: session still going on", 0))
            continue
        weak = [r for r in rep["rows"] if r["level"] == "weak"][:8]
        revise = [r for r in rep["rows"] if r["level"] == "ok"][:5]

        def li(r):
            extra = f" Most chosen wrong answer: <i>{escape(r['top_wrong'])}</i>." if r["top_wrong"] else ""
            tip = f"<br><span style='color:#555'>Teaching point: {escape(r['explanation'])}</span>" if r["explanation"] else ""
            return (f"<li style='margin-bottom:8px'><b>{escape(r['text'])}</b> - {r['pct']}% correct "
                    f"({r['correct']} of {r['answers']}). Right answer: <b>{escape(r['right_answer'])}</b>.{extra}{tip}</li>")
        body = (f"<p>Dear {escape(tr.trainer.name or 'Trainer')},</p>"
                f"<p>Here is the latest question-wise result of your training <b>{escape(tr.name)}</b> "
                f"({escape(tr.quiz.title)}): {rep['people']} participant(s)"
                + (f" and {rep['groups']} group quiz show(s)" if rep["groups"] else "") + ".</p>")
        if rep.get("by_level"):
            body += ("<p><b>Correct answers by level:</b> "
                     + ", ".join(f"{b['label']} {b['pct']}%" for b in rep["by_level"]) + ".</p>")
        if weak:
            body += "<p><b>Teach these topics again (under 60% correct):</b></p><ol>" + "".join(li(r) for r in weak) + "</ol>"
        if revise:
            body += "<p><b>Revise briefly (60-79% correct):</b></p><ol>" + "".join(li(r) for r in revise) + "</ol>"
        if not weak and not revise:
            body += "<p>Participants answered every question well (80% or more correct, or too few answers so far). Well done.</p>"
        body += _btn(f"{SITE}{reverse('trainer_weak_topics', args=[tr.pk])}", "See the full report", "#1a8a4f")
        if dry_run:
            out.append((tr.pk, email, "dry-run", len(weak)))
            continue
        try:
            _send(email, f"Training report: {tr.name}", _wrap(body))
        except Exception:
            log.exception("weak-topic report for training %s failed", tr.pk)
            out.append((tr.pk, email, "failed", len(weak)))
            continue
        TrainerReportMail.objects.update_or_create(training=tr, defaults={"sent_at": timezone.now(), "answers_covered": total})
        out.append((tr.pk, email, "sent", len(weak)))
    return out

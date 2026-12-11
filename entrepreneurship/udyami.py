"""Udyami Ready combined certificate (2026-12-11, user: "sabhi").

Pass all four entrepreneurship quizzes (60%+, the normal certificate rule) and get one combined certificate.
No new table: the certificate number is derived from the user id and signed with SECRET_KEY, and the
verify page re-checks the four passes live, so nothing can be issued that the attempts do not support.
"""
import hashlib
import hmac

from django.conf import settings
from django.db.models import Max

UR_SLUGS = ["business-plan", "pricing-strategies-and-standards", "branding-and-marketing", "bookkeeping"]
MIN_PCT = 60
PREFIX = "SS-UR-"
TITLE = "Udyami Ready: Entrepreneurship Foundation"


def _b36(n):
    s, a = "", "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    while True:
        n, r = divmod(n, 36)
        s = a[r] + s
        if not n:
            return s


def _sig(uid):
    return hmac.new(settings.SECRET_KEY.encode(), f"udyami-ready:{uid}".encode(), hashlib.sha256).hexdigest()[:6].upper()


def cert_id_for(uid):
    return f"{PREFIX}{_b36(uid)}-{_sig(uid)}"


def user_from_cert_id(cert_id):
    try:
        body = cert_id[len(PREFIX):]
        b, sig = body.rsplit("-", 1)
        uid = int(b, 36)
    except (ValueError, AttributeError):
        return None
    return uid if hmac.compare_digest(sig.upper(), _sig(uid)) else None


def progress(user_id, lang="en"):
    """One row per quiz: best passing score (or None) for this user."""
    from quizzes.models import Quizzes, QuizAttempt
    quizzes = {q.slug: q for q in Quizzes.objects.filter(slug__in=UR_SLUGS)}
    rows, best = [], {}
    if user_id:
        for r in (QuizAttempt.objects.filter(user_id=user_id, quiz__slug__in=UR_SLUGS, passed=True, is_demo=False,
                                              percentage__gte=MIN_PCT, completed_at__isnull=False)
                  .values("quiz__slug").annotate(p=Max("percentage"), d=Max("completed_at"))):
            best[r["quiz__slug"]] = (r["p"], r["d"])
    for s in UR_SLUGS:
        q = quizzes.get(s)
        if not q:
            continue
        p, d = best.get(s, (None, None))
        rows.append({"slug": s, "title": q.title_for(lang), "title_en": q.title, "pct": round(p) if p is not None else None,
                     "date": d, "url": f"/quiz/{s}/" + ("?lang=hi" if lang == "hi" else ""), "live": bool(q.status)})
    done = bool(rows) and len(rows) == len(UR_SLUGS) and all(r["pct"] is not None for r in rows)
    return rows, done


def certificate_context(user, rows):
    from quizzes.cert_v2 import (VERIFY_BASE, ULF_EMBLEM, ULF_WIDE, _file_data_uri, _qr_data_uri, _role, grade_for,
                                 path_data_uri, proper_name)
    from quizzes.models import Quizzes
    ref = Quizzes.objects.get(slug=UR_SLUGS[0])  # Business Plan quiz carries the CEO signature + platform logo
    cid = cert_id_for(user.id)
    avg = sum(r["pct"] for r in rows) / len(rows)
    issued = max(r["date"] for r in rows)
    names = ", ".join(r["title_en"] for r in rows[:-1]) + " and " + rows[-1]["title_en"]
    name = proper_name((user.get_full_name() or user.username or "").strip()) or "Participant"
    return {
        "c_name": name, "c_quiz": TITLE, "c_score": round(avg), "c_grade": grade_for(avg),
        "c_custom_body": ("has passed all four entrepreneurship modules of Sahyog Setu, <b>" + names.replace("&", "&amp;") +
                          "</b>,<br>and is hereby recognised as <b>Udyami Ready</b>."),
        "c_score_label": "Average Score",
        "c_date": issued.strftime("%d %b %Y"), "c_id": cid,
        "c_verify_text": "sahyogsetu.in/certificate/verify/" + cid, "c_qr": _qr_data_uri(VERIFY_BASE + cid + "/"),
        "c_logo_left": path_data_uri(ULF_EMBLEM), "c_ulf_wide": path_data_uri(ULF_WIDE),
        "c_logo_right": _file_data_uri(ref.logo_2), "c_sig1": _file_data_uri(ref.authority1_sign_image),
        "c_auth1_name": ref.authority1_name or "Authorized Signatory", "c_auth1_role": _role(ref.authority1_designation),
    }


def render_jpeg(user, rows, scale=2.6, quality=90):
    from django.template.loader import render_to_string
    from quizzes.cert_v2 import _cached, _shoot
    html = render_to_string("custom_admin/quizzes/_cert_standalone.html", certificate_context(user, rows))
    return _cached(f"ur{user.id}", f"cert{scale}q{quality}", html, "jpg",
                   lambda: _shoot(html, ".cert", {"width": 1200, "height": 850}, scale, quality))


def render_pdf(user, rows):
    from io import BytesIO
    from PIL import Image
    from quizzes.cert_v2 import _cached
    jpeg = render_jpeg(user, rows)

    def build():
        img = Image.open(BytesIO(jpeg)).convert("RGB")
        buf = BytesIO()
        img.save(buf, format="PDF", resolution=img.width / (297 / 25.4), title=f"Certificate {cert_id_for(user.id)}")
        return buf.getvalue()
    return _cached(f"ur{user.id}", "pdf", jpeg, "pdf", build)


def verify(cert_id):
    """Dict for verify_certificate.html, or None."""
    uid = user_from_cert_id(cert_id)
    if not uid:
        return None
    from django.contrib.auth import get_user_model
    from quizzes.cert_v2 import proper_name
    user = get_user_model().objects.filter(pk=uid).first()
    if not user:
        return None
    rows, done = progress(uid)
    if not done:
        return None
    return {"name": proper_name(user.get_full_name().strip()) or "Participant", "quiz_title": TITLE + " (all four modules passed)",
            "percentage": sum(r["pct"] for r in rows) / len(rows), "issued_at": max(r["date"] for r in rows)}

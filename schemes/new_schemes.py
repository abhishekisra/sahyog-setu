"""2026-12-09 (user: "latest scheme bhi auto aaye ceo ke mail ke approval ke baad live"): every week bring in the
schemes myScheme has added since our last import, keep them In Active (not visible), and mail the CEO each one with
"Approve and make live" / "Reject" buttons (plus "Approve all"). Nothing goes live without that approval
(standing rule: every CEO approval by e-mail with buttons).

The import itself is the existing import_myscheme_schemes command (it skips schemes we already have, by myScheme
slug and by a fuzzy title match against hand-entered ones, and creates new rows with status=0).

State: /var/lib/sahyogsetu/scheme_closures/new_schemes.json  {id: {"added": date, "state": pending|live|rejected,
"by": ..., "on": ...}}. Pending ones are listed again in the next weekly mail until decided.
"""
import datetime
import io
import re

from django.conf import settings
from django.core import signing
from django.core.management import call_command
from django.http import Http404
from django.shortcuts import render
from django.urls import reverse
from django.utils.html import escape

from . import closures
from .models import Schemes

SALT = "new-scheme"
LINK_DAYS = 45


def import_new():
    """Run the myScheme import; return the ids it created."""
    before = set(Schemes.objects.values_list("id", flat=True))
    out = io.StringIO()
    call_command("import_myscheme_schemes", stdout=out, stderr=out)
    new = list(Schemes.objects.exclude(id__in=before).filter(status=0).values_list("id", flat=True))
    state = closures.load("new_schemes.json", {})
    today = datetime.date.today().isoformat()
    for i in new:
        state.setdefault(str(i), {"added": today, "state": "pending"})
    closures.save("new_schemes.json", state)
    return new, out.getvalue()


def pending():
    state = closures.load("new_schemes.json", {})
    ids = [int(k) for k, v in state.items() if v.get("state") == "pending"]
    return list(Schemes.objects.filter(id__in=ids, status=0).select_related("state").order_by("id"))


def token(ids, action):
    return signing.dumps({"ids": ids, "a": action}, salt=SALT)


def _link(ids, action):
    return f"{closures.SITE}{reverse('new_scheme_decide')}?t={token(ids, action)}"


def _brief(s):
    t = closures.plain(s.description)
    return t[:260] + ("…" if len(t) > 260 else "")


def mail(rows, new_count):
    from django.core.mail import EmailMultiAlternatives
    parts = ['<div style="font-family:Arial,sans-serif;font-size:14px;color:#17281f;max-width:660px">'
             '<div style="font-size:18px;font-weight:700;margin-bottom:8px">Sahyog Setu: new schemes waiting for your approval</div>'
             f'<p>{new_count} new scheme{"s" if new_count != 1 else ""} came in this week from the Government of India scheme '
             f'directory; {len(rows)} in all are waiting. They are hidden until you approve.</p>'
             + closures._btn(_link([s.id for s in rows], "live"), f"Approve all {len(rows)} and make live", "#1a8a4f") + "<br><br>"]
    for s in rows:
        where = s.state.state if s.state_id and s.state else "Central"
        parts.append(
            f'<div style="border:1px solid #dde5df;border-radius:8px;padding:10px 12px;margin:0 0 10px">'
            f'<b>{escape(s.title)}</b> <span style="color:#777">(#{s.id}, {escape(where)})</span><br>'
            f'<span style="font-size:13px;color:#444">{escape(_brief(s))}</span><br>'
            f'<a href="{closures.SITE}/admin/manage-schemes/scheme/{s.id}/preview" style="font-size:12px;color:#1f5a3a">'
            f'See full scheme (admin login)</a><br>'
            + closures._btn(_link([s.id], "live"), "Approve and make live", "#1a8a4f")
            + closures._btn(_link([s.id], "reject"), "Reject", "#b03a2e") + "</div>")
    parts.append(f'<p style="color:#777;font-size:12px;margin-top:18px">Buttons work for {LINK_DAYS} days and ask once more '
                 'before anything changes. Undecided schemes are listed again next week. Automatic weekly message.</p></div>')
    body = "".join(parts)
    text = re.sub(r"<[^>]+>", "", body.replace("<br>", "\n").replace("</div>", "\n"))
    msg = EmailMultiAlternatives(f"Sahyog Setu: {len(rows)} new scheme{'s' if len(rows) != 1 else ''} waiting for approval",
                                 text, settings.DEFAULT_FROM_EMAIL or settings.EMAIL_HOST_USER, [closures.CEO_EMAIL])
    msg.attach_alternative(body, "text/html")
    msg.send()


def decide(request):
    """Public page behind the e-mail buttons. GET shows what will happen and asks; POST acts."""
    t = request.POST.get("t") or request.GET.get("t") or ""
    try:
        data = signing.loads(t, salt=SALT, max_age=LINK_DAYS * 86400)
    except signing.SignatureExpired:
        return render(request, "custom_admin/schemes/new_scheme_decide.html",
                      {"msg": "This link has expired. The scheme will be in next week's mail again."})
    except signing.BadSignature:
        raise Http404
    action = data.get("a")
    if action not in ("live", "reject"):
        raise Http404
    state = closures.load("new_schemes.json", {})
    ids = [i for i in data.get("ids", []) if state.get(str(i), {}).get("state") == "pending"]
    rows = list(Schemes.objects.filter(id__in=ids).order_by("id"))
    label = "Approve and make live" if action == "live" else "Reject"
    if not rows:
        return render(request, "custom_admin/schemes/new_scheme_decide.html",
                      {"msg": "Already decided. Nothing left to do for this link."})
    if request.method != "POST":
        return render(request, "custom_admin/schemes/new_scheme_decide.html",
                      {"rows": rows, "action": action, "label": label, "t": t})
    today = datetime.date.today().isoformat()
    for s in rows:
        if action == "live":
            Schemes.objects.filter(id=s.id).update(status=1)
        state[str(s.id)].update({"state": "live" if action == "live" else "rejected", "by": "CEO e-mail button", "on": today})
    closures.save("new_schemes.json", state)
    msg = (f"{len(rows)} scheme{'s are' if len(rows) != 1 else ' is'} now live on Sahyog Setu." if action == "live"
           else f"{len(rows)} scheme{'s' if len(rows) != 1 else ''} rejected; {'they stay' if len(rows) != 1 else 'it stays'} hidden.")
    return render(request, "custom_admin/schemes/new_scheme_decide.html", {"rows": rows, "msg": msg, "done": True})

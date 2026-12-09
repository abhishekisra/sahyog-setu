"""2026-12-09 (user: "band scheme ... auto lagao khud se hi update ho"): find schemes that have closed and
switch them off on their own.

One signal switches a scheme off automatically (status -> In Active; never deleted):
  * The scheme's own text says the scheme ran only until a date that has passed, e.g. "The scheme remained
     in force until 31st March, 2011" (see TRIGGERS; tested on all 4,642 live schemes 12-09: 8 hits, all real).
     A text that also names a later year (e.g. "extended till 2031") is never flagged.

Weaker signals go on a check list instead: a passed myScheme close date (basicDetails.schemeCloseDate -- found
12-09 to be often only the last application date, e.g. Lakshmir Bhandar), myScheme no longer returning the
scheme (could be a new slug), PIB news, and schemes put on WATCH by a person. Every switch-off and every check item is mailed to the CEO with buttons:
"Turn back on" / "Turn off" / "Still running" (the last keeps it off every future list).

Files (owned by the web user sahyog) in /var/lib/sahyogsetu/scheme_closures/:
  log.json   {"off": [{id, title, reason, by, on}], "on": [...]}  -- what was switched and why
  keep.json  {id: {"on": date, "note": ...}}                        -- a person said "still running"
  watch.json {id: note}                                             -- people asked to keep an eye on it
"""
import datetime
import html as _html
import json
import os
import re

from django.conf import settings
from django.core import signing
from django.http import Http404
from django.shortcuts import render
from django.urls import reverse
from django.utils.html import escape

from .models import Schemes

DIR = os.environ.get("SAHYOG_CLOSURE_DIR", "/var/lib/sahyogsetu/scheme_closures")
MYSCHEME_PENDING = os.path.join(os.environ.get("SAHYOG_MYSCHEME_DIR", "/var/lib/sahyogsetu/myscheme_updates"),
                                "pending.json")
SITE = "https://sahyogsetu.in"
CEO_EMAIL = "aabhishek218@gmail.com"      # internal approvals go to the CEO's own inbox (user rule 2026-12-01)
SALT = "scheme-closure"
LINK_DAYS = 45

# ------------------------------------------------------------------ text signal

_MON = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
_DATE = (r"(?:(\d{1,2})(?:st|nd|rd|th)?[\s./-]+)?((?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?|\d{1,2})"
         r"[\s.,/-]+(20[0-3]\d)")
_FY = r"(?:fy\s*)?(20[0-3]\d)\s*[-–]\s*(?:20)?(\d{2})\b"
TRIGGERS = (
    r"(?:scheme|mission|programme|program|policy|period|validity|it)\b[^.]{0,40}?\b(?:ended|closed|expired|discontinued"
    r"|ceased|came to an end)\s+(?:on|from|w\.?e\.?f\.?|in)?\s*",
    r"\b(?:scheme|mission|programme|policy|yojana|validity|tenure|duration)\b[^.]{0,60}?\b(?:valid|in operation|in force"
    r"|operational|applicable|implemented|available|targeted|period)\b[^.]{0,40}?\b(?:till|until|up ?to|upto|by)\s+",
)


def plain(s):
    return " ".join(_html.unescape(re.sub(r"<[^>]+>", " ", s or "")).split())


def _end_date(m):
    if m.group(4):                                    # financial year 2021-22 -> 31 March 2022
        return datetime.date(int(m.group(4)) + 1, 3, 31)
    d, mo, y = m.group(1), m.group(2), int(m.group(3))
    mo = int(mo) if mo.isdigit() else _MON.get(mo[:3].lower())
    if not mo or mo > 12:
        return None
    try:
        return datetime.date(y, mo, int(d) if d else 28)
    except ValueError:
        return None


def text_end(scheme, today):
    """(date, quote) when the scheme's own text says it ran only until a date that has passed, else None."""
    t = plain(" ".join([scheme.description or "", scheme.eligibility or "", scheme.mode_of_application or ""]))
    years = [int(y) for y in re.findall(r"\b(20[0-3]\d)\b", t)]
    if years and max(years) > today.year:
        return None
    for trig in TRIGGERS:
        for m in re.finditer(trig + "(?:" + _DATE + "|" + _FY + ")", t, re.I):
            end = _end_date(m)
            if end and end < today:
                return end, t[max(0, m.start() - 40):m.end() + 30].strip()
    return None


# ------------------------------------------------------------------ store

def _path(name):
    return os.path.join(DIR, name)


def load(name, default):
    try:
        with open(_path(name), encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return default


def save(name, data):
    os.makedirs(DIR, exist_ok=True)
    tmp = _path(name) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _path(name))
    try:   # cron runs as root; the web app (sahyog) must read/write it
        import pwd
        u = pwd.getpwnam("sahyog")
        os.chown(_path(name), u.pw_uid, u.pw_gid)
    except Exception:
        pass


def _log(kind, scheme, reason, by):
    log = load("log.json", {})
    log.setdefault(kind, []).append({"id": scheme.id, "title": scheme.title, "reason": reason, "by": by,
                                     "on": datetime.date.today().isoformat()})
    save("log.json", log)


def switch_off(scheme, reason, by):
    Schemes.objects.filter(id=scheme.id).update(status=0)
    _log("off", scheme, reason, by)


# ------------------------------------------------------------------ finding

def find(today=None):
    """{'off': [(scheme, reason)], 'check': [(scheme, reason)]} -- nothing is changed here."""
    today = today or datetime.date.today()
    keep = load("keep.json", {})
    watch = load("watch.json", {})
    live = {s.id: s for s in Schemes.objects.filter(status=1).only(
        "id", "title", "description", "eligibility", "mode_of_application", "myscheme_slug")}
    off, check, seen = [], [], set()
    try:
        with open(MYSCHEME_PENDING, encoding="utf-8") as f:
            ms = json.load(f)
    except (FileNotFoundError, ValueError):
        ms = {}
    for c in ms.get("closes", []) + load("closes.json", []):
        s = live.get(c.get("id"))
        if not s or str(s.id) in keep or s.id in seen:
            continue
        try:
            d = datetime.date.fromisoformat(str(c.get("close"))[:10])
        except ValueError:
            continue
        if d < today:
            # 2026-12-09: myScheme's close date is often only the last application window (Lakshmir Bhandar, CMEGP
            # were "closed" this way while running), so it alone never switches a scheme off -- check list only.
            check.append((s, f"myScheme shows the close date {d.strftime('%d-%m-%Y')} (this can also be only the last "
                             "application date)"))
            seen.add(s.id)
    for s in live.values():
        if s.id in seen or str(s.id) in keep:
            continue
        hit = text_end(s, today)
        if hit:
            off.append((s, f"Its own text says it ran only until {hit[0].strftime('%d-%m-%Y')}: “{hit[1]}”"))
            seen.add(s.id)
    for g in ms.get("gone", []):
        s = live.get(g.get("id"))
        if s and s.id not in seen and str(s.id) not in keep:
            check.append((s, "myScheme no longer shows this scheme (it may have closed, or moved to a new page)"))
            seen.add(s.id)
    for sid, note in watch.items():
        s = live.get(int(sid))
        if s and s.id not in seen and sid not in keep:
            check.append((s, note))
            seen.add(s.id)
    return {"off": off, "check": check}


# ------------------------------------------------------------------ myScheme text updates (applied on their own)

def auto_apply_myscheme(dry_run=False):
    """2026-12-09 (user: "aage se khud se hi update kar diya karo"): copy myScheme's changed text into our schemes
    every month instead of waiting for an admin. Safe guards:
      * a field someone changed by hand on Sahyog Setu since our last sync is NOT overwritten (it stays on the
        Manage Schemes > myScheme updates page for a person to decide);
      * schemes we renamed ('ss-renamed' note) keep their title, and the note stays on top of the description.
    Returns (applied, held): lists of (scheme_id, title, [fields])."""
    import time
    from .management.commands.check_myscheme_updates import FIELDS, STATE_DIR, _hash
    pend_path = os.path.join(STATE_DIR, "pending.json")
    try:
        with open(pend_path, encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, ValueError):
        return [], []
    synced = load("synced.json", {})
    try:
        with open(os.path.join(STATE_DIR, "applied.json"), encoding="utf-8") as f:
            log = json.load(f)
    except (FileNotFoundError, ValueError):
        log = []
    applied, held, still = [], [], []
    for it in data.get("pending", []):
        s = Schemes.objects.filter(id=it["id"]).first()
        if not s:
            continue
        upd, keep_back = {}, {}
        renamed = (s.description or "").startswith('<p class="ss-renamed"')
        for f, v in it["changed"].items():
            if f not in FIELDS:
                continue
            last = synced.get(str(s.id), {}).get(f)
            if last and _hash(getattr(s, f, "")) != last:      # changed by hand on our side since the last sync
                keep_back[f] = v
                continue
            if renamed and f == "title":
                continue
            if renamed and f == "description":
                note = s.description[:s.description.index("</p>") + 4]
                v = note + v
            upd[f] = v
        if upd:
            applied.append((s.id, s.title, list(upd)))
            if not dry_run:
                Schemes.objects.filter(id=s.id).update(**upd)
                rec = synced.setdefault(str(s.id), {})
                for f, v in upd.items():
                    rec[f] = _hash(v)
                log.append({"id": s.id, "fields": list(upd), "by": "automatic monthly sync", "at": int(time.time())})
        if keep_back:
            held.append((s.id, s.title, list(keep_back)))
            still.append(dict(it, changed=keep_back, old={f: getattr(s, f, "") for f in keep_back}))
    if not dry_run:
        data["pending"] = still
        tmp = pend_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, pend_path)
        with open(os.path.join(STATE_DIR, "applied.json"), "w", encoding="utf-8") as f:
            json.dump(log, f, ensure_ascii=False)
        try:
            import pwd
            u = pwd.getpwnam("sahyog")
            for n in ("pending.json", "applied.json"):
                os.chown(os.path.join(STATE_DIR, n), u.pw_uid, u.pw_gid)
        except Exception:
            pass
        save("synced.json", synced)
    return applied, held


# ------------------------------------------------------------------ email + buttons

def token(scheme_id, action):
    return signing.dumps({"id": scheme_id, "a": action}, salt=SALT)


def _link(sid, action):
    return f"{SITE}{reverse('scheme_closure_decide')}?t={token(sid, action)}"


def _bulk_link(ids, action):
    """2026-12-09 (user: bulk option on every approval; decided items never shown again)."""
    return f"{SITE}{reverse('scheme_closure_decide')}?t={signing.dumps({'ids': list(ids), 'a': action}, salt=SALT)}"


def _decided(s, action):
    """True when this button would change nothing any more (someone already decided)."""
    keep = load("keep.json", {})
    if action == "on":
        return s.status == 1
    if action == "keep":
        return str(s.id) in keep or s.status != 1
    return s.status != 1 or str(s.id) in keep          # off


def _apply(s, action, by):
    if action == "on":
        Schemes.objects.filter(id=s.id).update(status=1)
        _log("on", s, "Turned back on", by)
    if action in ("on", "keep"):                       # never flag this scheme again
        keep = load("keep.json", {})
        keep[str(s.id)] = {"on": datetime.date.today().isoformat(),
                           "note": {"on": "Turn back on", "keep": "Still running"}[action]}
        save("keep.json", keep)
    if action == "off" and s.status == 1:
        switch_off(s, "Turned off from the e-mail check list", by)
    watch = load("watch.json", {})
    if watch.pop(str(s.id), None) is not None:
        save("watch.json", watch)


def _btn(url, label, color):
    return (f'<a href="{escape(url)}" style="display:inline-block;padding:7px 14px;margin:4px 6px 0 0;border-radius:7px;'
            f'background:{color};color:#fff;text-decoration:none;font-weight:700;font-size:13px">{label}</a>')


def _row(s, reason, buttons):
    return (f'<div style="border:1px solid #dde5df;border-radius:8px;padding:10px 12px;margin:0 0 10px">'
            f'<b>{escape(s.title)}</b> <span style="color:#777">(#{s.id})</span><br>'
            f'<span style="font-size:13px;color:#444">{escape(reason)}</span><br>'
            f'<a href="{SITE}/scheme-viewer/?scheme={s.id}" style="font-size:12px;color:#1f5a3a">Open on Sahyog Setu</a><br>'
            + "".join(buttons) + "</div>")


def mail(switched, check, updated=(), held=(), intro="", subject=None):
    from django.core.mail import EmailMultiAlternatives
    parts = ['<div style="font-family:Arial,sans-serif;font-size:14px;color:#17281f;max-width:640px">'
             '<div style="font-size:18px;font-weight:700;margin-bottom:10px">Sahyog Setu: monthly scheme update</div>']
    if intro:
        parts.append(f"<p>{intro}</p>")
    if switched:
        parts.append(f"<p><b>{len(switched)} scheme{'s' if len(switched) != 1 else ''} switched off</b> (set to In Active, "
                     "not deleted). Press <i>Turn back on</i> if a scheme is in fact still running.</p>")
        parts += [_row(s, r, [_btn(_link(s.id, "on"), "Turn back on", "#1a8a4f")]) for s, r in switched]
    if check:
        parts.append(f"<p style='margin-top:18px'><b>{len(check)} scheme{'s' if len(check) != 1 else ''} to check.</b> "
                     "These are still showing. <i>Still running</i> removes a scheme from this list for good.</p>")
        if len(check) >= 2:
            ids = [s.id for s, _ in check]
            parts.append('<div style="border:2px solid #c9a227;border-radius:8px;padding:10px 12px;margin:0 0 12px;background:#fffbea">'
                         f'<b>All {len(check)} at once:</b><br>'
                         + _btn(_bulk_link(ids, "keep"), f"Still running: all {len(check)}", "#1a8a4f")
                         + _btn(_bulk_link(ids, "off"), f"Turn off all {len(check)}", "#b03a2e")
                         + '<br><span style="font-size:12px;color:#555">The page shows the list once more before anything changes; '
                           'schemes already decided are left out.</span></div>')
        parts += [_row(s, r, [_btn(_link(s.id, "off"), "Turn off", "#b03a2e"),
                              _btn(_link(s.id, "keep"), "Still running", "#1a8a4f")]) for s, r in check]
    if updated:
        parts.append(f"<p style='margin-top:18px'><b>{len(updated)} scheme{'s' if len(updated) != 1 else ''} updated from myScheme</b> "
                     "(new text copied in automatically):</p><ul style='font-size:13px'>"
                     + "".join(f"<li>{escape(t)} (#{i}): {', '.join(fs)}</li>" for i, t, fs in updated) + "</ul>")
    if held:
        parts.append(f"<p><b>{len(held)} myScheme change{'s' if len(held) != 1 else ''} not applied</b> because someone edited "
                     "that text on Sahyog Setu by hand. See Manage Schemes &gt; myScheme updates.</p>")
    parts.append(f'<p style="color:#777;font-size:12px;margin-top:20px">Buttons work for {LINK_DAYS} days. Each opens a '
                 'page that asks once more before anything changes. Automatic monthly message from Sahyog Setu.</p></div>')
    body = "".join(parts)
    text = re.sub(r"<[^>]+>", "", body.replace("<br>", "\n").replace("</div>", "\n").replace("</p>", "\n\n"))
    subject = subject or (f"Sahyog Setu monthly scheme update: {len(updated)} updated, {len(switched)} closed scheme"
               f"{'s' if len(switched) != 1 else ''} switched off, {len(check)} to check")
    msg = EmailMultiAlternatives(subject, text, settings.DEFAULT_FROM_EMAIL or settings.EMAIL_HOST_USER, [CEO_EMAIL])
    msg.attach_alternative(body, "text/html")
    msg.send()


def decide(request):
    """Public page behind the e-mail buttons. GET shows the scheme(s) and asks; POST acts. Schemes someone already
    decided are not offered again (2026-12-09)."""
    t = request.POST.get("t") or request.GET.get("t") or ""
    try:
        data = signing.loads(t, salt=SALT, max_age=LINK_DAYS * 86400)
    except signing.SignatureExpired:
        return render(request, "custom_admin/schemes/closure_decide.html",
                      {"msg": "This link has expired. Please change the scheme from Manage Schemes."})
    except signing.BadSignature:
        raise Http404
    action = data.get("a")
    if action not in ("on", "off", "keep"):
        raise Http404
    label = {"on": "Turn back on", "off": "Turn off", "keep": "Still running"}[action]
    by = "CEO e-mail button"
    if "ids" in data:                                   # bulk
        left = [s for s in Schemes.objects.filter(id__in=data["ids"]).order_by("title") if not _decided(s, action)]
        if not left:
            return render(request, "custom_admin/schemes/closure_decide.html",
                          {"msg": "All of these were already decided. Nothing more to do."})
        if request.method != "POST":
            return render(request, "custom_admin/schemes/closure_decide.html",
                          {"many": left, "action": action, "label": f"{label}: all {len(left)}", "t": t})
        for s in left:
            _apply(s, action, by)
        msg = {"off": f"{len(left)} schemes switched off (In Active, not deleted).",
               "keep": f"Noted for {len(left)} schemes. They will not be flagged again.",
               "on": f"{len(left)} schemes are showing again."}[action]
        return render(request, "custom_admin/schemes/closure_decide.html", {"msg": msg, "done": True})
    s = Schemes.objects.filter(id=data.get("id")).first()
    if not s:
        raise Http404
    if _decided(s, action):
        return render(request, "custom_admin/schemes/closure_decide.html",
                      {"s": s, "msg": "This was already decided. Nothing more to do."})
    if request.method != "POST":
        return render(request, "custom_admin/schemes/closure_decide.html",
                      {"s": s, "action": action, "label": label, "t": t})
    _apply(s, action, by)
    s.refresh_from_db()
    msg = {"on": "The scheme is showing again and will not be flagged again.",
           "off": "The scheme is switched off (In Active). It was not deleted.",
           "keep": "Noted. This scheme will not be flagged again."}[action]
    return render(request, "custom_admin/schemes/closure_decide.html", {"s": s, "msg": msg, "done": True})

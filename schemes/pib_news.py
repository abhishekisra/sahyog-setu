"""2026-12-09 (user: "google news feed lagao har hafte"): weekly look at Press Information Bureau (PIB) news.

pib.gov.in refuses our server (Access Denied), so this reads Google News' public RSS search feed limited to
site:pib.gov.in for the last 7 days. Headlines are sorted into:
  * closed     -- a scheme discontinued / closed / subsumed / merged / renamed
  * extended   -- continued or extended
  * new        -- a new scheme / yojana / mission launched or approved
and matched against our live schemes by name or short name, e.g. "(PMEGP)". A closed-type headline that names
one of our schemes puts it on the closed-scheme watch list (schemes/closures.py), so the monthly check mail
shows it with Turn off / Still running buttons. Nothing is switched off from a headline alone.

The CEO gets one mail a week (only when something was found); links already mailed are remembered in
/var/lib/sahyogsetu/scheme_closures/pib_seen.json.
"""
import html
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from django.conf import settings
from django.utils.html import escape

from . import closures
from .models import Schemes

UA = "SahyogSetuBot/1.0 (+https://sahyogsetu.in)"
QUERIES = (
    "scheme", "yojana", "cabinet approves", "mission launched",
    "scheme extended OR continuation", "scheme discontinued OR subsumed OR merged OR renamed",
)
KIND = (
    ("closed", re.compile(r"\b(discontinu\w*|closed|closure|wound up|subsum\w*|merg\w*|renam\w*|ceas\w*|scrap\w*)\b", re.I)),
    ("extended", re.compile(r"\b(extend\w*|extension|continu\w*|till 20\d\d|up ?to 20\d\d)\b", re.I)),
    ("new", re.compile(r"\b(launch\w*|approv\w*|introduc\w*|unveil\w*|roll\w* out|new scheme|notif\w*)\b", re.I)),
)
SCHEMEISH = re.compile(r"\b(scheme|yojana|yojna|mission|abhiyan|programme|program|policy|pension|scholarship|"
                       r"insurance|subsidy|loan|fellowship|card|nidhi|kosh)\b", re.I)
ORG = re.compile(r"\b(authority|ministry|department|board|corporation|commission|council|institute|university|bank|"
                 r"agency|organi[sz]ation|limited|india|society|foundation)\b", re.I)
# common short names in PIB headlines -> a pattern for our scheme title
ALIASES = {"PMJAY": r"jan arogya yojana", "PMKISAN": r"pm.?kisan|kisan samman nidhi", "MGNREGA": r"guarantee for rozgar",
           "VBG RAM G": r"guarantee for rozgar", "VBGRAMG": r"guarantee for rozgar",   # VB-G RAM G replaced MGNREGA on 1 July 2026
           "PMEGP": r"employment generation programme", "MUDRA": r"mudra", "SVANIDHI": r"svanidhi", "DAYNRLM": r"rural livelihoods? mission",
           "DDUGKY": r"grameen(a)? kaushal", "PMKVY": r"kaushal vikas yojana", "UJJWALA": r"ujjwala", "PMJDY": r"jan dhan",
           "APY": r"atal pension", "PMJJBY": r"jeevan jyoti", "PMSBY": r"suraksha bima", "PMAY": r"awas yojana",
           "PMMSY": r"matsya sampada", "PMFME": r"formali[sz]ation of micro food", "NAMASTE": r"mechani[sz]ed sanitation",
           "PMVISHWAKARMA": r"^pm vishwakarma"}
STOP = {"scheme", "yojana", "yojna", "the", "for", "and", "of", "national", "pradhan", "mantri", "mukhyamantri",
        "chief", "minister", "programme", "program", "mission", "india", "indian", "state", "central", "government"}


def fetch(query):
    q = urllib.parse.quote(f"site:pib.gov.in {query} when:7d")
    url = f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        root = ET.fromstring(r.read())
    out = []
    for it in root.findall(".//item"):
        title = html.unescape(it.findtext("title") or "")
        title = re.sub(r"\s+-\s+(www\.)?pib\.gov\.in\s*$", "", title).strip()
        out.append({"title": title, "link": it.findtext("link") or "", "date": it.findtext("pubDate") or ""})
    return out


def _norm(s):
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", (s or "").lower()).split())


def _keys(scheme_title):
    """Names to look for in a headline: the short name in brackets, and the full name when specific enough."""
    keys = set()
    # a short name only counts when it is in capitals and names a scheme, e.g. "... Programme (PMEGP)" --
    # not "(Health)", "(Delhi)" or an office such as "... Authority of India (UIDAI)"
    for m in re.finditer(r"\(([A-Z][A-Z0-9\-]{2,14})\)", scheme_title):
        before = " ".join(scheme_title[:m.start()].split()[-3:])
        if SCHEMEISH.search(before) or (len(m.group(1)) >= 4 and not ORG.search(before)):
            keys.add(("abbr", m.group(1).replace("-", "")))
    head = re.split(r"\s[-–:]\s|:", scheme_title)[0]          # "NAMASTE - ERSU formation" -> "NAMASTE"
    hb = _norm(re.sub(r"\(.*?\)", " ", head))
    if len([w for w in hb.split() if w not in STOP]) >= 2 and len(hb) >= 12:
        keys.add(("name", hb))
    base = _norm(re.sub(r"\(.*?\)", " ", scheme_title))
    words = [w for w in base.split() if w not in STOP]
    if len(words) >= 2 and len(base) >= 12:
        keys.add(("name", base))
    return keys


def match_index():
    idx = []
    central = list(Schemes.objects.filter(status=1, state__isnull=True).only("id", "title"))   # central schemes only
    for s in central:
        for k in _keys(s.title):
            idx.append((k, s))
    for ab, rx in ALIASES.items():
        for s in central:
            if re.search(rx, s.title, re.I):
                idx.append((("abbr", ab), s))
    return idx


def find_matches(title, idx):
    n = " " + _norm(title) + " "
    up = re.sub(r"[^A-Z0-9 ]", " ", title.upper().replace("-", ""))
    hits = {}
    for (kind, key), s in idx:
        if (kind == "abbr" and re.search(rf"\b{re.escape(key)}\b", up)) or (kind == "name" and f" {key} " in n):
            hits[s.id] = s
    return list(hits.values())


def collect():
    seen = closures.load("pib_seen.json", {})
    items, links, titles = [], set(), set()
    for q in QUERIES:
        try:
            for it in fetch(q):
                t = _norm(it["title"])
                if it["link"] in links or it["link"] in seen or t in titles or t in seen.get("_titles", {}):
                    continue
                links.add(it["link"])
                titles.add(t)
                items.append(it)
        except Exception:
            continue
        time.sleep(2)
    idx = match_index()
    found = {"closed": [], "extended": [], "new": [], "mentions": []}
    for it in items:
        kind = next((k for k, rx in KIND if rx.search(it["title"])), None)
        ours = find_matches(it["title"], idx)
        if not ours and not SCHEMEISH.search(it["title"]):
            continue
        it["ours"] = [(s.id, s.title) for s in ours]
        it["more"] = max(0, len(ours) - 3)
        if kind:
            found[kind].append(it)
        elif ours:
            found["mentions"].append(it)
    return found, items, seen


def _li(it):
    ours = "".join(f'<br><span style="font-size:12px">Sahyog: <a href="{closures.SITE}/scheme-viewer/?scheme={i}">'
                   f'{escape(t)}</a> (#{i})</span>' for i, t in it.get("ours", [])[:3])
    if it.get("more"):
        ours += f'<br><span style="font-size:12px">and {it["more"]} more schemes on Sahyog</span>'

    return f'<li style="margin:0 0 8px"><a href="{escape(it["link"])}">{escape(it["title"])}</a>{ours}</li>'


def mail(found):
    from django.core.mail import EmailMultiAlternatives
    sec = (("closed", "Closed, merged or renamed",
            "If it names one of our schemes, that scheme is now on the monthly check list with a Turn off button."),
           ("extended", "Extended or continued", "These schemes keep running; nothing to do unless the dates on Sahyog are old."),
           ("new", "New schemes announced", "Add the ones that help our communities to Sahyog Setu."),
           ("mentions", "Other news about schemes on Sahyog Setu", ""))
    parts = ['<div style="font-family:Arial,sans-serif;font-size:14px;color:#17281f;max-width:660px">'
             '<div style="font-size:18px;font-weight:700;margin-bottom:6px">Sahyog Setu: PIB scheme news this week</div>'
             '<p style="color:#555;font-size:13px">From Press Information Bureau releases of the last 7 days '
             '(read through the Google News feed).</p>']
    total = 0
    for key, head, note in sec:
        rows = found[key]
        if not rows:
            continue
        total += len(rows)
        parts.append(f"<p style='margin:16px 0 4px'><b>{head} ({len(rows)})</b>"
                     + (f"<br><span style='font-size:12px;color:#666'>{note}</span>" if note else "") + "</p>")
        parts.append("<ul style='padding-left:18px;font-size:13px'>" + "".join(_li(i) for i in rows[:25]) + "</ul>")
    parts.append('<p style="color:#777;font-size:12px;margin-top:18px">Automatic weekly message from Sahyog Setu.</p></div>')
    body = "".join(parts)
    text = re.sub(r"<[^>]+>", "", body.replace("<br>", "\n").replace("</li>", "\n").replace("</p>", "\n\n"))
    msg = EmailMultiAlternatives(f"Sahyog Setu: PIB scheme news this week ({total})", text,
                                 settings.DEFAULT_FROM_EMAIL or settings.EMAIL_HOST_USER, [closures.CEO_EMAIL])
    msg.attach_alternative(body, "text/html")
    msg.send()


def run(dry_run=False, email=True):
    found, items, seen = collect()
    if not dry_run:
        watch = closures.load("watch.json", {})
        keep = closures.load("keep.json", {})
        changed = False
        for it in found["closed"]:
            for sid, _t in it.get("ours", []):
                if str(sid) not in watch and str(sid) not in keep:
                    watch[str(sid)] = f"PIB news: “{it['title'][:160]}”"
                    changed = True
        if changed:
            closures.save("watch.json", watch)
        if email and any(found.values()):
            mail(found)
        now = int(time.time())
        titles = seen.pop("_titles", {})
        seen.update({i["link"]: now for i in items})
        titles.update({_norm(i["title"]): now for i in items})
        seen = {k: v for k, v in seen.items() if now - v < 120 * 86400}     # forget after 4 months
        seen["_titles"] = {k: v for k, v in titles.items() if now - v < 120 * 86400}
        closures.save("pib_seen.json", seen)
    return found

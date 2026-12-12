"""2026-12-12 (CEO: "sabhi jagah sahyog ka website content sab preview accha aaye social media share mein").

1. make_cards(): one 1200x630 share picture per section, in the homepage colours, saved to
   public/static/share/<key>.png (run once, again after a wording change:
   python3 -c "import django,os;os.environ['DJANGO_SETTINGS_MODULE']='SAHYOG_SETU_ADMIN.settings';django.setup();from languages.share_preview import make_cards;make_cards()").
2. SharePreviewMiddleware: every public HTML page gets complete Open Graph / Twitter tags. Tags a page already
   has are kept (scheme pictures, quiz share.png); only what is missing is added: title from <title>,
   description from the page's meta description (or the section's), the section picture, url, site name.
"""
import html
import os
import re

from django.conf import settings

BASE = "https://sahyogsetu.in"
OUT = os.path.join(settings.BASE_DIR, "public/static/share")
URL = BASE + "/public/static/share/"
FONTS = os.path.join(settings.BASE_DIR, "quizzes/fonts")
LOGO = "/var/www/html/assets/img/logo.png"

# key: (path regex, English title, Hindi title, card colour, default description)
SECTIONS = [
    ("udyam", r"^/entrepreneurship-viewer/(?!$)", "Udyam Yatra: 8 Steps to Your Own Business", "उद्यम यात्रा: अपने व्यवसाय के 8 चरण", "#FDF0DD",
     "A free, complete path for small entrepreneurs and SHGs: choose a business, make a project report, find loans, register, sell and grow."),
    ("entrepreneurship", r"^/entrepreneurship", "Start and Grow Your Business", "व्यवसाय शुरू करें और बढ़ाएँ", "#FDF0DD",
     "Business plans, licences, entity types, AI tools, marketing and business schemes for small entrepreneurs and SHGs. Free."),
    ("schemes", r"^/(scheme-viewer|central-schemes-viewer|state-schemes-viewer|my-schemes|scheme-announcements-viewer)/", "Find the Government Schemes Made for You",
     "अपने लिए सरकारी योजनाएँ खोजें", "#E0EAFD", "Search 4,600+ central and state government schemes and check which ones you qualify for. Free, in English and Hindi."),
    ("helplines", r"^/helplines-viewer/", "Important Helpline Numbers in One Place", "सभी ज़रूरी हेल्पलाइन नंबर एक जगह", "#D2F4F4",
     "Toll-free helplines for women, elders, children, cyber crime, consumer complaints and more. Tap to call."),
    ("portals", r"^/(important-portals-viewer|important-documents-viewer)/", "Government Portals and Documents Made Simple",
     "सरकारी पोर्टल और दस्तावेज़ आसान भाषा में", "#CAE4F7", "What each government portal and document is for, who can apply, papers needed and the official link."),
    ("quizzes", r"^/(quizzes|quiz|certificate)/", "Free Quizzes with Certificate", "प्रमाण पत्र के साथ मुफ़्त क्विज़", "#FDF0DD",
     "Short practical quizzes on government schemes, self-help groups, business and cyber safety. Play alone or as a group and get a certificate."),
    ("about", r"^/(pages-viewer|news-viewer)/", "Sahyog Setu by Uplift Live Foundation", "सहयोग सेतु: उपलिफ्ट लाइव फ़ाउंडेशन", "#E0EAFD",
     "A free portal for government schemes, eligibility checks, helplines, entrepreneurship guides and quizzes."),
    ("default", r"", "Government Schemes, Eligibility Check and Helplines", "सरकारी योजनाएँ, पात्रता जाँच और हेल्पलाइन", "#E0EAFD",
     "A free portal for government schemes, eligibility checks, helplines, entrepreneurship guides and quizzes, in English and Hindi."),
]


def section_for(path):
    for s in SECTIONS:
        if re.search(s[1], path):
            return s
    return SECTIONS[-1]


def make_cards():
    from PIL import Image, ImageDraw, ImageFont
    os.makedirs(OUT, exist_ok=True)
    f = lambda n, s: ImageFont.truetype(os.path.join(FONTS, n), s)
    for key, _, en, hi, colour, _d in SECTIONS:
        W, H = 1200, 630
        im = Image.new("RGB", (W, H), colour)
        d = ImageDraw.Draw(im)
        from .posters import header
        d = header(im, 200)
        y, size = 250, 66
        while True:
            tf = f("NotoSansDevanagari-Bold.ttf", size)
            words, lines, cur = en.split(), [], ""
            for w in words:
                t = (cur + " " + w).strip()
                if d.textlength(t, font=tf) <= W - 140:
                    cur = t
                else:
                    lines.append(cur); cur = w
            lines.append(cur)
            if len(lines) <= 2 or size <= 50:
                break
            size -= 6
        for ln in lines:
            d.text((70, y), ln, font=tf, fill="#14301F"); y += int(size * 1.3)
        d.text((70, y + 12), hi, font=f("NotoSansDevanagari-Regular.ttf", 44), fill="#33422F")
        d.rounded_rectangle([70, H - 92, 470, H - 36], radius=28, fill="#FFD700")
        d.text((100, H - 87), "Free  ·  English and हिंदी", font=f("NotoSansDevanagari-Bold.ttf", 30), fill="#14301F")
        im.save(os.path.join(OUT, key + ".png"), optimize=True)
    return OUT


def _attr(s):
    return html.escape(html.unescape(s or ""), quote=True)


# 2026-12-12 (CEO: "jis page ka share kare uska dikhe"): a shared link shows a picture of THAT page
PAGE_CARD = [
    (r"^/(scheme-viewer|entrepreneurship/business-related-schemes-viewer)/$", "scheme", "scheme"),
    (r"^/important-portals-viewer/$", "portal", "portal"),
    (r"^/important-documents-viewer/$", "document", "document"),
    (r"^/entrepreneurship/legal-registrations-viewer/$", "legal", "registration"),
    (r"^/entrepreneurship/organization-registrations-viewer/$", "org", "registration"),
]
PAGE_PATH = [
    (r"^/quiz/([a-z0-9-]+)/$", "quiz"), (r"^/pages-viewer/([a-z][a-z0-9-]*)/$", "topic"),
    (r"^/entrepreneurship-viewer/business-guides/([a-z0-9-]+)/$", "guide"),
]


def page_card(request):
    """-> URL of this page's own link-preview picture, or None."""
    p = request.path
    for rx, kind, param in PAGE_CARD:
        v = request.GET.get(param, "")
        if re.search(rx, p) and v.isdigit():
            key = v
            break
    else:
        for rx, kind in PAGE_PATH:
            m = re.search(rx, p)
            if m:
                key = m.group(1)
                break
        else:
            if p == "/entrepreneurship-viewer/start/":
                kind, key = "promo", "udyam"
            elif p in ("/quizzes/",):
                kind, key = "promo", "quiz"
            elif p == "/helplines-viewer/":
                return None
            else:
                return None
    if kind == "topic":
        from schemes.topics import TOPICS
        if key not in TOPICS:
            return None
    if kind == "quiz" and key in ("daily", "group", "join", "poster"):
        return None
    lang = "?lang=hi" if request.GET.get("lang") == "hi" else ""
    return f"{BASE}/quiz/poster/{kind}/{key}/card.png{lang}"


SKIP = re.compile(r"^/(admin|custom-admin|api|trainer|quiz-analytics|accounts/(signup|reset|complete)|static|media|public)/")


class SharePreviewMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        resp = self.get_response(request)
        try:
            if (request.method != "GET" or resp.status_code != 200 or resp.streaming or SKIP.search(request.path)
                    or "text/html" not in resp.get("Content-Type", "")):
                return resp
            body = resp.content.decode("utf-8")
            i = body.find("</head>")
            if i < 0:
                return resp
            head = body[:i]
            has = lambda k: re.search(r'<meta[^>]+(property|name)="%s"' % re.escape(k), head) is not None
            get = lambda k: (re.search(r'<meta[^>]+(?:property|name)="%s"[^>]*content="([^"]*)"' % re.escape(k), head) or [None, ""])[1]
            sec = section_for(request.path)
            title = get("og:title") or (re.search(r"<title[^>]*>(.*?)</title>", head, re.S) or [None, ""])[1].strip() or "Sahyog Setu"
            desc = get("og:description") or get("description") or sec[5]
            own = page_card(request)
            if own:   # this page's own picture wins over any other og:image
                head = re.sub(r'<meta[^>]+(?:property|name)="(?:og:image(?::width|:height|:type|:alt)?|twitter:image)"[^>]*>\s*', "", head)
                body = head + body[i:]
                i = body.find("</head>")
                head = body[:i]
                img = own
            else:
                img = get("og:image")
                if not img or img.endswith(("logo.png", "blank.png")):
                    img = URL + sec[0] + ".png"
            url = BASE + request.get_full_path()
            add = []
            for k, v, prop in (("description", desc, False), ("og:title", title, True), ("og:description", desc, True),
                               ("og:type", "website", True), ("og:url", url, True), ("og:site_name", "Sahyog Setu", True),
                               ("og:image", img, True), ("twitter:title", title, False), ("twitter:description", desc, False),
                               ("twitter:image", img, False)):
                if not has(k):
                    add.append('<meta %s="%s" content="%s">' % ("property" if prop else "name", k, _attr(v)))
            if (URL in img or "/quiz/poster/" in img) and not has("og:image:width"):
                add += ['<meta property="og:image:width" content="1200">', '<meta property="og:image:height" content="630">']
            body = re.sub(r'(<meta name="twitter:card" content=")summary(")', r"\1summary_large_image\2", body, count=1)
            if not re.search(r'<meta[^>]+name="twitter:card"', head):
                add.append('<meta name="twitter:card" content="summary_large_image">')
            if add:
                i = body.find("</head>")
                body = body[:i] + "\n".join(add) + "\n" + body[i:]
            resp.content = body.encode("utf-8")
            if resp.has_header("Content-Length"):
                resp["Content-Length"] = str(len(resp.content))
        except Exception:
            pass
        return resp

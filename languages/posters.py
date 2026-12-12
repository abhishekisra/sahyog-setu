"""2026-12-12 (CEO: "social media post ke liye koi poster na bana pade"; "download ya share mein sahyog setu logo
aur uplift live foundation logo dono").

A ready social-media poster for any scheme, quiz, helpline, portal, document, licence, entity type or business
guide, drawn from the site's own data. Both logos (Sahyog Setu + Uplift Live Foundation), homepage colours,
English or Hindi (page language), 3 key points, QR code to the page and sahyogsetu.in.

    /poster/<kind>/<key>/<fmt>.png?lang=hi     fmt = post (1080x1080) or story (1080x1920)
    ?download=1 sends it as a file.

The same header (both logos) is used by the share pictures in share_preview.make_cards().
"""
import html as _html
import io
import os
import re

from django.conf import settings
from django.http import Http404, HttpResponse
from django.views.decorators.cache import cache_page
from PIL import Image, ImageDraw, ImageFont

from .utils import clean_language

BASE = "https://sahyogsetu.in"
HERE = os.path.dirname(__file__)
FONTS = os.path.join(settings.BASE_DIR, "quizzes/fonts")
SS_LOGO = "/var/www/html/assets/img/logo.png"
ULF_GREEN = os.path.join(HERE, "ulf-logo-green.png")
INK, DEEP, BAND, GOLD = "#14301F", "#33422F", "#33422F", "#FFD700"
PASTEL = {"scheme": "#E0EAFD", "quiz": "#FDF0DD", "helpline": "#D2F4F4", "portal": "#CAE4F7", "document": "#CAE4F7",
          "legal": "#FDF0DD", "org": "#D2F4F4", "guide": "#FDF0DD"}
KIND = {  # label en / hi
    "scheme": ("Government Scheme", "सरकारी योजना"), "quiz": ("Free Quiz with Certificate", "प्रमाण पत्र के साथ मुफ़्त क्विज़"),
    "helpline": ("Helpline", "हेल्पलाइन"), "portal": ("Government Portal", "सरकारी पोर्टल"),
    "document": ("Important Document", "ज़रूरी दस्तावेज़"), "legal": ("Business Licence", "व्यवसाय का लाइसेंस"),
    "org": ("Business Entity Type", "संस्था का प्रकार"), "guide": ("Small Business Guide", "छोटा व्यवसाय गाइड"),
    "topic": ("Know This", "यह जानना ज़रूरी है"), "promo": ("Sahyog Setu", "सहयोग सेतु"),
}
PASTEL.update({"topic": "#D2F4F4", "promo": "#FDF0DD"})
# Sahyog Setu promotion posters: key -> (colour, url, en(label,title,points), hi(label,title,points))
PROMO = {
    "sahyog": ("#E0EAFD", "/", ("Free for every citizen", "One place for government schemes and help",
               ["4,600+ central and state schemes", "Check which schemes fit you in 2 minutes", "Helplines, portals, documents and free quizzes"]),
               ("हर नागरिक के लिए मुफ़्त", "सरकारी योजनाएँ और मदद, एक ही जगह",
               ["4,600+ केंद्र और राज्य की योजनाएँ", "2 मिनट में जानें कौन सी योजना आपके लिए है", "हेल्पलाइन, पोर्टल, दस्तावेज़ और मुफ़्त क्विज़"])),
    "eligibility": ("#D2F4F4", "/eligibility", ("Check eligibility", "Which schemes are you eligible for?",
               ["Answer a few simple questions", "See the schemes that fit you", "No login, free, in English and Hindi"]),
               ("पात्रता जाँचें", "आप किन योजनाओं के पात्र हैं?", ["कुछ आसान सवालों के जवाब दें", "अपने लिए सही योजनाएँ देखें", "बिना लॉगिन, मुफ़्त, हिंदी और English में"])),
    "quiz": ("#FDF0DD", "/quizzes/", ("Free quizzes", "Learn, play and get a certificate",
               ["Government schemes, SHG, business, cyber safety", "Play alone or as a group in training", "Certificate when you pass"]),
               ("मुफ़्त क्विज़", "सीखें, खेलें और प्रमाण पत्र पाएँ", ["सरकारी योजनाएँ, SHG, व्यवसाय, साइबर सुरक्षा", "अकेले या ट्रेनिंग में समूह के साथ खेलें", "पास होने पर प्रमाण पत्र"])),
    "udyam": ("#FDF0DD", "/entrepreneurship-viewer/start/", ("Udyam Yatra", "8 steps to your own business",
               ["30 business guides with cost and machines", "Fill your project report for a bank loan", "Find loans: Mudra, PMEGP and more"]),
               ("उद्यम यात्रा", "अपने व्यवसाय के 8 चरण", ["लागत और मशीनों के साथ 30 व्यवसाय गाइड", "बैंक लोन के लिए प्रोजेक्ट रिपोर्ट भरें", "लोन खोजें: मुद्रा, PMEGP और अन्य"])),
    "shg": ("#D2F4F4", "/entrepreneurship-viewer/shg-legal-guide/", ("Self-Help Groups", "Run your SHG the right way",
               ["An SHG is never registered: you get an SHG code", "Keep registers, books and bank KYC up to date", "Bank loans, FSSAI, GST and insurance explained"]),
               ("स्वयं सहायता समूह", "अपना SHG सही तरीके से चलाएँ", ["SHG का पंजीकरण नहीं होता: SHG कोड मिलता है", "रजिस्टर, हिसाब और बैंक KYC समय पर रखें", "बैंक लोन, FSSAI, GST और बीमा की पूरी जानकारी"])),
    "cyber": ("#E0EAFD", "/pages-viewer/cyber-security/", ("Stay safe online", "Never share your OTP or PIN",
               ["Stop, verify, then proceed", "A UPI PIN is needed only to send money", "Fraud? Call 1930 or visit cybercrime.gov.in"]),
               ("ऑनलाइन सुरक्षित रहें", "OTP या PIN कभी किसी को न बताएँ", ["रुकें, जाँचें, फिर आगे बढ़ें", "UPI PIN केवल पैसे भेजने के लिए लगता है", "धोखा हुआ? 1930 पर कॉल करें या cybercrime.gov.in"])),
    "money": ("#CAE4F7", "/pages-viewer/livelihood/", ("Money matters", "Save a little, plan a lot",
               ["Make a monthly budget", "Save regularly in a bank or post office", "Pension and insurance schemes for workers"]),
               ("पैसे की समझ", "थोड़ी बचत, पक्की योजना", ["हर महीने का बजट बनाएँ", "बैंक या डाकघर में नियमित बचत करें", "कामगारों के लिए पेंशन और बीमा योजनाएँ"])),
    "partner": ("#E0EAFD", "/pages-viewer/3/", ("Partner with us", "Reach more people with government schemes",
               ["CSR and development partners welcome", "Training, quizzes and scheme camps on the ground", "Join Uplift Live Foundation on Sahyog Setu"]),
               ("साथ जुड़ें", "सरकारी योजनाओं को ज़्यादा लोगों तक पहुँचाएँ", ["CSR और विकास साझेदारों का स्वागत", "ज़मीन पर ट्रेनिंग, क्विज़ और योजना शिविर", "सहयोग सेतु पर उपलिफ्ट लाइव फ़ाउंडेशन के साथ जुड़ें"])),
}
DISCLAIMER = {
    "official": ("Sahyog Setu is not a government website. Information is from official sources; please check the official website before you apply.",
                 "सहयोग सेतु सरकारी वेबसाइट नहीं है। जानकारी आधिकारिक स्रोतों से है; आवेदन से पहले आधिकारिक वेबसाइट पर जाँच लें।"),
    "helpline": ("Numbers are from official sources and may change. Sahyog Setu is not a government website.",
                 "नंबर आधिकारिक स्रोतों से हैं और बदल सकते हैं। सहयोग सेतु सरकारी वेबसाइट नहीं है।"),
    "guide": ("Costs and figures are estimates for guidance only and differ by place. Please check before you invest.",
              "लागत और आँकड़े केवल अनुमान हैं और जगह के अनुसार बदलते हैं। निवेश से पहले जाँच लें।"),
}
DISC_KIND = {"scheme": "official", "legal": "official", "org": "official", "portal": "official", "document": "official", "helpline": "helpline", "guide": "guide"}
T = {"scan": ("Scan for full details", "पूरी जानकारी के लिए स्कैन करें"), "free": ("Free  ·  English and हिंदी", "मुफ़्त  ·  हिंदी और English")}


def font(bold, size):
    return ImageFont.truetype(os.path.join(FONTS, "NotoSansDevanagari-%s.ttf" % ("Bold" if bold else "Regular")), size)


def wrap(d, text, f, width, max_lines=None):
    words, lines, cur = (text or "").split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= width:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        while lines[-1] and d.textlength(lines[-1] + "…", font=f) > width:
            lines[-1] = lines[-1].rsplit(" ", 1)[0]
        lines[-1] += "…"
    return lines


def header(im, height):
    """White band. Uplift Live Foundation is the big brand: its full logo (with oval + tagline) leads on the left;
    Sahyog Setu sits on the right as "An initiative of Uplift Live Foundation". Gold line below."""
    W = im.size[0]
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, height], fill="white")
    d.rectangle([0, height, W, height + 8], fill=GOLD)
    pad = int(W * 0.045)
    ulf = Image.open(ULF_GREEN).convert("RGBA")
    ulf = ulf.crop(ulf.getbbox())
    uh = int(height * 0.80)
    ulf = ulf.resize((int(uh * ulf.size[0] / ulf.size[1]), uh), Image.LANCZOS)
    if ulf.size[0] > W * 0.56:
        uw = int(W * 0.56)
        ulf = ulf.resize((uw, int(uw * ulf.size[1] / ulf.size[0])), Image.LANCZOS)
    lg = Image.open(SS_LOGO).convert("RGBA")
    lh = int(height * 0.52)
    lg = lg.resize((int(lh * lg.size[0] / lg.size[1]), lh), Image.LANCZOS)
    nf = ImageFont.truetype(os.path.join(FONTS, "Cinzel-Bold.ttf"), int(height * 0.17))
    sf = font(False, int(height * 0.105))
    name, sub = "SAHYOG SETU", "An initiative of Uplift Live Foundation"
    tw_ = max(d.textlength(name, font=nf), d.textlength(sub, font=sf))
    x = W - pad - tw_
    lx = int(x - lg.size[0] - height * 0.08)
    room = lx - int(W * 0.035) - pad          # Uplift logo gets all the space left of the Sahyog block
    if ulf.size[0] > room:
        ulf = ulf.resize((room, int(room * ulf.size[1] / ulf.size[0])), Image.LANCZOS)
    im.paste(ulf, (pad, (height - ulf.size[1]) // 2), ulf)
    im.paste(lg, (lx, (height - lh) // 2), lg)
    d.text((x, height * 0.27), name, font=nf, fill=DEEP)
    d.text((x, height * 0.54), sub, font=sf, fill="#4B5A51")
    return d


def deco(im, bg, band):
    """Soft background: two large circles in a deeper shade of the card colour, and a thin gold arc."""
    W, H = im.size
    r, g, b = Image.new("RGB", (1, 1), bg).getpixel((0, 0))
    deep = (int(r * .90), int(g * .92), int(b * .92))
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lay)
    R = int(W * .55)
    ld.ellipse([W - R * .9, band - R * .35, W + R * 1.1, band + R * 1.65], fill=deep + (255,))
    R2 = int(W * .35)
    ld.ellipse([-R2 * .6, H - R2 * 1.6, R2 * 1.4, H + R2 * .4], fill=deep + (255,))
    im.paste(lay, (0, 0), lay)


def paste_footer(im, lang):
    """Designed footer (poster_assets/footer-<lang>.png, drawn once by make_footer.py): Uplift social icons + website."""
    f = Image.open(os.path.join(HERE, "poster_assets", "footer-%s.png" % ("hi" if lang == "hi" else "en"))).convert("RGBA")
    W, H = im.size
    if f.size[0] != W:
        f = f.resize((W, int(f.size[1] * W / f.size[0])), Image.LANCZOS)
    im.paste(f, (0, H - f.size[1]), f)


def qr_image(url, px):
    from reportlab.graphics.barcode.qr import QrCodeWidget
    w = QrCodeWidget(url)
    w.qr.make()
    m, n = w.qr.modules, w.qr.moduleCount
    border = 2
    cell = max(1, px // (n + border * 2))
    img = Image.new("RGB", ((n + border * 2) * cell,) * 2, "white")
    d = ImageDraw.Draw(img)
    for r in range(n):
        for c in range(n):
            if m[r][c]:
                x, y = (c + border) * cell, (r + border) * cell
                d.rectangle([x, y, x + cell - 1, y + cell - 1], fill="#14301F")
    return img.resize((px, px), Image.NEAREST)


# ---------------------------------------------------------------- text from the records
def plain(s):
    s = re.sub(r"<(style|script|xml)\b.*?</\1>|<!--.*?-->", " ", s or "", flags=re.S | re.I)
    s = re.sub(r"/\*\s*Style Definitions.*?\}", " ", s, flags=re.S)
    return s


def points(*fields, n=3, limit=95):
    """Up to n short points: list items first, then sentences."""
    out = []
    for f in fields:
        f = plain(f)
        items = [re.sub(r"\s+", " ", _html.unescape(re.sub("<[^>]+>", " ", x))).strip() for x in re.findall(r"<li[^>]*>(.*?)</li>", f, re.S)]
        if not items:
            txt = re.sub(r"\s+", " ", _html.unescape(re.sub("<[^>]+>", " ", f))).strip()
            items = [x.strip() for x in re.split(r"(?<=[.।!?])\s+", txt)]
        for x in items:
            x = re.sub(r"^(FAQ|More Details|Online Apply|Offline Apply)\b.*", "", x).strip(" •-:")
            if len(x) < 12 or x in out:
                continue
            if len(x) > limit:
                x = x[:limit].rsplit(" ", 1)[0] + "…"
            out.append(x)
            if len(out) >= n:
                return out
    return out


def content(kind, key, lang):
    """-> dict(title, sub, points, url) or raise Http404."""
    hi = lang == "hi"
    q = "?lang=hi" if hi else ""
    try:
        if kind == "scheme":
            from schemes.models import Schemes
            o = Schemes.objects.get(pk=int(key), status=1)
            sub = (o.state.state if o.state_id else ("केंद्र सरकार की योजना" if hi else "Central Government Scheme"))
            return {"title": o.field_for("title", lang), "sub": sub,
                    "points": points(o.field_for("eligibility", lang), o.field_for("description", lang)),
                    "url": f"{BASE}/scheme-viewer/?scheme={o.pk}" + ("&lang=hi" if hi else "")}
        if kind == "quiz":
            from quizzes.models import Quizzes
            o = Quizzes.objects.get(slug=key, status=True)
            n = o.questions_per_attempt
            pts = (["%d सवाल, आसान भाषा में" % n, "पास होने पर प्रमाण पत्र", "अकेले या समूह में खेलें, बिना लॉगिन"] if hi else
                   ["%d practical questions" % n, "Certificate when you pass", "Play alone or as a group, no login needed"])
            return {"title": o.title_for(lang), "sub": KIND["quiz"][1 if hi else 0], "points": pts, "url": f"{BASE}/quiz/{o.slug}/{q}"}
        if kind == "helpline":
            from helplines.models import Helplines
            o = Helplines.objects.get(pk=int(key), status=1)
            num = next((d for d in re.split(r"[^0-9]+", o.number or "") if d), o.number or "")
            pts = (["टोल-फ्री नंबर", "मदद के लिए सीधे कॉल करें", "सभी हेल्पलाइन: sahyogsetu.in"] if hi else
                   ["Toll-free number", "Call directly for help", "All helplines: sahyogsetu.in"])
            return {"title": o.field_for("title", lang), "big": o.number or num, "sub": KIND["helpline"][1 if hi else 0],
                    "points": pts, "url": f"{BASE}/helplines-viewer/{q}"}
        if kind in ("portal", "document", "legal", "org"):
            if kind == "portal":
                from important_portals.models import Important_Portals as M
                url = "/important-portals-viewer/?portal=%s"
            elif kind == "document":
                from important_documents.models import Important_Documents as M
                url = "/important-documents-viewer/?document=%s"
            elif kind == "legal":
                from entrepreneurship.legal_registrations.models import Legal_Registrations as M
                url = "/entrepreneurship/legal-registrations-viewer/?registration=%s"
            else:
                from entrepreneurship.organization_registrations.models import Organization_Registration as M
                url = "/entrepreneurship/organization-registrations-viewer/?registration=%s"
            o = M.objects.get(pk=int(key), status=1)
            fields = [o.field_for(f, lang) for f in ("eligibility", "description") if hasattr(o, f)]
            return {"title": o.field_for("title", lang).strip(), "sub": KIND[kind][1 if hi else 0], "points": points(*fields),
                    "url": BASE + url % o.pk + ("&lang=hi" if hi else "")}
        if kind == "promo":
            col, path, en, hin = PROMO[key]
            lab, title, pts = hin if hi else en
            return {"title": title, "label": lab, "points": pts, "colour": col, "url": BASE + path + (("&" if "?" in path else "?") + "lang=hi" if hi else "")}
        if kind == "topic":
            from schemes import topics as TP
            tp = TP.TOPICS[key][lang if lang in ("en", "hi") else "en"]
            pts = [re.sub(r"\{[a-z_]+\}", "", p).strip() for p in tp.get("points", [])]
            pts = [p if len(p) <= 100 else p[:100].rsplit(" ", 1)[0] + "…" for p in pts if p]
            return {"title": tp.get("short") or tp["title"], "label": KIND["topic"][1 if hi else 0], "sub": tp.get("desc", "")[:90].rsplit(" ", 1)[0] if len(tp.get("desc", "")) > 90 else tp.get("desc", ""),
                    "points": pts[:3], "url": f"{BASE}/pages-viewer/{key}/{q}"}
        if kind == "guide":
            from entrepreneurship.udyam_data import BY_SLUG
            b = BY_SLUG[key][lang if lang in ("en", "hi") else "en"]
            lst = lambda v: v if isinstance(v, list) else []
            pts = [b.get("summary", "")]
            if lst(b.get("machines")):
                pts.append(("मशीनें: " if hi else "Machines: ") + ", ".join(lst(b["machines"])[:3]))
            if lst(b.get("sell")):
                pts.append(("कहाँ बेचें: " if hi else "Sell to: ") + ", ".join(lst(b["sell"])[:2]))
            pts = [p if len(p) <= 110 else p[:110].rsplit(" ", 1)[0] + "…" for p in pts if p]
            return {"title": b["name"], "sub": KIND["guide"][1 if hi else 0], "points": pts[:3],
                    "url": f"{BASE}/entrepreneurship-viewer/business-guides/{key}/{q}"}
    except (Exception,) as e:  # missing / switched off record
        raise Http404(str(e)[:80])
    raise Http404("kind")


def render(kind, key, fmt="post", lang="en", _shift=None, links=None):
    c = content(kind, key, lang)
    if lang == "hi" and not re.search("[\u0900-\u097F]", c["title"]):
        lang = "en"   # no Hindi text for this record yet: one language on the poster, never a mix
        c = content(kind, key, lang)
    hi = lang == "hi"
    W, H = (1080, 1920) if fmt == "story" else (1080, 1080)
    bg = c.get("colour") or PASTEL.get(kind, "#E0EAFD")
    im = Image.new("RGB", (W, H), bg)
    band = 190 if fmt == "story" else 170
    deco(im, bg, band)
    d = header(im, band)
    x, y, tw = 70, band + (90 if fmt == "story" else 50) + (_shift or 0), W - 140
    lab = c.get("label") or KIND[kind][1 if hi else 0]
    lf = font(True, 30)
    d.rounded_rectangle([x, y, x + d.textlength(lab, font=lf) + 44, y + 54], radius=27, fill=DEEP)
    d.text((x + 22, y + 7), lab, font=lf, fill=GOLD)
    y += 84
    if c.get("big"):
        d.text((x, y - 10), c["big"], font=font(True, 150), fill=INK)
        y += 190
    size = 76 if fmt == "story" else 58
    while size > 40 and len(wrap(d, c["title"], font(True, size), tw)) > (4 if fmt == "story" else 3):
        size -= 4
    tf = font(True, size)
    if links is not None:
        links.append((x, y, tw, int(size * 1.32) * len(wrap(d, c["title"], tf, tw, 4 if fmt == "story" else 3)), c["url"]))
        links.append((W - int(W * 0.045) - int(W * 0.40), 0, int(W * 0.40), band, "https://www.upliftlivefoundation.org/"))
        links.append((0, 0, int(W * 0.5), band, "https://sahyogsetu.in/"))
    for ln in wrap(d, c["title"], tf, tw, 4 if fmt == "story" else 3):
        d.text((x, y), ln, font=tf, fill=INK)
        y += int(size * 1.32)
    if c.get("sub") and c["sub"] != lab:
        sf_ = font(False, 40 if fmt == "story" else 34)
        for ln in wrap(d, c["sub"], sf_, tw, 2):
            d.text((x, y + 4), ln, font=sf_, fill=DEEP)
            y += 50 if fmt == "story" else 44
        y += 8
    y += 52 if fmt == "post" else 110
    pf = font(False, 42 if fmt == "story" else 32)
    qr_px = 360 if fmt == "story" else 210
    foot = 150
    room_w = tw if fmt == "story" else tw - qr_px - 30
    disc = ""   # CEO 12-12: disclaimer belongs on the portal pages, not on posters
    max_y = H - foot - (qr_px + 120 if fmt == "story" else 40) - (70 if disc else 0)
    card_top = y - 26
    fits = []
    yy = y
    for p in c["points"]:
        lines = wrap(d, p, pf, room_w - 110, 3)
        h = len(lines) * (56 if fmt == "story" else 42) + 22
        if yy + h > max_y:
            break
        fits.append(p)
        yy += h
    if fits:
        d.rounded_rectangle([x - 4, card_top, x + room_w, yy + 10], radius=22, fill="white")
    x += 26
    for p in fits:
        lines = wrap(d, p, pf, room_w - 110, 3)
        if y + len(lines) * (56 if fmt == "story" else 42) > max_y:
            break
        o = 14 if fmt == "story" else 8
        d.ellipse([x, y + o, x + 34, y + o + 34], fill=GOLD)
        d.line([(x + 9, y + o + 17), (x + 15, y + o + 24), (x + 26, y + o + 9)], fill=INK, width=4)
        for ln in lines:
            d.text((x + 56, y), ln, font=pf, fill=INK)
            y += 56 if fmt == "story" else 42
        y += 22
    x -= 26
    qr = qr_image(c["url"], qr_px)
    if fmt == "story":
        if _shift is None:   # story: centre the whole block (text + QR) between the two bands
            used = y + 90 + qr_px + 60 - (band + 90)
            return render(kind, key, fmt, lang, max(0, (H - foot - band - 40 - used) // 2 - 50), links)
        qx, qy = (W - qr_px) // 2, y + 90
    else:
        qx, qy = W - 70 - qr_px, H - foot - qr_px - 70
    d.rounded_rectangle([qx - 14, qy - 14, qx + qr_px + 14, qy + qr_px + 14], radius=18, fill="white", outline="#D5DED7", width=2)
    im.paste(qr, (qx, qy))
    if links is not None:
        links.append((qx - 14, qy - 14, qr_px + 28, qr_px + 60, c["url"]))
    st = T["scan"][1 if hi else 0]
    sf = font(True, 26)
    d.text((qx + (qr_px - d.textlength(st, font=sf)) / 2, qy + qr_px + 22), st, font=sf, fill=INK)
    if disc:   # small disclaimer line just above the footer
        dfnt = font(False, 21 if fmt == "post" else 24)
        dw = (W - 140 - qr_px - 130) if fmt == "post" else W - 140
        dl = wrap(d, disc, dfnt, dw, 3)
        dy = H - foot - 22 - len(dl) * (28 if fmt == "post" else 32)
        if fmt == "story":
            dy = max(dy, qy + qr_px + 70)
        for ln in dl:
            d.text((70, dy), ln, font=dfnt, fill="#4B5A51")
            dy += 28 if fmt == "post" else 32
    paste_footer(im, lang)
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


# ---------------------------------------------------------------- link preview card (1200x630)
def render_card(kind, key, lang="en"):
    """The picture Facebook, LinkedIn, X and WhatsApp show when THIS page's link is shared (og:image)."""
    c = content(kind, key, lang)
    if lang == "hi" and not re.search("[\u0900-\u097F]", c["title"]):
        lang = "en"
        c = content(kind, key, lang)
    hi = lang == "hi"
    W, H = 1200, 630
    bg = c.get("colour") or PASTEL.get(kind, "#E0EAFD")
    im = Image.new("RGB", (W, H), bg)
    band = 128
    deco(im, bg, band)
    d = header(im, band)
    x, tw = 64, W - 128
    y = band + 40
    lab = c.get("label") or KIND[kind][1 if hi else 0]
    lf = font(True, 28)
    d.rounded_rectangle([x, y, x + d.textlength(lab, font=lf) + 40, y + 50], radius=25, fill=DEEP)
    d.text((x + 20, y + 6), lab, font=lf, fill=GOLD)
    y += 70
    if c.get("big"):
        d.text((x, y - 12), c["big"], font=font(True, 110), fill=INK)
        y += 130
    size = 60
    while size > 38 and len(wrap(d, c["title"], font(True, size), tw)) > 2:
        size -= 4
    tf = font(True, size)
    for ln in wrap(d, c["title"], tf, tw, 2):
        d.text((x, y), ln, font=tf, fill=INK)
        y += int(size * 1.28)
    sub = c.get("sub") if c.get("sub") and c.get("sub") != lab else (c["points"][0] if c.get("points") else "")
    if sub and y < H - 230:
        for ln in wrap(d, sub, font(False, 30), tw, 1):
            d.text((x, y + 6), ln, font=font(False, 30), fill=DEEP)
    paste_footer(im, lang)
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


# ---------------------------------------------------------------- LinkedIn (donors, CSR, founders, NGO partners)
LI = {
    "impact": ("Sahyog Setu in numbers", "A free digital bridge between citizens and government schemes, run by Uplift Live Foundation.",
               "Partner with us to take it to more districts"),
    "partner": ("Partner with us", "CSR teams, foundations and donors: one ready platform to reach citizens with schemes, skills and safety.",
                "Write to connect@upliftlivefoundation.org"),
    "ngo": ("NGOs: use Sahyog Setu free in your work", "Schemes, eligibility checks, quizzes with certificates and group quiz shows for your trainings.",
            "Let's collaborate: connect@upliftlivefoundation.org"),
    "founders": ("Grassroots entrepreneurs need a start", "Udyam Yatra: 8 free steps from business idea to project report, licences and loans.",
                 "Incubators and founders: work with us"),
}
LI_PHOTO = {"impact": "camp-2.webp", "partner": "camp-1.webp", "ngo": "camp-3.webp", "founders": "camp-2.webp"}
LI_POINTS = {
    "partner": ["Ready platform: 4,600+ schemes, quizzes and certificates", "Training on the ground with SHGs, youth and workers",
                "District-wise reach reports, privacy-safe", "Your programme name on quizzes and certificates"],
    "ngo": ["No cost, no login needed for participants", "Group quiz shows for one laptop or projector",
            "Certificates in the group's own name", "Topic-wise results for your next session"],
    "founders": ["30 business guides with cost, machines and markets", "Fillable bank-format project report",
                 "Licences: Udyam, FSSAI, GST, trademark", "Loan finder: Mudra, PMEGP, Stand-Up India"],
}


def impact_numbers():
    from quizzes.models import QuizAttempt
    from schemes.models import Schemes
    qa = QuizAttempt.objects.filter(completed_at__isnull=False)
    places = {p.strip() for p in qa.exclude(place="").values_list("place", flat=True)}
    states = {p.split(",")[-1].strip() for p in places}
    fmt = lambda n: f"{n:,}"
    return [(fmt(Schemes.objects.filter(status=1).count()), "schemes listed"), (fmt(qa.count()), "quizzes completed"),
            (fmt(qa.filter(passed=True).count()), "certificates earned"), (f"{len(places)} / {len(states)}", "districts / states reached")]


def render_linkedin(key):
    if key not in LI:
        raise Http404
    title, lead, cta = LI[key]
    W, H = 1080, 1350
    im = Image.new("RGB", (W, H), "white")
    band = 170
    d = header(im, band)
    x, tw = 70, W - 140
    y = band + 70
    d.rectangle([x, y, x + 90, y + 8], fill=GOLD)
    y += 40
    tf = font(True, 64)
    for ln in wrap(d, title, tf, tw, 3):
        d.text((x, y), ln, font=tf, fill=INK); y += 84
    y += 10
    lf = font(False, 34)
    for ln in wrap(d, lead, lf, tw, 3):
        d.text((x, y), ln, font=lf, fill="#4B5A51"); y += 48
    y += 40
    if key == "impact":
        nums = impact_numbers()
        cw, ch, gap = (tw - 30) // 2, 190, 26
        cols = ["#E0EAFD", "#D2F4F4", "#FDF0DD", "#CAE4F7"]
        for i, (n, l) in enumerate(nums):
            cx, cy = x + (i % 2) * (cw + gap), y + (i // 2) * (ch + gap)
            d.rounded_rectangle([cx, cy, cx + cw, cy + ch], radius=22, fill=cols[i])
            d.text((cx + 34, cy + 34), n, font=font(True, 76), fill=INK)
            d.text((cx + 36, cy + 122), l, font=font(False, 30), fill=DEEP)
        y += 2 * ch + gap + 30
    else:
        pf = font(False, 32)
        for p in LI_POINTS[key]:
            lines = wrap(d, p, pf, tw - 110, 2)
            h = 30 + 44 * len(lines)
            d.rounded_rectangle([x, y, x + tw, y + h], radius=18, fill="#F4F7F4")
            d.ellipse([x + 22, y + 22, x + 58, y + 58], fill=GOLD)
            d.line([(x + 31, y + 40), (x + 38, y + 48), (x + 50, y + 31)], fill=INK, width=4)
            for i, ln in enumerate(lines):
                d.text((x + 80, y + 14 + 44 * i), ln, font=pf, fill=INK)
            y += h + 14
        y += 16
    foot = 150
    ph_h = H - foot - 40 - 90 - y
    if ph_h > 120:   # real field photo from an Uplift scheme camp in the free space
        ph = Image.open(os.path.join(HERE, "poster_photos", LI_PHOTO.get(key, "camp-2.webp"))).convert("RGB")
        r = max(tw / ph.size[0], ph_h / ph.size[1])
        ph = ph.resize((int(ph.size[0] * r) + 1, int(ph.size[1] * r) + 1), Image.LANCZOS)
        ox, oy = (ph.size[0] - tw) // 2, (ph.size[1] - ph_h) // 2
        ph = ph.crop((ox, oy, ox + tw, oy + ph_h))
        mask = Image.new("L", ph.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, tw - 1, ph_h - 1], radius=22, fill=255)
        im.paste(ph, (x, y), mask)
    cf = font(True, 32)
    cw_ = d.textlength(cta, font=cf) + 60
    d.rounded_rectangle([x, H - foot - 96, x + cw_, H - foot - 34], radius=31, fill=DEEP)
    d.text((x + 30, H - foot - 90), cta, font=cf, fill=GOLD)
    paste_footer(im, "en")
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


@cache_page(60 * 60 * 6)
def poster(request, kind, key, fmt):
    fmt = fmt[:-4] if fmt.endswith(".png") else fmt
    if kind == "linkedin":   # drawn every morning by make_linkedin_posters (browser-made, with live numbers)
        from django.shortcuts import redirect
        if not re.fullmatch(r"(impact|partner|ngo|founders)(-photo)?", key) or fmt not in ("post", "post.pdf"):
            raise Http404
        return redirect("/public/static/share/linkedin-%s.%s" % (key, "pdf" if fmt.endswith(".pdf") else "png"))
    if kind not in KIND or fmt not in ("post", "story", "card", "post.pdf", "story.pdf"):
        raise Http404
    lang = "hi" if clean_language(request.GET.get("lang", "en")) == "hi" else "en"
    if fmt == "card":
        return HttpResponse(render_card(kind, key, lang), content_type="image/png")
    if fmt.endswith(".pdf"):   # same poster with real links (icons, website, QR, heading)
        from .poster_pdf import to_pdf
        lk = []
        png = render(kind, key, fmt[:-4], lang, links=lk)
        resp = HttpResponse(to_pdf(png, lk), content_type="application/pdf")
        resp["Content-Disposition"] = '%s; filename="sahyog-setu-%s-%s.pdf"' % ("attachment" if request.GET.get("download") else "inline",
                                                                               kind, re.sub(r"[^a-z0-9-]", "", str(key).lower())[:40])
        return resp
    resp = HttpResponse(render(kind, key, fmt, lang), content_type="image/png")
    if request.GET.get("download"):
        resp["Content-Disposition"] = 'attachment; filename="sahyog-setu-%s-%s-%s.png"' % (kind, re.sub(r"[^a-z0-9-]", "", str(key).lower())[:40], fmt)
    return resp

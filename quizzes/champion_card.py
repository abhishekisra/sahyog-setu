"""2026-12-09 (user: "champion ka aisa certificate aaye ki wo post kare sidhi ke saath" + "text na kate").

Jaagruk Champion certificate made for posting (WhatsApp status / Facebook / Instagram): 1080 x 1350 (4:5).
The 12-step ladder is drawn as a real staircase, with a pin on the step the player reached (a star on top when
all 12 were climbed), safe steps marked, points on every step, the player's name, points, quiz, date, a
certificate number and a QR code to play. Text in the player's language (fonts for Hindi, Marathi, Gujarati,
Tamil, Telugu + English). No text is ever cut: every line is wrapped and then shrunk until it fits its box.
Our own look -- no TV-show names, logos or colours.
"""
import io
import os
import re

from django.conf import settings
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

W, H = 1080, 1350
GOLD, GOLD_HI, INK, SOFT = (201, 162, 39), (255, 215, 94), (244, 239, 225), (173, 194, 177)
BG_TOP, BG_BOT = (16, 34, 24), (31, 58, 40)
FDIR = os.path.join(settings.BASE_DIR, "quizzes/fonts")
SAHYOG_LOGO = os.path.join(os.path.dirname(__file__), "assets", "sahyog-portal-logo.png")   # 2026-12-09: same logo as the portal header (hands circle)
ULF_WHITE = os.path.join(settings.BASE_DIR, "quizzes/assets/ulf-logo-wide-white-nt.png")

SCRIPT_FONT = {"hi": "NotoSansDevanagari", "mr": "NotoSansDevanagari", "gu": "NotoSansGujarati",
               "ta": "NotoSansTamil", "te": "NotoSansTelugu", "en": "NotoSansDevanagari",
               "bn": "NotoSansBengali", "or": "NotoSansOriya"}     # 2026-12-11
LATIN_FONT = "NotoSansDevanagari"            # has full Latin as well

T = {
    "en": {"kicker": "SAHYOG SETU HONOUR", "title": "Jaagruk Champion", "sub": "Certificate",
           "climbed": "climbed the ladder of knowledge in {quiz}", "step": "Step {s} of 12", "pts": "{p} Gyan Ank",
           "won": "Climbed all 12 steps!", "here": "Reached here", "play": "Can you climb higher?", "scan": "Scan and play",
           "note": "Gyan Ank are points only, not money.", "no": "Certificate no."},
    "hi": {"kicker": "सहयोग सेतु सम्मान", "title": "जागरूक चैंपियन", "sub": "प्रमाण पत्र",
           "climbed": "ने {quiz} की ज्ञान सीढ़ी चढ़ी", "step": "सीढ़ी {s} / 12", "pts": "{p} ज्ञान अंक",
           "won": "पूरी 12 सीढ़ियाँ चढ़ लीं!", "here": "यहाँ तक पहुँचे", "play": "क्या आप इससे ऊपर जा सकते हैं?",
           "scan": "स्कैन करके खेलें", "note": "ज्ञान अंक सिर्फ़ अंक हैं, पैसे नहीं।", "no": "प्रमाण पत्र संख्या"},
    "mr": {"kicker": "सहयोग सेतू सन्मान", "title": "जागरूक चॅम्पियन", "sub": "प्रमाणपत्र",
           "climbed": "यांनी {quiz} ची ज्ञानाची शिडी चढली", "step": "पायरी {s} / 12", "pts": "{p} ज्ञान गुण",
           "won": "सर्व 12 पायऱ्या चढल्या!", "here": "इथपर्यंत पोहोचले", "play": "तुम्ही यापेक्षा वर जाऊ शकता का?",
           "scan": "स्कॅन करून खेळा", "note": "ज्ञान गुण फक्त गुण आहेत, पैसे नाहीत.", "no": "प्रमाणपत्र क्रमांक"},
    "gu": {"kicker": "સહયોગ સેતુ સન્માન", "title": "જાગૃત ચેમ્પિયન", "sub": "પ્રમાણપત્ર",
           "climbed": "એ {quiz}ની જ્ઞાનની સીડી ચઢી", "step": "સીડી {s} / 12", "pts": "{p} જ્ઞાન અંક",
           "won": "બધી 12 સીડી ચઢી ગયા!", "here": "અહીં સુધી પહોંચ્યા", "play": "શું તમે આનાથી ઉપર જઈ શકો?",
           "scan": "સ્કેન કરીને રમો", "note": "જ્ઞાન અંક માત્ર અંક છે, પૈસા નહીં.", "no": "પ્રમાણપત્ર નંબર"},
    "ta": {"kicker": "சஹயோக் சேது கௌரவம்", "title": "விழிப்புணர்வு சாம்பியன்", "sub": "சான்றிதழ்",
           "climbed": "{quiz} அறிவு ஏணியில் ஏறினார்", "step": "படி {s} / 12", "pts": "{p} அறிவு மதிப்பெண்",
           "won": "12 படிகளையும் ஏறிவிட்டார்!", "here": "இங்கே வரை", "play": "நீங்கள் இன்னும் மேலே ஏற முடியுமா?",
           "scan": "ஸ்கேன் செய்து விளையாடுங்கள்", "note": "அறிவு மதிப்பெண் வெறும் மதிப்பெண் மட்டுமே, பணம் அல்ல.", "no": "சான்றிதழ் எண்"},
    "te": {"kicker": "సహయోగ్ సేతు గౌరవం", "title": "జాగృత ఛాంపియన్", "sub": "ప్రశంసా పత్రం",
           "climbed": "{quiz} జ్ఞాన నిచ్చెన ఎక్కారు", "step": "మెట్టు {s} / 12", "pts": "{p} జ్ఞాన పాయింట్లు",
           "won": "12 మెట్లూ ఎక్కారు!", "here": "ఇక్కడి వరకు", "play": "మీరు ఇంకా పైకి ఎక్కగలరా?",
           "scan": "స్కాన్ చేసి ఆడండి", "note": "జ్ఞాన పాయింట్లు కేవలం పాయింట్లు మాత్రమే, డబ్బు కాదు.", "no": "పత్రం సంఖ్య"},
}

from .lang_bnor import CARD as _BNOR   # 2026-12-11 Bengali + Odia
T.update(_BNOR)

_cache = {}


def _font(family, bold, size):
    key = (family, bold, size)
    if key not in _cache:
        _cache[key] = ImageFont.truetype(os.path.join(FDIR, f"{family}-{'Bold' if bold else 'Regular'}.ttf"), size)
    return _cache[key]


def _runs(text, lang):
    """Split into (text, family) runs: Indian-script letters in the script font, everything else (Latin letters,
    digits, punctuation, spaces) in the Latin font, so no character ever shows as an empty box."""
    fam = SCRIPT_FONT.get(lang, LATIN_FONT)
    if fam == LATIN_FONT:
        return [(text, LATIN_FONT)]
    out = []
    for ch in text:
        f = fam if "\u0900" <= ch <= "\u0dff" else (out[-1][1] if (ch == " " and out) else LATIN_FONT)
        if out and out[-1][1] == f:
            out[-1] = (out[-1][0] + ch, f)
        else:
            out.append((ch, f))
    return out


def _width(text, lang, bold, size):
    return sum(_font(f, bold, size).getlength(t) for t, f in _runs(text, lang))


def _wrap(text, lang, bold, size, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if not cur or _width(t, lang, bold, size) <= maxw:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def fit(text, lang, bold, size, maxw, max_lines=2, min_size=18):
    """Largest size <= size at which the text fits maxw in at most max_lines lines (never cut)."""
    s = size
    while s > min_size:
        lines = _wrap(text, lang, bold, s, maxw)
        if len(lines) <= max_lines and all(_width(l, lang, bold, s) <= maxw for l in lines):
            return lines, s
        s -= 2
    return _wrap(text, lang, bold, min_size, maxw), min_size


def draw_text(d, cx, y, text, lang, bold, size, fill, maxw, max_lines=2, gap=1.18, shadow=False):
    """Centred, wrapped, auto-shrunk text. Returns the y below it."""
    lines, s = fit(text, lang, bold, size, maxw, max_lines)
    for line in lines:
        x = cx - _width(line, lang, bold, s) / 2
        for t, fam in _runs(line, lang):
            f = _font(fam, bold, s)
            if shadow:
                d.text((x + 2, y + 3), t, font=f, fill=(0, 0, 0))
            d.text((x, y), t, font=f, fill=fill)
            x += f.getlength(t)
        y += int(s * gap)
    return y


def _short(n):
    if n >= 100000:
        return f"{n // 100000}L"
    if n >= 1000:
        return f"{n // 1000}K"
    return str(n)


def _qr(url, px):
    from reportlab.graphics.barcode.qr import QrCodeWidget
    w = QrCodeWidget(url)
    w.qr.make()
    m, n = w.qr.modules, w.qr.moduleCount
    border = 2
    img = Image.new("RGB", (n + border * 2, n + border * 2), "white")
    for r in range(n):
        for c in range(n):
            if m[r][c]:
                img.putpixel((c + border, r + border), (16, 34, 24))
    return img.resize((px, px), Image.NEAREST)


def _star(d, cx, cy, r, fill):
    import math
    pts = []
    for i in range(10):
        rr = r if i % 2 == 0 else r * 0.45
        a = math.pi / 2 + i * math.pi / 5
        pts.append((cx + rr * math.cos(a), cy - rr * math.sin(a)))
    d.polygon(pts, fill=fill, outline=(120, 90, 10))


def _paste(base, path, cx, cy, bw, bh, circle_bg=False):
    if not os.path.exists(path):
        return
    with Image.open(path) as src:
        im = ImageOps.exif_transpose(src).convert("RGBA")
    im.thumbnail((bw, bh), Image.LANCZOS)
    if circle_bg:
        r = max(im.width, im.height) // 2 + 8
        disc = Image.new("RGBA", (r * 2, r * 2), (0, 0, 0, 0))
        ImageDraw.Draw(disc).ellipse([0, 0, r * 2 - 1, r * 2 - 1], fill=(255, 255, 255, 255))
        base.alpha_composite(disc, (int(cx - r), int(cy - r)))
    base.alpha_composite(im, (int(cx - im.width / 2), int(cy - im.height / 2)))


def render(name, lang, step, points, quiz_title, date_text, cert_no, play_url, ladder, safe_steps, won):
    lang = lang if lang in T else "en"
    s = T[lang]
    im = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(im)
    for y in range(H):                                   # background
        k = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(BG_TOP[i] + (BG_BOT[i] - BG_TOP[i]) * k) for i in range(3)) + (255,))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))       # soft gold light behind the ladder
    ImageDraw.Draw(glow).ellipse([140, 470, 940, 1080], fill=(201, 162, 39, 60))
    im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(90)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([24, 24, W - 24, H - 24], radius=36, outline=GOLD, width=6)
    d.rounded_rectangle([38, 38, W - 38, H - 38], radius=28, outline=(201, 162, 39, 110), width=2)

    # logos
    _paste(im, SAHYOG_LOGO, 112, 102, 116, 116)
    _paste(im, ULF_WHITE, W - 185, 104, 240, 72)
    d = ImageDraw.Draw(im)

    draw_text(d, W / 2, 88, s["kicker"], lang, True, 24, GOLD_HI, 480, 1)
    y = draw_text(d, W / 2, 170, s["title"], lang, True, 74, (255, 255, 255), 940, 1, shadow=True)
    y = draw_text(d, W / 2, y - 4, s["sub"], lang, False, 30, GOLD_HI, 700, 1)
    y = draw_text(d, W / 2, y + 14, name or "—", lang, True, 60, GOLD_HI, 920, 2, gap=1.12, shadow=True)
    y = draw_text(d, W / 2, y + 2, s["climbed"].format(quiz=quiz_title), lang, False, 30, INK, 900, 2)

    # the staircase
    text_bottom = y
    top, bottom, left, right = max(y + 150, 560), 975, 90, 990
    n = len(ladder)
    base = 52                                            # every step tall enough for its points label
    sw, sh = (right - left) / n, (bottom - top - base) / n
    for i in range(n):
        x0, x1 = left + i * sw, left + (i + 1) * sw - 4
        y0 = bottom - base - (i + 1) * sh
        reached = i < step
        fill = (217, 178, 58, 255) if reached else (34, 58, 43, 235)
        d.rectangle([x0, y0, x1, bottom], fill=fill, outline=GOLD, width=2)
        d.rectangle([x0, y0, x1, y0 + 6], fill=(255, 226, 120, 255) if reached else (60, 92, 70, 255))
        lab = _short(ladder[i])
        f = _font(LATIN_FONT, True, 20)
        d.text(((x0 + x1) / 2 - f.getlength(lab) / 2, y0 + 12), lab, font=f, fill=(16, 34, 24) if reached else SOFT)
        num = str(i + 1)                                 # step number in a circle under the staircase
        f2 = _font(LATIN_FONT, True, 20)
        cx = (x0 + x1) / 2
        d.ellipse([cx - 16, bottom + 8, cx + 16, bottom + 40], fill=GOLD if reached else (34, 58, 43), outline=GOLD, width=2)
        d.text((cx - f2.getlength(num) / 2, bottom + 10), num, font=f2, fill=(16, 34, 24) if reached else SOFT)
        if (i + 1) in safe_steps:                       # safe step: small gold shield-like badge
            cx, cy = (x0 + x1) / 2, y0 - 16
            d.polygon([(cx - 11, cy - 10), (cx + 11, cy - 10), (cx + 11, cy + 2), (cx, cy + 12), (cx - 11, cy + 2)],
                      fill=GOLD_HI, outline=(120, 90, 10))
    # marker on the reached step
    if step:
        i = step - 1
        cx, ty = left + i * sw + (sw - 4) / 2, bottom - base - (i + 1) * sh
        if won:
            _star(d, cx, ty - 46, 36, GOLD_HI)
        else:
            d.line([(cx, ty - 4), (cx, ty - 74)], fill=(255, 255, 255), width=4)
            d.polygon([(cx, ty - 74), (cx + 40, ty - 62), (cx, ty - 50)], fill=(230, 80, 60))
        lines, sz = fit(s["won"] if won else s["here"], lang, True, 24, 260, 2)
        bw = max(_width(l, lang, True, sz) for l in lines) + 28
        bh = len(lines) * int(sz * 1.2) + 14
        bx = min(max(cx - bw / 2, 50), W - 50 - bw)
        by = max(ty - (100 if won else 92) - bh, text_bottom + 8)
        d.rounded_rectangle([bx, by, bx + bw, by + bh], radius=12, fill=(255, 255, 255))
        draw_text(d, bx + bw / 2, by + 6, s["won"] if won else s["here"], lang, True, sz, (16, 34, 24), bw - 20, 2, gap=1.2)

    # results
    y = 1062
    y = draw_text(d, W / 2 - 120, y, s["pts"].format(p=f"{points:,}"), lang, True, 54, (255, 255, 255), 640, 1, shadow=True)
    y = draw_text(d, W / 2 - 120, y, s["step"].format(s=step), lang, True, 32, GOLD_HI, 640, 1)
    y = draw_text(d, W / 2 - 120, y + 6, f"{date_text}  ·  {s['no']}: {cert_no}", lang, False, 22, SOFT, 640, 2)
    draw_text(d, W / 2 - 120, H - 92, s["note"], lang, False, 20, SOFT, 640, 2)
    # QR to play
    q = _qr(play_url, 150)
    qx, qy = W - 80 - 150, 1056
    d.rounded_rectangle([qx - 10, qy - 10, qx + 160, qy + 160], radius=12, fill=(255, 255, 255))
    im.paste(q, (qx, qy))
    yy = draw_text(d, qx + 75, qy + 162, s["play"], lang, True, 19, INK, 210, 2, gap=1.15)
    draw_text(d, qx + 75, yy, s["scan"], lang, False, 17, GOLD_HI, 210, 2)

    out = io.BytesIO()
    im.convert("RGB").save(out, "PNG", optimize=True)
    return out.getvalue()

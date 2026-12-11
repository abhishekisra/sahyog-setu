"""2026-12-09 (Google + WhatsApp visibility): a 1200x630 share picture for every quiz, and a quiz sitemap.

The quizzes' own og:image was a 1x1 transparent 'blank.png', so a shared quiz link showed no picture.
This draws one from the quiz title and its programme colour (cached for a day). Used by the landing
page's og:image when the quiz has no real picture of its own.
"""
import io
import os

from django.conf import settings
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import cache_page
from PIL import Image, ImageDraw, ImageFont

from .models import Quizzes

BASE = "https://sahyogsetu.in"
FONTS = os.path.join(settings.BASE_DIR, "quizzes/fonts")
LOGO = "/var/www/html/assets/img/logo.png"


def has_real_image(quiz):
    """True when the quiz has its own picture (not the 1x1 placeholder)."""
    if not quiz.image:
        return False
    try:
        with Image.open(quiz.image.path) as im:
            return im.size[0] >= 200 and im.size[1] >= 120
    except Exception:
        return False


def _font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def _wrap(draw, text, font, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= width:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def render(quiz):
    W, H = 1200, 630
    prog = quiz.programme_info or {}
    accent = prog.get("color", "#c9a227")
    im = Image.new("RGB", (W, H), "#13261b")
    d = ImageDraw.Draw(im)
    for y in range(H):   # soft vertical shade
        k = y / H
        d.line([(0, y), (W, y)], fill=(int(19 + 14 * k), int(38 + 20 * k), int(27 + 12 * k)))
    d.rectangle([0, 0, W, 14], fill=accent)
    d.rounded_rectangle([40, 50, W - 40, H - 40], radius=34, outline="#c9a227", width=4)
    try:
        logo = Image.open(LOGO).convert("RGBA")
        logo.thumbnail((110, 110))
        im.paste(logo, (80, 85), logo)
    except Exception:
        pass
    d.text((210, 100), "SAHYOG SETU", font=_font("Cinzel-Bold.ttf", 46), fill="#f2c94c")
    d.text((212, 160), "Uplift Live Foundation", font=_font("NotoSansDevanagari-Regular.ttf", 28), fill="#cfe3d4")
    title_font = _font("NotoSansDevanagari-Bold.ttf", 66)
    lines = _wrap(d, quiz.title, title_font, W - 200)[:3]
    if len(lines) == 3:
        title_font = _font("NotoSansDevanagari-Bold.ttf", 54)
        lines = _wrap(d, quiz.title, title_font, W - 200)[:3]
    y = 250 if len(lines) == 1 else 225
    for ln in lines:
        d.text((90, y), ln, font=title_font, fill="#ffffff")
        y += int(title_font.size * 1.25)
    n = quiz.questions_per_attempt or quiz.questions.count()
    from .views import available_languages_for
    langs = len(available_languages_for(quiz)[0])
    sub = f"Free quiz · {n} questions · certificate" + (f" · {langs} languages" if langs > 1 else "")
    d.text((92, H - 150), sub, font=_font("NotoSansDevanagari-Regular.ttf", 32), fill="#f6d77a")
    if prog.get("name") or quiz.programme:
        name = dict(Quizzes.PROGRAMME_CHOICES).get(quiz.programme, "")
        if name:
            f = _font("NotoSansDevanagari-Bold.ttf", 26)
            tw = d.textlength(name, font=f)
            d.rounded_rectangle([90, H - 100, 90 + tw + 40, H - 58], radius=21, fill=accent)
            d.text((110, H - 97), name, font=f, fill="#13261b")
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


@cache_page(24 * 3600)
def quiz_share_image(request, slug):
    quiz = get_object_or_404(Quizzes, slug=slug)
    if not quiz.status:
        raise Http404
    return HttpResponse(render(quiz), content_type="image/png")


@cache_page(6 * 3600)
def sitemap_quizzes(request):
    """2026-12-11 SEO: every language version of /quizzes/ and of each quiz is listed, each with its
    hreflang alternates (Google: "Tell Google about localized versions" -- sitemap method)."""
    from django.urls import reverse
    from .seo import alternates
    from .views import QUIZ_LANGS, available_languages_for

    def block(path, codes, prio):
        alts = alternates(path, codes)
        links = "".join(f'<xhtml:link rel="alternate" hreflang="{h}" href="{u}"/>' for h, u in alts)
        return [f"  <url><loc>{u}</loc>{links}<priority>{prio}</priority></url>" for h, u in alts if h != "x-default"]

    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    out += block(reverse("quiz_list"), [c for c, _ in QUIZ_LANGS], "0.8")
    for q in Quizzes.objects.filter(status=True).order_by("id"):
        if not getattr(q, "is_live", True):
            continue
        out += block(reverse("quiz_landing", args=[q.slug]), available_languages_for(q)[1], "0.7")
    out.append("</urlset>")
    return HttpResponse("\n".join(out) + "\n", content_type="application/xml; charset=utf-8")

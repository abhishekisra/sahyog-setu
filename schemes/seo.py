"""2026-12-11 (user: "sahyog setu portal ka seo karo").

A shared scheme link (/scheme-viewer/?scheme=<id>) used to send Google the same page body for all 4,650
schemes: only <title>/description changed, and the scheme's own text arrived later by JavaScript. This
module builds that same text on the server, so the scheme detail panel is already filled (and open) in the
HTML, with the scheme name as the page's <h1>, plus BreadcrumbList + FAQPage structured data.

Nothing here counts an "open" (popularity): the page's own JS fetch of /api/scheme/<id> still does that.
"""
import json
import re
from html import escape
from html.parser import HTMLParser

from .faq import build_scheme_faq

BASE = "https://sahyogsetu.in"
SEO_LANGS = ("en", "hi")          # scheme text exists in English + Hindi; other languages are not scheme-wide yet


class _Blocks(HTMLParser):
    """Rich-text field -> list of ("li"|"p", text). Same idea as the page's renderRichText (JS):
    list items become bullets, other text becomes paragraphs; <style>/<script> are dropped."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.buf, self.skip, self.in_li = [], [], 0, 0

    def _flush(self, kind):
        t = re.sub(r"\s+", " ", "".join(self.buf)).strip()
        self.buf = []
        if t:
            self.out.append((kind, t))

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            self.skip += 1
        elif tag == "li":
            self._flush("p")
            self.in_li += 1
        elif tag in ("p", "div", "br", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "tr"):
            self._flush("li" if self.in_li else "p")

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self.skip = max(0, self.skip - 1)
        elif tag == "li":
            self._flush("li")
            self.in_li = max(0, self.in_li - 1)
        elif tag in ("p", "div", "h1", "h2", "h3", "h4", "h5", "h6"):
            self._flush("li" if self.in_li else "p")

    def handle_data(self, data):
        if not self.skip:
            self.buf.append(data)


def blocks(html_text):
    p = _Blocks()
    p.feed(html_text or "")
    p.close()
    p._flush("p")
    if not p.out and html_text and "<" not in html_text:          # plain text with line breaks
        p.out = [("p", line.strip()) for line in html_text.splitlines() if line.strip()]
    return p.out


def rich_html(html_text, fallback):
    """Safe HTML (everything escaped) in the page's own classes: <p> paragraphs and <ul class=yk-block-list>."""
    out, pending = [], []
    for kind, t in blocks(html_text):
        if kind == "li":
            pending.append(t)
            continue
        if pending:
            out.append('<ul class="yk-block-list">' + "".join(f"<li>{escape(x)}</li>" for x in pending) + "</ul>")
            pending = []
        out.append(f"<p>{escape(t)}</p>")
    if pending:
        out.append('<ul class="yk-block-list">' + "".join(f"<li>{escape(x)}</li>" for x in pending) + "</ul>")
    return "".join(out) or f"<p>{escape(fallback)}</p>"


def plain(html_text, limit=None):
    t = " ".join(x for _, x in blocks(html_text))
    return t if not limit or len(t) <= limit else t[:limit - 1].rsplit(" ", 1)[0] + "…"


def first_href(web_links):
    """First <a href> in the links field -- same rule as the page's extractFirstHref (JS)."""
    m = re.search(r'<a\b[^>]*\bhref=["\']([^"\']+)', web_links or "", re.I)
    url = m.group(1).strip() if m else ""
    return url if url.startswith(("http://", "https://")) else ""


def scheme_url(sid, lang="en"):
    return f"{BASE}/scheme-viewer/?scheme={sid}" + (f"&lang={lang}" if lang != "en" else "")


def scheme_context(scheme, lang):
    """Everything the template needs to pre-render one scheme. lang is the page language (already cleaned)."""
    from .serializers import SchemeSerializer          # same data the page's /api/scheme/<id> sends
    data = dict(SchemeSerializer(scheme, many=False).data)
    if lang != "en":
        for f in ("title", "description", "eligibility", "required_documents", "mode_of_application",
                  "occupations", "scheme_for", "marital_status", "benificiaries", "religions", "castes"):
            data[f] = scheme.field_for(f, lang)
    try:
        faq = build_scheme_faq(data, lang)
    except Exception:            # the FAQ is a bonus; never let it break the page
        faq = []
    state = data.get("state") if isinstance(data.get("state"), str) else ""
    url = scheme_url(scheme.id, lang)
    crumbs = {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Sahyog Setu", "item": BASE + "/"},
        {"@type": "ListItem", "position": 2, "name": "Schemes" if lang == "en" else "योजनाएँ", "item": BASE + "/scheme-viewer/"},
        {"@type": "ListItem", "position": 3, "name": data["title"], "item": url}]}
    graph = [crumbs]
    if faq:
        graph.append({"@type": "FAQPage", "inLanguage": lang, "mainEntity": [
            {"@type": "Question", "name": plain(f["q"]), "acceptedAnswer": {"@type": "Answer", "text": plain(f["a"], 900)}}
            for f in faq if f.get("q") and f.get("a")]})
    ld = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("</", "<\\/")
    return {
        "id": scheme.id,
        "title": data["title"],
        "tag": state or ("केंद्र सरकार की योजना" if lang == "hi" else "Central Scheme"),
        "overview": rich_html(data["description"], "No overview available yet."),
        "eligibility": rich_html(data["eligibility"], "Refer to the official scheme page for eligibility details."),
        "documents": rich_html(data["required_documents"], "Refer to the official scheme page for the documents list."),
        "faq": [{"q": f["q"], "a": rich_html(f["a"], "")} for f in faq if f.get("q") and f.get("a")],
        "apply": first_href(scheme.web_links),
        "jsonld": ld,
    }


def hreflang_links(scheme, langs_with_text):
    """[(code, url)] for the languages this scheme really has text in (plus x-default = English)."""
    out = [("en", scheme_url(scheme.id)), ("x-default", scheme_url(scheme.id))]
    for code in SEO_LANGS[1:]:
        if code in langs_with_text:
            out.append((code, scheme_url(scheme.id, code)))
    return out

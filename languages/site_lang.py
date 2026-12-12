"""2026-12-12 (CEO: "language entrepreneurship select karte hi hat jata hai").

1. RememberLanguageMiddleware: the language chosen in the header (ss_lang cookie) stays on every content
   page, even when the link that was clicked has no ?lang=.
2. header_languages: every content page shows the same language box in the header, also pages whose own
   records are not translated yet. A page that passes its own `languages` list still wins.
Quiz pages are left out: they keep their own 8-language choice (sq_lang), see quizzes.views.
"""
import re

from .utils import clean_language

CONTENT = re.compile(r"-viewer/|^/(entrepreneurship|my-schemes)/|^/accounts/login/")
HEADER_LANGS = [{"code": "en", "name": "English", "native_name": "English"},
                {"code": "hi", "name": "Hindi", "native_name": "हिन्दी"}]


class RememberLanguageMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == "GET" and "lang" not in request.GET and CONTENT.search(request.path):
            raw = request.COOKIES.get("ss_lang", "")
            if re.fullmatch(r"[a-z]{2,3}", raw) and clean_language(raw) != "en":
                q = request.GET.copy()
                q["lang"] = raw
                q._mutable = False
                request.GET = q
        return self.get_response(request)


def header_languages(request):
    if not CONTENT.search(request.path):
        return {}
    return {"ssh_languages": HEADER_LANGS, "ssh_lang": clean_language(request.GET.get("lang", "en"))}

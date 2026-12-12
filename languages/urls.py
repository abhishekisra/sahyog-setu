from django.urls import path

from . import views_i18n as v
from quizzes import voice as voice_v
from . import posters

urlpatterns = [
    # 2026-12-12 social media posters (under /quiz/ because nginx sends only known prefixes to Django): /quiz/poster/<kind>/<key>/post.png | story.png | post.pdf | story.pdf  (?lang=hi, ?download=1)
    path("quiz/poster/<str:kind>/<str:key>/<str:fmt>", posters.poster, name="poster"),
    path("api/site-languages", v.site_languages),
    path("i18n-job/<str:token>/notebook.ipynb", v.notebook),
    # 2026-12-09 Jaagruk Champion voice (AI4Bharat IndicF5 on Colab) -- quizzes/voice.py
    path("i18n-job/<str:token>/voice.ipynb", voice_v.notebook_view),
    path("i18n-job/<str:token>/voice/items.json", voice_v.items_view),
    path("i18n-job/<str:token>/voice/ref.wav", voice_v.ref_view),
    path("i18n-job/<str:token>/voice/upload", voice_v.upload_view),
    path("i18n-job/<str:token>/<str:job>/manifest.json", v.manifest),
    path("i18n-job/<str:token>/<str:job>/done.json", v.done),
    path("i18n-job/<str:token>/<str:job>/chunk/<int:n>.json", v.chunk),
    path("i18n-job/<str:token>/<str:job>/result/<str:lang>/<int:n>", v.result),
]

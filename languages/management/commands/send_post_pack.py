"""2026-12-12 (CEO: "social media post ke liye koi poster na bana pade"): every morning the CEO gets 3 ready posters
(a scheme, a quiz, a helpline) with captions in English and Hindi, plus the day's LinkedIn poster. Attachments are
the PNG posts; each comes with a clickable PDF link. Nothing is posted anywhere automatically.

    sahyog-manage send_post_pack [--dry-run]
"""
import datetime as dt
import random

from django.core.mail import EmailMultiAlternatives
from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils.html import escape

CEO = "aabhishek218@gmail.com"
B = "https://sahyogsetu.in"


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument("--dry-run", action="store_true")

    def handle(self, *a, dry_run=False, **k):
        from helplines.models import Helplines
        from quizzes.models import Quizzes
        from schemes.models import SchemeTranslation, Schemes
        from languages.posters import content, render
        day = dt.date.today()
        rnd = random.Random(day.toordinal())
        hi_ids = list(SchemeTranslation.objects.filter(language__code="hi").exclude(eligibility="").values_list("scheme_id", flat=True))
        live = set(Schemes.objects.filter(status=1, pk__in=hi_ids).values_list("pk", flat=True))
        pool = sorted(live) or list(Schemes.objects.filter(status=1).order_by("-id").values_list("pk", flat=True)[:300])
        picks = [("scheme", rnd.choice(pool)), ("quiz", rnd.choice(list(Quizzes.objects.filter(status=True).values_list("slug", flat=True)))),
                 ("helpline", rnd.choice(list(Helplines.objects.filter(status=1).values_list("pk", flat=True))))]
        li = ["impact", "partner", "ngo", "founders"][day.toordinal() % 4] + ("-photo" if day.toordinal() % 2 else "")
        rows, files = [], []
        for kind, key in picks:
            c_en, c_hi = content(kind, key, "en"), content(kind, key, "hi")
            cap_en = f"{c_en['title']}\n" + "\n".join("✔ " + p for p in c_en["points"]) + f"\n\nFull details: {c_en['url']}\nFree on Sahyog Setu, an initiative of Uplift Live Foundation.\n#SahyogSetu #UpliftLiveFoundation"
            cap_hi = f"{c_hi['title']}\n" + "\n".join("✔ " + p for p in c_hi["points"]) + f"\n\nपूरी जानकारी: {c_hi['url']}\nसहयोग सेतु पर मुफ़्त, उपलिफ्ट लाइव फ़ाउंडेशन की पहल।\n#SahyogSetu #UpliftLiveFoundation"
            base = f"{B}/quiz/poster/{kind}/{key}/"
            files.append((f"{kind}-{key}-post.png", render(kind, key, "post", "en")))
            rows.append(f'''<tr><td style="padding:14px 0;border-bottom:1px solid #e3e8e5"><b style="font-size:16px">{escape(c_en["title"])}</b><br>
<span style="color:#4B5A51">Download: <a href="{base}post.png?download=1">Post</a> · <a href="{base}story.png?download=1">Story</a> · <a href="{base}post.pdf?download=1">PDF (clickable)</a>
 · Hindi: <a href="{base}post.png?download=1&lang=hi">Post</a> · <a href="{base}story.png?download=1&lang=hi">Story</a></span>
<pre style="white-space:pre-wrap;background:#F4F7F4;padding:10px;border-radius:8px;font-family:Arial,sans-serif;font-size:13px">{escape(cap_en)}</pre>
<pre style="white-space:pre-wrap;background:#FDF0DD;padding:10px;border-radius:8px;font-family:Arial,sans-serif;font-size:13px">{escape(cap_hi)}</pre></td></tr>''')
        html = (f'<div style="font-family:Arial,sans-serif;max-width:680px;color:#14301F"><h2 style="margin:0 0 6px">Today\'s posts for social media</h2>'
                f'<p style="color:#4B5A51;margin:0 0 10px">{day:%d %b %Y}. Three posters are attached (Post size). Copy a caption, attach the poster and post. Nothing is posted automatically.</p>'
                f'<table width="100%">{"".join(rows)}</table>'
                f'<p style="margin:16px 0 4px"><b>LinkedIn poster of the day</b> (donors, CSR, NGOs, founders): '
                f'<a href="{B}/public/static/share/linkedin-{li}.png">Image</a> · <a href="{B}/public/static/share/linkedin-{li}.pdf">PDF (clickable)</a></p>'
                f'<p style="color:#777;font-size:12px">Every Sahyog Setu page also has its own "Poster for social media" box.</p></div>')
        if dry_run:
            open("/tmp/post_pack_preview.html", "w").write(html)
            self.stdout.write("dry run: /tmp/post_pack_preview.html, %d attachments" % len(files))
            return
        msg = EmailMultiAlternatives(f"Sahyog Setu posts for {day:%d %b}", "See the HTML version.", settings.DEFAULT_FROM_EMAIL or settings.EMAIL_HOST_USER, [CEO])
        msg.attach_alternative(html, "text/html")
        for name, data in files:
            msg.attach(name, data, "image/png")
        msg.send()
        self.stdout.write("sent to CEO")

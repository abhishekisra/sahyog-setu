"""2026-12-12 (CEO: LinkedIn posters for donors, CSR, founders and NGO partners, "top level" like Figma/Canva).
Drawn from poster_assets/linkedin.html with a headless browser (real fonts, icons, photo), with today's impact
numbers. Saved to public/static/share/linkedin-<key>.png; refreshed every morning by
`manage.py make_linkedin_posters` (cron), served by posters.poster (kind "linkedin")."""
import html
import os

from .poster_pdf import ULF_SITE, to_pdf

from django.conf import settings

HERE = os.path.dirname(__file__)
OUT = os.path.join(settings.BASE_DIR, "public/static/share")
PHOTOS = os.path.join(HERE, "poster_photos")

I = {  # small line icons (24px grid)
    "users": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8"/>',
    "map": '<path d="M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/>',
    "award": '<circle cx="12" cy="8" r="6"/><path d="M8.2 13.4 7 22l5-3 5 3-1.2-8.6"/>',
    "chart": '<path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 5-6"/>',
    "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/>',
    "hand": '<path d="M11 17l2 2a1 1 0 1 0 3-3"/><path d="m14 14 2.5 2.5a1 1 0 1 0 3-3l-3.9-3.9a3 3 0 0 0-4.2 0l-.9.9a1 1 0 1 1-3-3l2.8-2.8a5 5 0 0 1 5.6-1l.9.4L22 7M2 13l6.5 6.5a1 1 0 1 0 3-3"/><path d="M2 7l3.5-3.5"/>',
    "book": '<path d="M2 4h7a3 3 0 0 1 3 3v14a2 2 0 0 0-2-2H2z"/><path d="M22 4h-7a3 3 0 0 0-3 3v14a2 2 0 0 1 2-2h8z"/>',
    "file": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h6"/>',
    "bank": '<path d="M3 21h18M5 21V10M19 21V10M9 21V10M15 21V10M2 10l10-7 10 7z"/>',
    "rocket": '<path d="M4.5 16.5c-1.5 1.3-2 5-2 5s3.7-.5 5-2c.7-.8.7-2.1-.1-2.9a2.2 2.2 0 0 0-2.9-.1z"/><path d="m12 15-3-3a22 22 0 0 1 2-4A13 13 0 0 1 22 2c0 2.7-.8 7.5-6 11a22 22 0 0 1-4 2z"/>',
    "group": '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
}
PAGE = {"impact": "/", "partner": "/scheme-viewer/", "ngo": "/quizzes/", "founders": "/entrepreneurship-viewer/start/"}
CARDS = {
    "impact": ("camp-2", "Impact so far", "Sahyog Setu: schemes and skills, reaching the last mile",
               "A free digital bridge between citizens and government schemes, with training on the ground by Uplift Live Foundation.",
               [("users", "Citizens on the ground", "SHG women, youth, workers and farmers in training camps"), ("map", "Field camps", "Scheme registration camps with our trained team"),
                ("award", "Certificates", "Practical quizzes; a certificate for every pass"), ("chart", "Measured reach", "District-wise numbers, privacy-safe")],
               "Help us reach more districts", "CSR, foundations and donors are welcome"),
    "partner": ("camp-3", "For CSR, foundations and donors", "One platform to take schemes and skills to your people",
                "Partner with Uplift Live Foundation and use Sahyog Setu for your community programme.",
                [("group", "Ready platform", "4,600+ schemes, eligibility checks, quizzes, certificates"), ("users", "Training on the ground", "SHGs, youth, workers and farmers"),
                 ("chart", "Clear reports", "District-wise reach and learning results, privacy-safe"), ("award", "Your programme name", "On quizzes, certificates and camp material")],
                "Let's build this together", "Write to us for a short call"),
    "ngo": ("camp-1", "For NGOs and community groups", "Use Sahyog Setu free in every training you run",
            "Schemes, eligibility checks, quizzes with certificates and group quiz shows for your sessions.",
            [("shield", "Free, no login", "Participants join from their own phone or as a group"), ("group", "Group quiz show", "One laptop or projector for the whole room"),
             ("award", "Certificates", "In the participant's or the group's own name"), ("book", "Next-session sheet", "Topic-wise results show what to teach again")],
            "Collaborate with Uplift Live Foundation", "Bring Sahyog Setu to your communities"),
    "founders": ("camp-2", "For founders and incubators", "Grassroots entrepreneurs need a start. Udyam Yatra gives it",
                 "8 free steps from a business idea to project report, licences and loans, in English and Hindi.",
                 [("rocket", "30 business guides", "Cost, machines, raw material and where to sell"), ("file", "Project report", "Fillable bank-format report with break-even"),
                  ("shield", "Licences made simple", "Udyam, FSSAI, GST, trademark, shop licence"), ("bank", "Loan finder", "Mudra, PMEGP, Stand-Up India and state schemes")],
                 "Mentor, incubate or co-create", "Work with us for rural and SHG enterprises"),
}


def stats():
    from quizzes.models import QuizAttempt
    from schemes.models import Schemes
    qa = QuizAttempt.objects.filter(completed_at__isnull=False)
    places = {p.strip() for p in qa.exclude(place="").values_list("place", flat=True)}
    states = {p.split(",")[-1].strip() for p in places}
    return [(f"{Schemes.objects.filter(status=1).count():,}", "schemes listed"), (f"{qa.count():,}", "quizzes completed"),
            (f"{qa.filter(passed=True).count():,}", "certificates earned"), (f"{len(places)}", f"districts in {len(states)} states")]


def make(keys=None):
    from playwright.sync_api import sync_playwright
    os.makedirs(OUT, exist_ok=True)
    tpls = {"": open(os.path.join(HERE, "poster_assets", "linkedin.html"), encoding="utf-8").read(),
            "-photo": open(os.path.join(HERE, "poster_assets", "linkedin_photo.html"), encoding="utf-8").read()}
    st = "".join(f"<div><b>{html.escape(n)}</b><span>{html.escape(l)}</span></div>" for n, l in stats())
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/opt/ms-playwright")
    done = []
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox", "--allow-file-access-from-files"])
        shots = {}
        for path in set(PAGE.values()):   # today's real site, laptop and phone
            for kind, vp in (("desk", {"width": 1366, "height": 854}), ("mob", {"width": 390, "height": 844})):
                g = b.new_page(viewport=vp, device_scale_factor=2 if kind == "mob" else 1)
                g.goto("https://sahyogsetu.in" + path, wait_until="load", timeout=60000)
                g.wait_for_timeout(2500)
                g.add_style_tag(content="#ssq-chat-fab,.ssq-chat-fab,[class*=chat-fab],[id*=chatbot]{display:none!important}")
                f = os.path.join(OUT, "_shot-%s-%s.png" % (kind, path.strip("/").replace("/", "_") or "home"))
                g.screenshot(path=f)
                shots[(path, kind)] = f
                g.close()
        for key, (photo, tag, title, lead, items, cta, cta2) in CARDS.items():
            if keys and key not in keys:
                continue
            it = "".join(f'<div class="it"><i><svg viewBox="0 0 24 24">{I[ic]}</svg></i><div><b>{html.escape(t)}</b><span>{html.escape(s)}</span></div></div>'
                         for ic, t, s in items)
            ph = os.path.join(OUT, f"_photo-{photo}.jpg")
            if not os.path.exists(ph):
                from PIL import Image
                Image.open(os.path.join(PHOTOS, photo + ".webp")).convert("RGB").save(ph, quality=90)
            for suffix, tpl in tpls.items():   # two looks: laptop + phone view of the site, and a real camp photo
                page = (tpl.replace("__PHOTO__", "file://" + ph).replace("__DESK__", "file://" + shots[(PAGE[key], "desk")])
                        .replace("__MOB__", "file://" + shots[(PAGE[key], "mob")]).replace("__TAG__", html.escape(tag))
                        .replace("__TITLE__", html.escape(title)).replace("__LEAD__", html.escape(lead)).replace("__STATS__", st)
                        .replace("__ITEMS__", it).replace("__CTA__", html.escape(cta)).replace("__CTA2__", html.escape(cta2)))
                f = os.path.join(OUT, f"_li-{key}{suffix}.html")
                open(f, "w", encoding="utf-8").write(page)
                g = b.new_page(viewport={"width": 1080, "height": 1350})
                g.goto("file://" + f)
                g.wait_for_timeout(500)
                png = g.screenshot(path=os.path.join(OUT, f"linkedin-{key}{suffix}.png"))
                box = lambda sel: g.evaluate("s=>{const e=document.querySelector(s);if(!e)return null;const r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height]}", sel)
                lk = []
                for sel, url in ((".cta em", "mailto:connect@upliftlivefoundation.org"), (".dev", "https://sahyogsetu.in" + PAGE[key]),
                                 (".hero", "https://sahyogsetu.in" + PAGE[key]), (".ss", "https://sahyogsetu.in/"), (".ulf", ULF_SITE),
                                 (".st", "https://sahyogsetu.in/"), (".bd", "https://sahyogsetu.in" + PAGE[key])):
                    r = box(sel)
                    if r:
                        lk.append((*r, url))
                open(os.path.join(OUT, f"linkedin-{key}{suffix}.pdf"), "wb").write(to_pdf(png, lk))
                g.close()
                os.remove(f)
            done.append(key)
    return done

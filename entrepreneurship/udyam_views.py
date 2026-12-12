"""2026-12-11 Entrepreneurship A to Z (user: "livelihood and entrepreneurship ka complete A to Z solution").

Pages under /entrepreneurship-viewer/ (nginx already sends that prefix to Django):
  start/                         the A to Z path (hub)
  business-guides/               30 business guides
  business-guides/<slug>/        one guide
  project-report/ , <slug>/      fillable bank-style project report (runs in the browser, nothing is sent or stored on the server)
  check-eligibility/             which loans and schemes fit (answers in the URL only; nothing stored)
  shg-legal-guide/               SHG legal compliance guide
English + Hindi (?lang=hi)."""
import json

from django.apps import apps
from django.http import Http404
from django.shortcuts import render

from languages.utils import clean_language

from .udyam_data import BUSINESSES, BY_SLUG, CATEGORIES
from .udyam_guides import SHG_SECTIONS, SELL_SECTIONS, match_schemes, needed_registrations, LEGAL_URL, SCHEME_URL

BASE = "https://sahyogsetu.in"
ROOT = "/entrepreneurship-viewer/"


def _lang(request):
    return "hi" if clean_language(request.GET.get("lang", "en")) == "hi" else "en"


def _q(lang):
    return "?lang=hi" if lang == "hi" else ""


def _m(name):
    return next(m for m in apps.get_models() if m.__name__ == name)


def _t(obj, field, lang):
    v = obj.field_for(field, lang) if lang != "en" and hasattr(obj, "field_for") else None
    return (v or getattr(obj, field, "") or "").strip()


def _schemes(ids, lang):
    from schemes.models import Schemes
    rows = {s.id: s for s in Schemes.objects.filter(status=1, id__in=ids)}
    return {i: _t(rows[i], "title", lang) for i in ids if i in rows}


def _regs(ids, lang):
    rows = {r.id: r for r in _m("Legal_Registrations").objects.filter(status=1, id__in=ids)}
    return [{"title": _t(rows[i], "title", lang), "url": LEGAL_URL.format(i)} for i in ids if i in rows]


def _quizzes(slugs, lang):
    from quizzes.models import Quizzes
    rows = {q.slug: q for q in Quizzes.objects.filter(status=True, slug__in=slugs)}
    return [{"title": rows[s].title_for(lang), "url": f"/quiz/{s}/" + _q(lang)} for s in slugs if s in rows]


L = {
    "en": {"home": "Home", "ent": "Entrepreneurship", "lang": "हिन्दी में पढ़ें", "start": "Udyam Yatra",
           "guides": "Business Guides", "report": "Project Report", "elig": "Check Eligibility", "shg": "SHG Legal Guide", "sellg": "Selling Guide",
           "skills": "Skills you need", "raw": "Raw material", "machines": "Machines and equipment", "sell": "Where to sell",
           "tips": "Good to know", "regs": "Registrations", "schemes": "Loans and schemes that may help",
           "quizzes": "Learn with free quizzes", "make_plan": "Make your project report", "pdf": "Sample report (PDF)",
           "cost": "Example project cost", "lakh": "lakh", "open": "Open", "all_guides": "All business guides",
           "disclaimer": "Figures are examples from Sahyog Setu's sample report. Prices and costs differ by place; use your own numbers."},
    "hi": {"home": "होम", "ent": "उद्यमिता", "lang": "Read in English", "start": "उद्यम यात्रा",
           "guides": "व्यवसाय गाइड", "report": "प्रोजेक्ट रिपोर्ट", "elig": "पात्रता जाँचें", "shg": "SHG क़ानूनी गाइड", "sellg": "बिक्री गाइड",
           "skills": "ज़रूरी कौशल", "raw": "कच्चा माल", "machines": "मशीनें और उपकरण", "sell": "कहाँ बेचें",
           "tips": "ध्यान रखें", "regs": "पंजीकरण", "schemes": "मदद कर सकने वाले ऋण और योजनाएँ",
           "quizzes": "मुफ़्त क्विज़ से सीखें", "make_plan": "अपनी प्रोजेक्ट रिपोर्ट बनाएँ", "pdf": "नमूना रिपोर्ट (PDF)",
           "cost": "उदाहरण प्रोजेक्ट लागत", "lakh": "लाख", "open": "खोलें", "all_guides": "सभी व्यवसाय गाइड",
           "disclaimer": "आँकड़े सहयोग सेतु की नमूना रिपोर्ट के उदाहरण हैं। दाम और लागत जगह के हिसाब से बदलते हैं; अपने आँकड़े डालें।"},
}


def _ctx(request, lang, path, title, desc, crumbs, extra_ld=None):
    url = BASE + path + _q(lang)
    items = [{"@type": "ListItem", "position": 1, "name": "Sahyog Setu", "item": BASE + "/"},
             {"@type": "ListItem", "position": 2, "name": L[lang]["ent"], "item": BASE + ROOT}]
    for i, (name, href) in enumerate(crumbs, start=3):
        items.append({"@type": "ListItem", "position": i, "name": name, "item": BASE + href + _q(lang)})
    graph = [{"@type": "BreadcrumbList", "itemListElement": items}] + (extra_ld or [])
    return {"lang": lang, "L": L[lang], "title": title, "desc": desc, "canonical": url,
            "alt_en": BASE + path, "alt_hi": BASE + path + "?lang=hi",
            "other_lang_url": path + ("" if lang == "hi" else "?lang=hi"), "q": _q(lang),
            "crumbs": [{"name": n, "url": h + _q(lang)} for n, h in crumbs],
            "jsonld": json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("</", "<\\/")}


# ------------------------------------------------------------------ hub
STEPS = [  # 2026-12-11 user order: business plan -> entity registration -> legal compliance -> branding/packaging/bookkeeping -> marketing
    ("idea", "business-guides/", ("Choose a business", "व्यवसाय चुनें"),
     ("30 small business ideas with skills, machines, raw material and where to sell.",
      "कौशल, मशीन, कच्चा माल और बिक्री की जगह के साथ 30 छोटे व्यवसाय।")),
    ("plan", "business-plan/", ("Make a business plan", "व्यवसाय योजना बनाएँ"),
     ("Read the guide, fill your own plan (English, Hindi or Marathi), then the bank-format project report if you need a loan.",
      "गाइड पढ़ें, अपनी योजना भरें (हिंदी, अंग्रेज़ी या मराठी), फिर ऋण चाहिए तो बैंक प्रारूप की प्रोजेक्ट रिपोर्ट।")),
    ("entity", "entity-registration/", ("Register your entity", "संस्था पंजीकरण"),
     ("Choose the right legal form: proprietorship, partnership, LLP, company, cooperative or FPO, and register it. An SHG is never registered.",
      "सही क़ानूनी रूप चुनें: एकल स्वामित्व, साझेदारी, LLP, कंपनी, सहकारी या FPO, और पंजीकरण करें। SHG का पंजीकरण नहीं होता।")),
    ("legal", "legal-compliance/", ("Legal compliance", "क़ानूनी अनुपालन"),
     ("Udyam, FSSAI, GST, shop licence, labels, tax returns and workers' rules, plus the SHG legal guide.",
      "उद्यम, FSSAI, GST, दुकान लाइसेंस, लेबल, टैक्स रिटर्न और कर्मचारियों के नियम, साथ में SHG क़ानूनी गाइड।")),
    ("brand", "branding-packaging-bookkeeping/", ("Branding, packaging, bookkeeping", "ब्रांडिंग, पैकेजिंग, हिसाब-किताब"),
     ("Build a trusted name, pack well and keep simple books; pass the quizzes for the Udyami Ready certificate.",
      "भरोसेमंद नाम, अच्छी पैकिंग और आसान हिसाब; क्विज़ पास करके उद्यमी रेडी प्रमाण पत्र पाएँ।")),
    ("sell", "selling-guide/", ("Marketing and selling", "मार्केटिंग और बिक्री"),
     ("Melas, GeM for government buyers, ONDC, online marketplaces and WhatsApp.",
      "मेले, सरकारी ख़रीदारों के लिए GeM, ONDC, ऑनलाइन मार्केटप्लेस और WhatsApp।")),
    ("money", "check-eligibility/", ("Find money", "पैसे का इंतज़ाम"),
     ("Answer a few questions to see which government loans and schemes may fit you.",
      "कुछ सवालों के जवाब देकर देखें कि कौन से सरकारी ऋण और योजनाएँ आपके लिए हो सकती हैं।")),
    ("grow", "calculators/", ("Run and grow", "चलाएँ और बढ़ाएँ"),
     ("Price, break-even, loan EMI and monthly profit calculators, AI tools and business schemes.",
      "दाम, ब्रेक-ईवन, ऋण EMI और मासिक मुनाफ़ा कैलकुलेटर, AI टूल और व्यवसाय योजनाएँ।")),
]


def _stepbar(lang, cur):
    """Numbered step list + previous / next for the page whose step key is `cur` (2026-12-11 user: 'sequence step by step')."""
    hi = lang == "hi"
    items = []
    for i, (key, href, title, _text) in enumerate(STEPS, start=1):
        url = (href if href.startswith("/") else ROOT + href) + _q(lang)
        items.append({"n": i, "key": key, "title": title[hi], "url": url, "cur": key == cur})
    idx = next((i for i, x in enumerate(items) if x["cur"]), None)
    pos = ((f"{len(items)} में से चरण {idx + 1}" if hi else f"Step {idx + 1} of {len(items)}") if idx is not None else "")
    return {"pos": pos, "items": items, "cur": idx is not None, "n": (idx + 1) if idx is not None else 0, "total": len(items),
            "prev": items[idx - 1] if idx else None, "next": items[idx + 1] if idx is not None and idx + 1 < len(items) else None,
            "label": ("चरण" if hi else "Step"), "of": ("में से" if hi else "of"), "prev_l": ("पिछला" if hi else "Previous"),
            "next_l": ("अगला" if hi else "Next"), "step_l": ("चरण" if hi else "Step"), "all": ("उद्यम यात्रा" if hi else "Udyam Yatra"), "all_url": ROOT + "start/" + _q(lang)}


def hub(request):
    lang = _lang(request)
    hi = lang == "hi"
    steps = []
    for i, (key, href, title, text) in enumerate(STEPS, start=1):
        url = (href if href.startswith("/") else ROOT + href)
        steps.append({"n": i, "key": key, "title": title[hi], "text": text[hi], "url": url + _q(lang), "icon": STEP_ICON.get(key, "check")})
    title = ("उद्यम यात्रा: अपने व्यवसाय के 8 कदम" if hi else "Udyam Yatra: 8 Steps to Your Own Business")
    desc = ("व्यवसाय चुनने से लेकर प्रोजेक्ट रिपोर्ट, ऋण, पंजीकरण, बिक्री और बढ़ने तक, छोटे उद्यमियों और SHG के लिए पूरा मुफ़्त रास्ता।" if hi else
            "A free, complete path for small entrepreneurs and SHGs: choose a business, make a project report, find loans, register, sell and grow.")
    ctx = _ctx(request, lang, ROOT + "start/", title, desc, [(L[lang]["start"], ROOT + "start/")],
               [{"@type": "HowTo", "name": title, "description": desc,
                 "step": [{"@type": "HowToStep", "position": s["n"], "name": s["title"], "text": s["text"], "url": BASE + s["url"]} for s in steps]}])
    ctx.update({"steps": steps, "featured": _featured(lang)})
    return render(request, "custom_admin/entrepreneurship/udyam/hub.html", ctx)


def _featured(lang):
    pics = _pics()
    return [{"name": b[lang]["name"], "url": f"{ROOT}business-guides/{b['slug']}/" + _q(lang), "pic": pics.get(b.get("pdf_id")),
             "icon": b.get("icon") or CAT_ICON.get(b["cat"], "briefcase"), "cost": f"{_cost(b):.1f}"} for b in BUSINESSES]


# ------------------------------------------------------------------ guides
def _cost(b):
    p = b["plan"]
    return (p["pm"] + p["furn"] + p["wc"]) / 100000


def guides(request):
    lang = _lang(request)
    hi = lang == "hi"
    cats = []
    pics = _pics()
    for key, names in CATEGORIES.items():
        items = [{"name": b[lang]["name"], "summary": b[lang]["summary"], "cost": f"{_cost(b):.1f}", "pic": pics.get(b.get("pdf_id")),
                  "icon": b.get("icon") or CAT_ICON.get(b["cat"], "briefcase"), "url": f"{ROOT}business-guides/{b['slug']}/" + _q(lang)} for b in BUSINESSES if b["cat"] == key]
        if items:
            cats.append({"name": names[hi], "items": items, "icon": CAT_ICON.get(key, "briefcase"), "key": key})
    title = "छोटे व्यवसाय गाइड: 30 व्यवसाय, लागत, मशीन और प्रोजेक्ट रिपोर्ट" if hi else "Small Business Guides: 30 Ideas with Cost, Machines and Project Report"
    desc = ("पापड़, अचार, मसाले, टिफ़िन, बकरी पालन, मोमबत्ती, सेनेटरी नैपकिन और अन्य छोटे व्यवसायों की पूरी गाइड और भरने योग्य प्रोजेक्ट रिपोर्ट।" if hi else
            "Complete guides for papad, pickle, spices, tiffin, goat farming, candles, sanitary napkins and more small businesses, each with a fillable project report.")
    ctx = _ctx(request, lang, ROOT + "business-guides/", title, desc, [(L[lang]["guides"], ROOT + "business-guides/")],
               [{"@type": "ItemList", "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": b[lang]["name"],
                 "url": f"{BASE}{ROOT}business-guides/{b['slug']}/" + _q(lang)} for i, b in enumerate(BUSINESSES)]}])
    ctx["cats"] = cats
    ctx["sb"] = _stepbar(lang, "idea")
    return render(request, "custom_admin/entrepreneurship/udyam/guides.html", ctx)


def guide(request, slug):
    b = BY_SLUG.get(slug)
    if not b:
        raise Http404
    lang = _lang(request)
    t = b[lang]
    names = _schemes(b["schemes"], lang)
    schemes = [{"title": names[i], "url": SCHEME_URL.format(i)} for i in b["schemes"] if i in names]
    pdf = ""
    try:
        row = _m("Business_Plans").objects.filter(status=1, id=b["pdf_id"]).first() if b.get("pdf_id") else None
        pdf = row.pdf.url if row and row.pdf else ""
    except Exception:
        pass
    p = b["plan"]
    path = f"{ROOT}business-guides/{slug}/"
    title = (f"{t['name']} कैसे शुरू करें: लागत, मशीन, पंजीकरण और प्रोजेक्ट रिपोर्ट" if lang == "hi" else
             f"How to Start a {t['name']}: Cost, Machines, Registrations and Project Report")
    ctx = _ctx(request, lang, path, title, t["summary"], [(L[lang]["guides"], ROOT + "business-guides/"), (t["name"], path)],
               [{"@type": "HowTo", "name": title, "description": t["summary"],
                 "supply": [{"@type": "HowToSupply", "name": x} for x in t["raw"]],
                 "tool": [{"@type": "HowToTool", "name": x} for x in t["machines"]],
                 "step": [{"@type": "HowToStep", "name": s} for s in (L[lang]["skills"], L[lang]["regs"], L[lang]["make_plan"], L[lang]["sell"])]}])
    ctx.update({"b": b, "t": t, "schemes": schemes, "regs": _regs(b["regs"], lang), "quizzes": _quizzes(b["quizzes"], lang),
                "pic": _pics().get(b.get("pdf_id")), "cat_icon": b.get("icon") or CAT_ICON.get(b["cat"], "briefcase"),
                "pdf": pdf, "cost": {"pm": f"{p['pm']/100000:.2f}", "furn": f"{p['furn']/100000:.2f}", "wc": f"{p['wc']/100000:.2f}",
                                      "total": f"{_cost(b):.2f}"},
                "plan_url": f"{ROOT}project-report/{slug}/" + _q(lang),
                "bp_url": f"{ROOT}business-plan/{slug}/" + _q(lang),
                "elig_url": f"{ROOT}check-eligibility/" + _q(lang),
                "others": [x for x in _featured(lang) if not x["url"].startswith(path)][:6], "sb": _stepbar(lang, "idea")})
    ctx["poster_slug"] = slug   # 2026-12-12 poster download box
    return render(request, "custom_admin/entrepreneurship/udyam/guide.html", ctx)


# ------------------------------------------------------------------ project report
PROD_HI = {"Papad packet (20 pcs)": ("पापड़ पैकेट (20 पीस)", "पैकेट"), "Pickle": ("अचार", "किलो"), "Spice powder": ("मसाला पाउडर", "किलो"),
           "Peanut butter": ("पीनट बटर", "किलो"), "Green chilli sauce": ("हरी मिर्च सॉस", "किलो"), "Meal (tiffin)": ("खाना (टिफ़िन)", "थाली"),
           "Serving (plate)": ("प्लेट", "प्लेट"), "Serving (meal)": ("खाना (थाली)", "थाली"), "Plate served": ("परोसी गई प्लेट", "प्लेट"),
           "Young goat sold (11 months)": ("बेचा गया बकरी का बच्चा (11 महीने)", "बकरी"), "Poultry feed": ("मुर्गी दाना", "किलो"),
           "Fish feed": ("मछली दाना", "किलो"), "Compost (packed)": ("कम्पोस्ट (पैक)", "किलो"), "Vermicompost (packed)": ("वर्मीकम्पोस्ट (पैक)", "किलो"),
           "Candles": ("मोमबत्तियाँ", "किलो"), "Jewellery piece": ("आभूषण", "पीस"), "Napkin packet (10 pads)": ("नैपकिन पैकेट (10 पैड)", "पैकेट"),
           "Garment stitched": ("सिला गया कपड़ा", "कपड़ा")}
from .udyam_data_more import PROD_HI_MORE  # noqa: E402
PROD_HI.update(PROD_HI_MORE)

BLANK = {"pm": 0, "furn": 0, "wc": 0, "products": [["", "", 0, 0, 5]], "util": [50, 55, 60, 65, 70],
         "cons": 45, "power": 8, "other": 5, "sal": 0, "sa": 5, "emp": 1}


def report(request, slug=None):
    lang = _lang(request)
    b = BY_SLUG.get(slug) if slug else None
    if slug and not b:
        raise Http404
    preset = dict(BLANK, **(b["plan"] if b else {}))
    preset.setdefault("own", 10)
    preset.setdefault("rate", 11)
    preset["pm_name"] = ", ".join(b[lang]["machines"]) if b else ""
    if lang == "hi":
        preset["products"] = [[PROD_HI.get(r[0], (r[0], r[1]))[0], PROD_HI.get(r[0], (r[0], r[1]))[1]] + list(r[2:]) for r in preset["products"]]
    name = b[lang]["name"] if b else ""
    path = f"{ROOT}project-report/" + (f"{slug}/" if slug else "")
    if lang == "hi":
        title = f"{name} प्रोजेक्ट रिपोर्ट प्रारूप (बैंक ऋण के लिए) – भरें और प्रिंट करें" if b else "प्रोजेक्ट रिपोर्ट प्रारूप (बैंक ऋण के लिए) – भरें और प्रिंट करें"
        desc = "मुफ़्त भरने योग्य प्रोजेक्ट रिपोर्ट: लागत, ऋण, 5 साल का मुनाफ़ा, मूल्यह्रास, ऋण वापसी, ब्रेक-ईवन और DSCR अपने आप निकलते हैं। PDF में सेव करें।"
    else:
        title = (f"{name} Project Report Format for Bank Loan: Fill and Print" if b else "Project Report Format for Bank Loan: Fill and Print")
        desc = "Free fillable project report: cost of project, means of finance, 5-year profit, depreciation, loan repayment, break-even and DSCR worked out for you. Save as PDF."
    crumbs = [(L[lang]["guides"], ROOT + "business-guides/")] + ([(name, f"{ROOT}business-guides/{slug}/")] if b else []) + [(L[lang]["report"], path)]
    ctx = _ctx(request, lang, path, title, desc, crumbs,
               [{"@type": "WebApplication", "name": title, "applicationCategory": "BusinessApplication",
                 "operatingSystem": "Any", "offers": {"@type": "Offer", "price": "0", "priceCurrency": "INR"}}])
    ctx.update({"b": b, "bname": name, "slug": slug or "", "preset": json.dumps(preset),
                "businesses": [{"slug": x["slug"], "name": x[lang]["name"]} for x in BUSINESSES], "sb": _stepbar(lang, "plan")})
    return render(request, "custom_admin/entrepreneurship/udyam/report.html", ctx)


# ------------------------------------------------------------------ eligibility
AMOUNTS = [(50000, "Up to ₹50,000", "₹50,000 तक"), (500000, "₹50,000 to ₹5 lakh", "₹50,000 से ₹5 लाख"),
           (1000000, "₹5 lakh to ₹10 lakh", "₹5 लाख से ₹10 लाख"), (2000000, "₹10 lakh to ₹20 lakh", "₹10 लाख से ₹20 लाख"),
           (10000000, "₹20 lakh to ₹1 crore", "₹20 लाख से ₹1 करोड़"), (99999999, "More than ₹1 crore", "₹1 करोड़ से ज़्यादा")]
QUESTIONS = [
    ("who", ("Who is applying?", "आवेदन कौन कर रहा है?"),
     [("individual", "One person", "एक व्यक्ति"), ("shg", "Self Help Group (SHG)", "स्वयं सहायता समूह (SHG)"),
      ("group", "FPO, cooperative or group", "FPO, सहकारी समिति या समूह"), ("startup", "Registered startup or company", "पंजीकृत स्टार्टअप या कंपनी")]),
    ("sex", ("Applicant (or SHG members) are", "आवेदक (या SHG सदस्य)"),
     [("f", "Woman / women", "महिला"), ("m", "Man / mixed", "पुरुष / मिश्रित")]),
    ("cat", ("Social category", "सामाजिक वर्ग"),
     [("scst", "SC or ST", "SC या ST"), ("other", "Other (General, OBC, minority)", "अन्य (सामान्य, OBC, अल्पसंख्यक)")]),
    ("stage", ("Is the business new or already running?", "व्यवसाय नया है या पहले से चल रहा है?"),
     [("new", "New, not started yet", "नया, अभी शुरू नहीं हुआ"), ("running", "Already running", "पहले से चल रहा है")]),
    ("work", ("What kind of work?", "किस तरह का काम?"),
     [("manufacturing", "Making products (manufacturing)", "उत्पाद बनाना (निर्माण)"), ("food", "Food processing", "खाद्य प्रसंस्करण"),
      ("service", "Service (tailoring, repair, beauty, tiffin)", "सेवा (सिलाई, मरम्मत, ब्यूटी, टिफ़िन)"), ("trading", "Shop or trading", "दुकान या व्यापार"),
      ("farmallied", "Dairy, goat, poultry, fishery", "डेयरी, बकरी, मुर्गी, मछली"), ("artisan", "Traditional artisan or craft", "पारंपरिक कारीगर या शिल्प"),
      ("weaver", "Handloom weaving", "हथकरघा बुनाई"), ("vendor", "Street vending", "रेहड़ी-पटरी"), ("coir", "Coir products", "कॉयर (नारियल रेशा) उत्पाद")]),
    ("amount", ("How much money do you need?", "कितने पैसे चाहिए?"), [(str(a), en, hi) for a, en, hi in AMOUNTS]),
    ("edu8", ("Passed Class 8?", "8वीं पास हैं?"), [("yes", "Yes", "हाँ"), ("no", "No", "नहीं")]),
    ("prior", ("Taken a government business loan or subsidy in the last 5 years?", "पिछले 5 साल में व्यवसाय के लिए सरकारी ऋण या सब्सिडी ली है?"),
     [("no", "No", "नहीं"), ("yes", "Yes", "हाँ")]),
    ("online", ("Will you sell online or to other states?", "क्या ऑनलाइन या दूसरे राज्य में बेचेंगे?"), [("no", "No", "नहीं"), ("yes", "Yes", "हाँ")]),
]


def eligibility(request):
    lang = _lang(request)
    hi = lang == "hi"
    g = request.GET
    ans = {k: g.get(k, "") for k, _, _ in QUESTIONS}
    try:
        age = int(g.get("age", "") or 0)
    except ValueError:
        age = 0
    states = list(_m("States").objects.order_by("state").values_list("id", "state")) if _has("States") else []
    try:
        state = int(g.get("state", "") or 0)
    except ValueError:
        state = 0
    asked = all(ans[k] for k in ("who", "work", "amount", "stage")) and age > 0
    results, regs, state_schemes = [], [], []
    if asked:
        a = dict(ans, age=age, amount=int(ans["amount"]))
        found = match_schemes(a)
        names = _schemes([r[0] for r in found], lang)
        results = [{"title": names[i], "url": SCHEME_URL.format(i) + ("&lang=hi" if hi else ""), "good": lvl == "good",
                    "why": hi_ if hi else en} for i, lvl, en, hi_ in found if i in names]
        rows = {r.id: r for r in _m("Legal_Registrations").objects.filter(status=1)}
        regs = [{"title": _t(rows[i], "title", lang), "url": LEGAL_URL.format(i), "why": rh if hi else re_}
                for i, re_, rh in needed_registrations(dict(a, food="yes" if ans["work"] == "food" else "no")) if i in rows]
        if state:
            from schemes.models import Schemes
            from schemes.popularity import popular_order
            qs = popular_order(Schemes.objects.filter(status=1, state_id=state, category_id=1))[:10]
            state_schemes = [{"title": _t(s, "title", lang), "url": SCHEME_URL.format(s.id)} for s in qs]
    title = "व्यवसाय ऋण और योजना पात्रता जाँच (मुद्रा, PMEGP, स्टैंड-अप इंडिया और अन्य)" if hi else \
        "Business Loan and Scheme Eligibility Check (Mudra, PMEGP, Stand-Up India and more)"
    desc = ("कुछ सवालों के जवाब दें और देखें कि मुद्रा, PMEGP, स्टैंड-अप इंडिया, PM विश्वकर्मा, PM स्वनिधि, PMFME और राज्य की कौन सी योजनाएँ आपके व्यवसाय के लिए हो सकती हैं। मुफ़्त, बिना लॉगिन।" if hi else
            "Answer a few questions to see which of Mudra, PMEGP, Stand-Up India, PM Vishwakarma, PM SVANidhi, PMFME and state schemes may fit your business. Free, no login.")
    ctx = _ctx(request, lang, ROOT + "check-eligibility/", title, desc, [(L[lang]["elig"], ROOT + "check-eligibility/")])
    qs = [{"name": k, "label": lab[hi], "opts": [{"v": v, "t": (h if hi else e), "on": ans[k] == v} for v, e, h in opts]}
          for k, lab, opts in QUESTIONS]
    ctx.update({"qs": qs, "age": age or "", "states": states, "state": state, "asked": asked, "results": results,
                "regs": regs, "state_schemes": state_schemes, "report_url": ROOT + "project-report/" + _q(lang), "sb": _stepbar(lang, "money")})
    if asked:
        ctx["canonical"] = BASE + ROOT + "check-eligibility/" + _q(lang)
    return render(request, "custom_admin/entrepreneurship/udyam/eligibility.html", ctx)


def _has(name):
    return any(m.__name__ == name for m in apps.get_models())


# ------------------------------------------------------------------ SHG guide
# 2026-12-11 look pass: one icon per section id (all section pages) and per step / category
SEC_ICON = {"what": "users", "rules": "file", "panchasutra": "check", "bank": "bank", "books": "book", "credit": "rupee", "business": "store",
            "money": "rupee", "workers": "users", "grow": "trend", "insurance": "umbrella", "yearly": "calendar", "local": "store", "melas": "users",
            "gem": "building", "ondc": "globe", "online": "package", "social": "chat", "pack": "package", "export": "truck",
            "choose": "alert", "sole": "user", "shg": "users", "partner": "users", "llp": "building", "coop": "leaf", "npo": "heart",
            "basic": "file", "product": "shield", "tax": "receipt", "labels": "scale", "brand": "tag", "cert": "award"}
STEP_ICON = {"idea": "briefcase", "plan": "clipboard", "entity": "building", "legal": "shield", "brand": "tag", "sell": "megaphone",
             "money": "rupee", "grow": "trend"}
CAT_ICON = {"food": "factory", "foodservice": "food", "farm": "leaf", "craft": "scissors", "service": "tool"}


def _pics():
    """pdf_id -> picture URL of the matching Sahyog Setu business plan (the portal's own artwork)."""
    try:
        return {r.id: r.image.url for r in _m("Business_Plans").objects.filter(status=1) if r.image}
    except Exception:
        return {}


def _secs(sections, lang):
    hi = lang == "hi"
    out = []
    for sid, d, links in sections:
        ls = []
        for e, h, u in links:
            if hi and u.startswith(("/quiz", "/entrepreneurship-viewer", "/pages-viewer")):
                u += ("&" if "?" in u else "?") + "lang=hi"
            ls.append({"title": h if hi else e, "url": u, "ext": u.startswith("http")})
        out.append({"id": sid, "title": d[lang][0], "points": d[lang][1], "links": ls, "icon": SEC_ICON.get(sid, "check")})
    return out


def shg(request):
    lang = _lang(request)
    hi = lang == "hi"
    secs = _secs(SHG_SECTIONS, lang)
    title = "SHG क़ानूनी अनुपालन गाइड: नियम, बैंक खाता, किताबें, FSSAI, GST और बीमा" if hi else \
        "SHG Legal Compliance Guide: Rules, Bank Account, Books, FSSAI, GST and Insurance"
    desc = ("स्वयं सहायता समूह के लिए पूरी गाइड: SHG कोड, उपनियम, पंचसूत्र, बैंक KYC, रजिस्टर, ऋण, व्यवसाय के पंजीकरण, टैक्स, कर्मचारी और बीमा।" if hi else
            "A complete guide for Self Help Groups: SHG code, bylaws, Panchasutra, bank KYC, registers, loans, business registrations, tax, workers and insurance.")
    faq = {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": s["title"],
                                                "acceptedAnswer": {"@type": "Answer", "text": " ".join(s["points"])}} for s in secs[:6]]}
    ctx = _ctx(request, lang, ROOT + "shg-legal-guide/", title, desc, [(L[lang]["shg"], ROOT + "shg-legal-guide/")], [faq])
    ctx.update({"sb": _stepbar(lang, "legal"), "secs": secs, "elig_url": ROOT + "check-eligibility/" + _q(lang), "eyebrow": L[lang]["shg"], "cta": L[lang]["elig"],
                "note": ("यह सामान्य जानकारी है। राज्य और बैंक के नियम अलग हो सकते हैं; अपने ब्लॉक मिशन कार्यालय या बैंक शाखा से पुष्टि करें।" if hi else
                         "This is general information. State and bank rules can differ; confirm with your block mission office or bank branch.")})
    return render(request, "custom_admin/entrepreneurship/udyam/shg.html", ctx)


def selling(request):
    lang = _lang(request)
    hi = lang == "hi"
    secs = _secs(SELL_SECTIONS, lang)
    title = "छोटे व्यवसाय और SHG के लिए बिक्री गाइड: मेले, GeM, ONDC, ऑनलाइन और WhatsApp" if hi else \
        "Selling Guide for Small Businesses and SHGs: Melas, GeM, ONDC, Online and WhatsApp"
    desc = ("अपना उत्पाद कहाँ और कैसे बेचें: स्थानीय बाज़ार, सरस मेले, GeM पर सरकारी ख़रीदार, ONDC, ऑनलाइन मार्केटप्लेस, WhatsApp, पैकेजिंग नियम और निर्यात।" if hi else
            "Where and how to sell your product: local markets, SARAS melas, government buyers on GeM, ONDC, online marketplaces, WhatsApp, packaging rules and export.")
    faq = {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": s["title"],
                                                "acceptedAnswer": {"@type": "Answer", "text": " ".join(s["points"])}} for s in secs[:6]]}
    ctx = _ctx(request, lang, ROOT + "selling-guide/", title, desc, [(L[lang]["sellg"], ROOT + "selling-guide/")], [faq])
    ctx.update({"sb": _stepbar(lang, "sell"), "secs": secs, "elig_url": ROOT + "business-guides/" + _q(lang), "eyebrow": L[lang]["sellg"], "cta": L[lang]["all_guides"],
                "note": ("प्लेटफ़ॉर्म और योजनाओं के नियम बदलते रहते हैं; शुरू करने से पहले उनकी आधिकारिक साइट पर मौजूदा नियम देखें।" if hi else
                         "Platform and scheme rules change from time to time; check the current rules on their official site before you start.")})
    return render(request, "custom_admin/entrepreneurship/udyam/shg.html", ctx)


def calculators(request):
    lang = _lang(request)
    hi = lang == "hi"
    title = "छोटे व्यवसाय कैलकुलेटर: दाम, ब्रेक-ईवन, ऋण EMI और मासिक मुनाफ़ा" if hi else \
        "Small Business Calculators: Selling Price, Break-even, Loan EMI and Monthly Profit"
    desc = ("मुफ़्त और आसान कैलकुलेटर: उत्पाद का सही दाम, कितना बेचने पर ख़र्च निकलेगा, ऋण की मासिक किस्त और हर महीने का मुनाफ़ा।" if hi else
            "Free, simple calculators: the right selling price, how much you must sell to cover costs, the monthly loan instalment and your monthly profit.")
    ctx = _ctx(request, lang, ROOT + "calculators/", title, desc, [(("कैलकुलेटर" if hi else "Calculators"), ROOT + "calculators/")],
               [{"@type": "WebApplication", "name": title, "applicationCategory": "BusinessApplication", "operatingSystem": "Any",
                 "offers": {"@type": "Offer", "price": "0", "priceCurrency": "INR"}}])
    ctx["sb"] = _stepbar(lang, "grow")
    return render(request, "custom_admin/entrepreneurship/udyam/calculators.html", ctx)


def udyami_ready(request):
    from . import udyami
    lang = _lang(request)
    hi = lang == "hi"
    user = request.user if request.user.is_authenticated else None
    rows, done = udyami.progress(user.id if user else None, lang)
    title = "उद्यमी रेडी प्रमाण पत्र: चार व्यवसाय क्विज़ पास करें" if hi else "Udyami Ready Certificate: Pass Four Business Quizzes"
    desc = ("व्यवसाय योजना, मूल्य निर्धारण, ब्रांडिंग और मार्केटिंग, और हिसाब-किताब की चारों मुफ़्त क्विज़ पास करें और एक संयुक्त उद्यमी रेडी प्रमाण पत्र पाएँ।" if hi else
            "Pass the four free quizzes on business planning, pricing, branding and marketing, and bookkeeping, and get one combined Udyami Ready certificate.")
    ctx = _ctx(request, lang, ROOT + "udyami-ready/", title, desc, [(("उद्यमी रेडी" if hi else "Udyami Ready"), ROOT + "udyami-ready/")])
    here = ROOT + "udyami-ready/" + _q(lang)
    ctx.update({"rows": rows, "done": done, "user_in": bool(user), "n_done": sum(1 for r in rows if r["pct"] is not None),
                "login_url": "/accounts/login/?next=" + here.replace("?", "%3F").replace("=", "%3D"),
                "cert_id": udyami.cert_id_for(user.id) if user and done else "", "sb": _stepbar(lang, "brand")})
    return render(request, "custom_admin/entrepreneurship/udyam/udyami_ready.html", ctx)


def udyami_ready_file(request, fmt):
    from django.http import Http404, HttpResponse
    from . import udyami
    if fmt not in ("jpg", "pdf") or not request.user.is_authenticated:
        raise Http404
    rows, done = udyami.progress(request.user.id)
    if not done:
        raise Http404
    if fmt == "pdf":
        data, ctype = udyami.render_pdf(request.user, rows), "application/pdf"
    else:
        data, ctype = udyami.render_jpeg(request.user, rows), "image/jpeg"
    resp = HttpResponse(data, content_type=ctype)
    resp["Content-Disposition"] = f'attachment; filename="Udyami-Ready-{udyami.cert_id_for(request.user.id)}.{fmt}"'
    resp["Cache-Control"] = "private, no-store"
    return resp


def step_page(request, key):
    """Entity registration / legal compliance / branding-packaging-bookkeeping (entrepreneurship/step_pages.py)."""
    from .step_pages import PAGES
    pg = PAGES[key]
    lang = _lang(request)
    hi = lang == "hi"
    secs = _secs(pg["sections"], lang)
    path = ROOT + pg["path"]
    faq = {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": x["title"],
                                                "acceptedAnswer": {"@type": "Answer", "text": " ".join(x["points"])}} for x in secs[:6]]}
    ctx = _ctx(request, lang, path, pg["title"][hi], pg["desc"][hi], [(pg["eyebrow"][hi], path)], [faq])
    sb = _stepbar(lang, key)
    ctx.update({"sb": sb, "secs": secs, "eyebrow": pg["eyebrow"][hi], "note": pg["note"][hi],
                "elig_url": sb["next"]["url"] if sb["next"] else ROOT + "start/" + _q(lang),
                "cta": (("अगला: " if hi else "Next: ") + sb["next"]["title"]) if sb["next"] else L[lang]["start"]})
    return render(request, "custom_admin/entrepreneurship/udyam/shg.html", ctx)


def sitemap_urls():
    paths = ["start/", "business-guides/", "check-eligibility/", "shg-legal-guide/", "selling-guide/", "calculators/", "udyami-ready/", "business-plan/", "business-plan-guide/", "entity-registration/", "legal-compliance/", "branding-packaging-bookkeeping/", "project-report/"]
    paths += [f"business-guides/{b['slug']}/" for b in BUSINESSES] + [f"project-report/{b['slug']}/" for b in BUSINESSES]
    return [BASE + ROOT + p for p in paths]

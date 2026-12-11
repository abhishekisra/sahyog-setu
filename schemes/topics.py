"""2026-12-11 (user: "sahyog setu har jagah dikhe jaha livelihood, entrepreneurship, cyber security, digital literacy ...";
chose "4 pages"): topic pages /pages-viewer/<slug>/ in English + Hindi (?lang=hi).

Each page = a short explanation written for the topic + links to what Sahyog Setu already has on it: quizzes,
helplines, portals, documents and schemes (only active rows, most-opened first). Linked from the footer and the
sitemap, not the top menu. Text is plain facts; nothing here promises money or eligibility."""
import json
import re

from django.apps import apps
from django.http import Http404
from django.shortcuts import render
from django.urls import reverse

from languages.utils import clean_language

BASE = "https://sahyogsetu.in"

TOPICS = {
    "cyber-security": {
        "en": {
            "title": "Cyber Security Awareness: Stay Safe from Online Fraud",
            "short": "Cyber Security",
            "desc": "Protect your money, phone and personal details from online fraud. Free cyber safety quizzes, "
                    "the 1930 helpline and official portals to report fraud, in English and Hindi.",
            "lead": "Simple, practical ways to protect your money, phone and personal details from online fraud, "
                    "and what to do if it happens. Learn with free quizzes, report fraud on 1930 and use the "
                    "official government portals below.",
            "points": [
                "Never share your OTP, UPI PIN, card PIN or passwords with anyone, even a caller who says they are "
                "from a bank, a company or the police.",
                "A UPI PIN is needed only to send money, never to receive it.",
                "Do not install screen-sharing apps such as AnyDesk when a stranger asks you to.",
                "\"Digital arrest\" does not exist in Indian law. Real police do not arrest anyone or ask for money "
                "on a video call.",
                "If you lose money to a fraud, call 1930 or report it on cybercrime.gov.in as fast as you can. "
                "Quick reporting gives the best chance of stopping the money.",
                "Check which mobile numbers are registered in your name, and block a lost or stolen phone, through "
                "the official portals below.",
            ],
        },
        "hi": {
            "title": "साइबर सुरक्षा जागरूकता: ऑनलाइन धोखाधड़ी से सुरक्षित रहें",
            "short": "साइबर सुरक्षा",
            "desc": "अपने पैसे, फ़ोन और निजी जानकारी को ऑनलाइन धोखाधड़ी से बचाएँ। मुफ़्त साइबर सुरक्षा क्विज़, 1930 हेल्पलाइन "
                    "और धोखाधड़ी की शिकायत के लिए सरकारी पोर्टल।",
            "lead": "अपने पैसे, फ़ोन और निजी जानकारी को ऑनलाइन धोखाधड़ी से बचाने के आसान तरीके, और धोखा हो जाए तो क्या करें। "
                    "मुफ़्त क्विज़ से सीखें, 1930 पर शिकायत करें और नीचे दिए सरकारी पोर्टल इस्तेमाल करें।",
            "points": [
                "अपना OTP, UPI PIN, कार्ड PIN या पासवर्ड किसी को न बताएँ, चाहे फ़ोन करने वाला खुद को बैंक, कंपनी या पुलिस से बताए।",
                "UPI PIN सिर्फ़ पैसे भेजने के लिए लगता है, पैसे पाने के लिए कभी नहीं।",
                "किसी अनजान के कहने पर AnyDesk जैसे स्क्रीन-शेयरिंग ऐप इंस्टॉल न करें।",
                "भारतीय कानून में \"डिजिटल अरेस्ट\" जैसा कुछ नहीं है। असली पुलिस वीडियो कॉल पर न गिरफ़्तार करती है, न पैसे माँगती है।",
                "धोखे में पैसे गए हों तो जितनी जल्दी हो सके 1930 पर कॉल करें या cybercrime.gov.in पर शिकायत करें। "
                "जल्दी शिकायत से पैसा रुकने की संभावना सबसे ज़्यादा होती है।",
                "नीचे दिए सरकारी पोर्टल से देखें कि आपके नाम पर कौन-कौन से मोबाइल नंबर हैं, और खोया या चोरी हुआ फ़ोन ब्लॉक करें।",
            ],
        },
        "quizzes": ["cyber-security", "social-media-use"],
        "helplines": [6, 17, 1],
        "portals": [7, 19, 20, 1, 2],
        "documents": [],
        "schemes": None,
        "more": [("Helplines", "हेल्पलाइन", "/helplines-viewer/"), ("Important Portals", "महत्वपूर्ण पोर्टल", "/important-portals-viewer/")],
    },
    "digital-literacy": {
        "en": {
            "title": "Digital Literacy: Use Your Phone for Government Services, Learning and Work",
            "short": "Digital Literacy",
            "desc": "Learn to use DigiLocker, scholarship and skill portals, free online learning and social media "
                    "safely. Free digital literacy quizzes with a certificate, in English and Hindi.",
            "lead": "Digital literacy means using a phone or computer confidently and safely: keeping documents in "
                    "DigiLocker, applying for scholarships and schemes online, learning new skills for free and "
                    "using social media wisely.",
            "points": [
                "Keep important documents such as Aadhaar, PAN and certificates in DigiLocker; documents issued "
                "there are accepted as valid digital copies.",
                "Apply for scholarships, skill courses and schemes only on official portals. Government addresses "
                "usually end in .gov.in or .nic.in.",
                "Learn for free: Skill India Digital Hub, the National Digital Library of India and NCERT offer "
                "courses and books online.",
                "Use social media wisely: check before you forward, keep your account private and never share "
                "personal details with strangers.",
                "Practise with free quizzes and earn a certificate in your own language.",
            ],
        },
        "hi": {
            "title": "डिजिटल साक्षरता: सरकारी सेवाओं, पढ़ाई और काम के लिए फ़ोन का इस्तेमाल",
            "short": "डिजिटल साक्षरता",
            "desc": "DigiLocker, छात्रवृत्ति और कौशल पोर्टल, मुफ़्त ऑनलाइन पढ़ाई और सोशल मीडिया का सुरक्षित इस्तेमाल सीखें। "
                    "प्रमाण पत्र के साथ मुफ़्त डिजिटल साक्षरता क्विज़।",
            "lead": "डिजिटल साक्षरता का मतलब है फ़ोन या कंप्यूटर को भरोसे और सुरक्षा के साथ इस्तेमाल करना: DigiLocker में दस्तावेज़ "
                    "रखना, छात्रवृत्ति और योजनाओं के लिए ऑनलाइन आवेदन करना, मुफ़्त में नए कौशल सीखना और सोशल मीडिया का समझदारी से इस्तेमाल।",
            "points": [
                "आधार, PAN और प्रमाण पत्र जैसे ज़रूरी दस्तावेज़ DigiLocker में रखें; वहाँ जारी दस्तावेज़ मान्य डिजिटल प्रति माने जाते हैं।",
                "छात्रवृत्ति, कौशल कोर्स और योजनाओं के लिए सिर्फ़ आधिकारिक पोर्टल पर आवेदन करें। सरकारी पते आमतौर पर .gov.in या .nic.in पर ख़त्म होते हैं।",
                "मुफ़्त में सीखें: स्किल इंडिया डिजिटल हब, नेशनल डिजिटल लाइब्रेरी ऑफ़ इंडिया और NCERT ऑनलाइन कोर्स और किताबें देते हैं।",
                "सोशल मीडिया समझदारी से इस्तेमाल करें: फ़ॉरवर्ड करने से पहले जाँचें, अकाउंट प्राइवेट रखें और अनजान लोगों को निजी जानकारी न दें।",
                "मुफ़्त क्विज़ से अभ्यास करें और अपनी भाषा में प्रमाण पत्र पाएँ।",
            ],
        },
        "quizzes": ["social-media-use", "cyber-security"],
        "helplines": [8],
        "portals": [3, 15, 5, 21, 11],
        "documents": [2, 1, 6],
        "schemes": {"category": 5},
        "more": [("AI tools", "AI टूल", "/entrepreneurship/artificial-intelligence-viewer/"), ("Important Documents", "महत्वपूर्ण दस्तावेज़", "/important-documents-viewer/")],
    },
    "livelihood": {
        "en": {
            "title": "Livelihood: Skills, Schemes and Ideas to Earn a Better Income",
            "short": "Livelihood",
            "desc": "Government livelihood and employment schemes, skill training portals and small business ideas "
                    "for women, self-help groups, farmers and youth. Free livelihood skills quizzes with a certificate.",
            "lead": "Government livelihood and employment schemes, skill training portals and practical business "
                    "ideas for women, self-help groups, farmers and youth, with free quizzes to learn pricing, "
                    "branding and bookkeeping.",
            "points": [
                "{n_live} central and state livelihood and employability schemes are listed on Sahyog Setu. Use "
                "Check Eligibility to see the ones that fit you.",
                "Self-help groups can save together, take bank loans and start small enterprises. Good records help "
                "a group get credit.",
                "Workers in the unorganised sector can register on e-Shram, and artisans can apply for an Artisan Card.",
                "Free skill courses and apprenticeships are offered on Skill India Digital Hub and the Apprenticeship "
                "India portal.",
                "Learn to price, brand and sell what you make: free quizzes on pricing, branding, bookkeeping and on "
                "products such as candles and bio-enzyme cleaners.",
            ],
        },
        "hi": {
            "title": "आजीविका: बेहतर कमाई के लिए कौशल, योजनाएँ और विचार",
            "short": "आजीविका",
            "desc": "महिलाओं, स्वयं सहायता समूहों, किसानों और युवाओं के लिए सरकारी आजीविका और रोज़गार योजनाएँ, कौशल प्रशिक्षण पोर्टल "
                    "और छोटे व्यवसाय के विचार। प्रमाण पत्र के साथ मुफ़्त आजीविका कौशल क्विज़।",
            "lead": "महिलाओं, स्वयं सहायता समूहों, किसानों और युवाओं के लिए सरकारी आजीविका और रोज़गार योजनाएँ, कौशल प्रशिक्षण पोर्टल "
                    "और व्यवसाय के व्यावहारिक विचार, साथ में मूल्य तय करना, ब्रांडिंग और हिसाब-किताब सीखने के मुफ़्त क्विज़।",
            "points": [
                "सहयोग सेतु पर {n_live} केंद्र और राज्य की आजीविका और रोज़गार योजनाएँ हैं। पात्रता जाँच से देखें कि कौन सी आपके लिए हैं।",
                "स्वयं सहायता समूह मिलकर बचत कर सकते हैं, बैंक से ऋण ले सकते हैं और छोटे उद्यम शुरू कर सकते हैं। अच्छे रिकॉर्ड से समूह को ऋण मिलने में मदद मिलती है।",
                "असंगठित क्षेत्र के श्रमिक ई-श्रम पर पंजीकरण करा सकते हैं, और कारीगर आर्टिज़न कार्ड के लिए आवेदन कर सकते हैं।",
                "स्किल इंडिया डिजिटल हब और अप्रेंटिसशिप इंडिया पोर्टल पर मुफ़्त कौशल कोर्स और अप्रेंटिसशिप मिलती हैं।",
                "जो बनाते हैं उसका दाम तय करना, ब्रांड बनाना और बेचना सीखें: मूल्य, ब्रांडिंग, हिसाब-किताब और मोमबत्ती, बायो-एंज़ाइम जैसे उत्पादों पर मुफ़्त क्विज़।",
            ],
        },
        "quizzes": ["bio-enzyme-training-quiz", "candle-making-training-quiz", "branding-and-marketing",
                    "pricing-strategies-and-standards", "shg-training-quiz", "bookkeeping"],
        "helplines": [],
        "portals": [15, 12, 9],
        "documents": [10, 8],
        "schemes": {"category": 1},
        "more": [("Business Guides", "व्यवसाय गाइड", "/entrepreneurship-viewer/business-guides/"), ("SHG Legal Guide", "SHG क़ानूनी गाइड", "/entrepreneurship-viewer/shg-legal-guide/"),
                 ("Check Loan Eligibility", "ऋण पात्रता जाँचें", "/entrepreneurship-viewer/check-eligibility/"), ("Check Eligibility", "पात्रता जाँचें", "/eligibility")],
    },
    "entrepreneurship": {
        "en": {
            "title": "Entrepreneurship: Start and Grow a Small Business",
            "short": "Entrepreneurship",
            "desc": "Business plan formats, Udyam, GST and FSSAI registration, government schemes for businesses, "
                    "marketing and AI tools. Free entrepreneurship quizzes with a certificate.",
            "lead": "What a first-time entrepreneur needs in one place: business plan formats, registrations such as "
                    "Udyam, GST and FSSAI, government schemes for businesses, marketing and AI tools, plus free "
                    "quizzes on business planning, bookkeeping and pricing.",
            "points": [
                "Start with a simple business plan: what you will sell, to whom, at what price and with how much "
                "money. Free plan formats are linked below.",
                "Udyam registration is free and gives micro, small and medium enterprises access to government support.",
                "Food businesses need FSSAI registration or a licence, and businesses above the GST turnover limit "
                "must register for GST.",
                "{n_biz} government schemes for entrepreneurs, with loans, subsidies and training, are listed on "
                "Sahyog Setu.",
                "Keep daily records of sales and costs, set prices that cover all costs, and use free online "
                "marketing to reach more customers.",
            ],
        },
        "hi": {
            "title": "उद्यमिता: छोटा व्यवसाय शुरू करें और बढ़ाएँ",
            "short": "उद्यमिता",
            "desc": "व्यवसाय योजना प्रारूप, उद्यम, GST और FSSAI पंजीकरण, व्यवसायों के लिए सरकारी योजनाएँ, मार्केटिंग और AI टूल। "
                    "प्रमाण पत्र के साथ मुफ़्त उद्यमिता क्विज़।",
            "lead": "नए उद्यमी के लिए ज़रूरी सब कुछ एक जगह: व्यवसाय योजना प्रारूप, उद्यम, GST और FSSAI जैसे पंजीकरण, व्यवसायों के लिए "
                    "सरकारी योजनाएँ, मार्केटिंग और AI टूल, साथ में व्यवसाय योजना, हिसाब-किताब और मूल्य तय करने पर मुफ़्त क्विज़।",
            "points": [
                "एक आसान व्यवसाय योजना से शुरू करें: क्या बेचेंगे, किसे, किस दाम पर और कितने पैसे से। मुफ़्त योजना प्रारूप नीचे दिए हैं।",
                "उद्यम पंजीकरण मुफ़्त है और सूक्ष्म, लघु और मध्यम उद्यमों को सरकारी सहायता तक पहुँच देता है।",
                "खाद्य व्यवसायों के लिए FSSAI पंजीकरण या लाइसेंस ज़रूरी है, और GST टर्नओवर सीमा से ऊपर के व्यवसायों को GST पंजीकरण कराना होता है।",
                "सहयोग सेतु पर उद्यमियों के लिए {n_biz} सरकारी योजनाएँ हैं, जिनमें ऋण, सब्सिडी और प्रशिक्षण शामिल हैं।",
                "बिक्री और खर्च का रोज़ हिसाब रखें, ऐसा दाम रखें जिससे सारे खर्च निकलें, और मुफ़्त ऑनलाइन मार्केटिंग से ज़्यादा ग्राहकों तक पहुँचें।",
            ],
        },
        "quizzes": ["business-plan", "bookkeeping", "pricing-strategies-and-standards", "branding-and-marketing"],
        "helplines": [14],
        "portals": [14, 16],
        "documents": [7, 11],
        "schemes": {"business_related": 1},
        "more": [("Udyam Yatra: 8 Steps", "उद्यम यात्रा: 8 कदम", "/entrepreneurship-viewer/start/"),
                 ("Business Guides", "व्यवसाय गाइड", "/entrepreneurship-viewer/business-guides/"),
                 ("Project Report", "प्रोजेक्ट रिपोर्ट", "/entrepreneurship-viewer/project-report/"),
                 ("Check Loan Eligibility", "ऋण पात्रता जाँचें", "/entrepreneurship-viewer/check-eligibility/"),
                 ("Selling Guide", "बिक्री गाइड", "/entrepreneurship-viewer/selling-guide/"),
                 ("Legal Registrations", "कानूनी पंजीकरण", "/entrepreneurship/legal-registrations-viewer/"),
                 ("Entity Registrations", "संस्था पंजीकरण", "/entrepreneurship/organization-registrations-viewer/"),
                 ("Business Plans", "व्यवसाय योजनाएँ", "/entrepreneurship/business-plans-viewer/"),
                 ("Marketing", "मार्केटिंग", "/entrepreneurship/marketing-viewer/"),
                 ("AI tools", "AI टूल", "/entrepreneurship/artificial-intelligence-viewer/")],
    },
}

ORDER = ["cyber-security", "digital-literacy", "livelihood", "entrepreneurship"]

LABELS = {
    "en": {"eyebrow": "Topic", "points": "What to know", "quizzes": "Free quizzes with a certificate",
           "helplines": "Helplines", "portals": "Official portals", "documents": "Documents",
           "schemes": "Government schemes", "all_schemes": "See all schemes", "more": "More on Sahyog Setu",
           "related": "Other topics", "play": "Play", "call": "Call", "open": "Open", "home": "Home",
           "topics": "Topics", "lang": "हिन्दी में पढ़ें"},
    "hi": {"eyebrow": "विषय", "points": "क्या जानना ज़रूरी है", "quizzes": "प्रमाण पत्र के साथ मुफ़्त क्विज़",
           "helplines": "हेल्पलाइन", "portals": "आधिकारिक पोर्टल", "documents": "दस्तावेज़",
           "schemes": "सरकारी योजनाएँ", "all_schemes": "सभी योजनाएँ देखें", "more": "सहयोग सेतु पर और",
           "related": "दूसरे विषय", "play": "खेलें", "call": "कॉल करें", "open": "खोलें", "home": "होम",
           "topics": "विषय", "lang": "Read in English"},
}


def _m(name):
    return next(m for m in apps.get_models() if m.__name__ == name)


def _pick(model, ids):
    rows = {o.id: o for o in _m(model).objects.filter(status=1, id__in=ids)}
    return [rows[i] for i in ids if i in rows]


def _t(obj, field, lang):
    v = obj.field_for(field, lang) if lang != "en" and hasattr(obj, "field_for") else getattr(obj, field, "")
    return (v or getattr(obj, field, "") or "").strip()


def topic_url(slug, lang="en"):
    return f"{BASE}/pages-viewer/{slug}/" + ("?lang=hi" if lang == "hi" else "")


def topic_page(request, slug):
    if slug not in TOPICS:
        raise Http404
    lang = "hi" if clean_language(request.GET.get("lang", "en")) == "hi" else "en"
    T, L = TOPICS[slug], LABELS[lang]
    text = T[lang]
    from quizzes.models import Quizzes
    from schemes.models import Schemes
    from schemes.popularity import popular_order

    counts = {"n_live": f"{Schemes.objects.filter(status=1, category_id=1).count():,}",
              "n_biz": f"{Schemes.objects.filter(status=1, business_related=1).count():,}"}
    points = [p.format(**counts) for p in text["points"]]

    qrows = {q.slug: q for q in Quizzes.objects.filter(status=True, slug__in=T["quizzes"])}
    quizzes = [{"title": qrows[s].title_for(lang), "url": reverse("quiz_landing", args=[s]) + ("?lang=hi" if lang == "hi" else "")}
               for s in T["quizzes"] if s in qrows]
    helplines = [{"title": _t(h, "title", lang), "number": h.number, "tel": re.match(r"\d+", h.number or "").group(0) if re.match(r"\d+", h.number or "") else ""} for h in _pick("Helplines", T["helplines"])]
    portals = [{"title": _t(p, "title", lang), "url": f"/important-portals-viewer/?portal={p.id}"} for p in _pick("Important_Portals", T["portals"])]
    documents = [{"title": _t(d, "title", lang), "url": f"/important-documents-viewer/?document={d.id}"} for d in _pick("Important_Documents", T["documents"])]
    schemes, all_schemes = [], ""
    if T["schemes"]:
        qs = popular_order(Schemes.objects.filter(status=1, **T["schemes"]))[:8]
        schemes = [{"title": _t(s, "title", lang), "url": f"/scheme-viewer/?scheme={s.id}"} for s in qs]
        all_schemes = ("/entrepreneurship/business-related-schemes-viewer/" if "business_related" in T["schemes"]
                       else f"/scheme-viewer/?category={T['schemes']['category']}")
    more = [{"title": hi if lang == "hi" else en, "url": u} for en, hi, u in T["more"]]
    related = [{"title": TOPICS[s][lang]["short"], "url": f"/pages-viewer/{s}/" + ("?lang=hi" if lang == "hi" else "")}
               for s in ORDER if s != slug]

    url = topic_url(slug, lang)
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "name": text["title"], "description": text["desc"], "url": url, "inLanguage": lang,
         "isPartOf": {"@type": "WebSite", "name": "Sahyog Setu", "url": BASE + "/"},
         "about": text["short"],
         "hasPart": [{"@type": "Quiz", "name": q["title"], "url": BASE + q["url"]} for q in quizzes]},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Sahyog Setu", "item": BASE + "/"},
            {"@type": "ListItem", "position": 2, "name": text["short"], "item": url}]}]}
    return render(request, "custom_admin/topics/topic.html", {
        "slug": slug, "lang": lang, "L": L, "text": text, "points": points, "quizzes": quizzes,
        "helplines": helplines, "portals": portals, "documents": documents, "schemes": schemes,
        "all_schemes": all_schemes, "more": more, "related": related,
        "canonical": url, "alt_en": topic_url(slug, "en"), "alt_hi": topic_url(slug, "hi"),
        "other_lang_url": f"/pages-viewer/{slug}/" + ("" if lang == "hi" else "?lang=hi"),
        "jsonld": json.dumps(ld, ensure_ascii=False).replace("</", "<\\/"),
    })


def topic_urls():
    """For the sitemap: [(en_url, hi_url)]"""
    return [(topic_url(s, "en"), topic_url(s, "hi")) for s in ORDER]

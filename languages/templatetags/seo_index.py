"""2026-12-11 (user: "sahyog setu har jagah dikhe jaha livelihood, entrepreneurship, cyber security, digital literacy,
important portal, govt scheme").

The list pages (portals, documents, registrations, business plans, AI tools, marketing, announcements) fill their
cards by JavaScript, 9 at a time, so a search engine saw ~150 words and only the first page. {% seo_index "<kind>" %}
adds a short, collapsed "All N ..." index under the cards: every active item's name, one line about it and its link,
written in the HTML by the server. Useful for people too (the whole list at a glance).
"""
import html as html_module

from django import template
from django.apps import apps
from django.utils.html import strip_tags
from django.utils.text import Truncator

register = template.Library()

# kind: (model, item url (None = the item's own link/pdf), heading en/hi, intro en/hi)
KINDS = {
    "portals": ("Important_Portals", "/important-portals-viewer/?portal={id}",
                ("All important government portals", "सभी महत्वपूर्ण सरकारी पोर्टल"),
                ("Official Indian government portals in one place: identity, health, education, jobs, farming, "
                 "digital services and more. Open any one to see what it is for and how to use it.",
                 "भारत सरकार के आधिकारिक पोर्टल एक जगह: पहचान, स्वास्थ्य, शिक्षा, रोज़गार, खेती, डिजिटल सेवाएँ और बहुत कुछ। "
                 "किसी भी पोर्टल को खोलकर देखें कि वह किस काम का है और कैसे इस्तेमाल करें।")),
    "documents": ("Important_Documents", "/important-documents-viewer/?document={id}",
                  ("All important documents", "सभी महत्वपूर्ण दस्तावेज़"),
                  ("How to get important documents in India: who can apply, which papers you need and where to apply.",
                   "भारत में ज़रूरी दस्तावेज़ कैसे बनवाएँ: कौन आवेदन कर सकता है, कौन से कागज़ चाहिए और कहाँ आवेदन करें।")),
    "legal": ("Legal_Registrations", "/entrepreneurship/legal-registrations-viewer/?registration={id}",
              ("All legal registrations for a business", "व्यवसाय के लिए सभी कानूनी पंजीकरण"),
              ("Registrations and licences for starting and running a small business in India, with who needs each "
               "one, the documents and how to apply.",
               "भारत में छोटा व्यवसाय शुरू करने और चलाने के लिए पंजीकरण और लाइसेंस: किसे चाहिए, कौन से दस्तावेज़ और कैसे आवेदन करें।")),
    "entities": ("Organization_Registration", "/entrepreneurship/organization-registrations-viewer/?registration={id}",
                 ("All ways to register a business or organisation", "व्यवसाय या संस्था पंजीकरण के सभी तरीके"),
                 ("Ways to register a business or organisation in India, with the documents and steps for each.",
                  "भारत में व्यवसाय या संस्था पंजीकृत करने के तरीके, हर तरीके के दस्तावेज़ और चरणों के साथ।")),
    "plans": ("Business_Plans", None,
              ("All business plan formats", "सभी व्यवसाय योजना प्रारूप"),
              ("Free, ready business plan formats (PDF) for small businesses, self-help groups and first-time "
               "entrepreneurs. Download one and fill it in for your own livelihood idea.",
               "छोटे व्यवसायों, स्वयं सहायता समूहों और नए उद्यमियों के लिए मुफ़्त, तैयार व्यवसाय योजना प्रारूप (PDF)। "
               "डाउनलोड करें और अपने आजीविका के विचार के लिए भरें।")),
    "ai": ("Artificial_Intelligence", None,
           ("All AI tools for entrepreneurs", "उद्यमियों के लिए सभी AI टूल"),
           ("AI tools that help small businesses and entrepreneurs with everyday work: writing, design, "
            "translation and marketing. A simple way to build digital skills for your business.",
            "AI टूल जो छोटे व्यवसायों और उद्यमियों को रोज़ के काम में मदद करते हैं: लिखना, डिज़ाइन, अनुवाद और मार्केटिंग। "
            "अपने व्यवसाय के लिए डिजिटल कौशल सीखने का आसान तरीका।")),
    "marketing": ("Marketing", None,
                  ("All marketing resources", "सभी मार्केटिंग संसाधन"),
                  ("Marketing resources for small businesses and self-help groups: online selling, government "
                   "marketplaces, social media and branding.",
                   "छोटे व्यवसायों और स्वयं सहायता समूहों के लिए मार्केटिंग संसाधन: ऑनलाइन बिक्री, सरकारी मार्केटप्लेस, "
                   "सोशल मीडिया और ब्रांडिंग।")),
    "announcements": ("Scheme_Announcements", None,
                      ("All scheme announcements", "सभी योजना घोषणाएँ"),
                      ("Latest government scheme announcements, each linking to the official notice.",
                       "सरकारी योजनाओं की नई घोषणाएँ, हर एक आधिकारिक सूचना से जुड़ी।")),
}


def _model(name):
    return next(m for m in apps.get_models() if m.__name__ == name)


def _field(obj, name, lang):
    if lang != "en" and hasattr(obj, "field_for"):
        try:
            return obj.field_for(name, lang) or ""
        except Exception:
            pass
    return getattr(obj, name, "") or ""


@register.inclusion_tag("custom_admin/_seo_index.html", takes_context=True)
def seo_index(context, kind):
    model_name, url_tpl, heads, intros = KINDS[kind]
    lang = context.get("lang") or "en"
    hi = lang == "hi"
    items = []
    for o in _model(model_name).objects.filter(status=1).order_by("title"):
        if url_tpl:
            url, external = url_tpl.format(id=o.id), False
        else:
            f = getattr(o, "pdf", None) or None
            url = f.url if f else (getattr(o, "link", "") or "")
            external = True
        if not url:
            continue
        desc = html_module.unescape(strip_tags(_field(o, "description", lang))) if hasattr(o, "description") else ""
        items.append({"title": _field(o, "title", lang) or o.title, "url": url, "external": external,
                      "desc": Truncator(" ".join(desc.split())).chars(150)})
    return {"heading": heads[1] if hi else heads[0], "intro": intros[1] if hi else intros[0], "items": items,
            "kind": kind, "topics": topic_links(lang)}


def topic_links(lang):
    """2026-12-11: visible links to the 4 topic pages (schemes/topics.py), shown under the full list."""
    from schemes.topics import ORDER, TOPICS
    hi = lang == "hi"
    return {"label": "विषय" if hi else "Topics",
            "items": [{"title": TOPICS[s]["hi" if hi else "en"]["short"],
                       "url": f"/pages-viewer/{s}/" + ("?lang=hi" if hi else "")} for s in ORDER]}


@register.inclusion_tag("custom_admin/_seo_topics.html", takes_context=True)
def seo_topics(context):
    return {"topics": topic_links(context.get("lang") or "en")}

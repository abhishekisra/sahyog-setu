"""2026-12-11 (user: "sahyog setu portal ka seo karo" + "quiz section har trending mein dikhe, skill development,
awareness, viral ho jaye").

Search words for the quiz section in every quiz language, so each language version of /quizzes/ and
/quiz/<slug>/ is its own findable page (title, description, canonical, hreflang, html lang), and the
structured data says what the quizzes teach (skill development, awareness) and in which languages."""
import json

BASE = "https://sahyogsetu.in"

# "<quiz name> — <SUFFIX> | Sahyog Setu"
SUFFIX = {
    "en": "Free Quiz with Certificate",
    "hi": "मुफ़्त क्विज़, प्रमाण पत्र के साथ",
    "ta": "இலவச வினாடி வினா, சான்றிதழுடன்",
    "te": "ఉచిత క్విజ్, సర్టిఫికెట్‌తో",
    "gu": "મફત ક્વિઝ, પ્રમાણપત્ર સાથે",
    "mr": "मोफत क्विझ, प्रमाणपत्रासह",
    "bn": "বিনামূল্যে কুইজ, সার্টিফিকেট সহ",
    "or": "ମାଗଣା କୁଇଜ, ସାର୍ଟିଫିକେଟ ସହ",
}

LIST_TITLE = {
    "en": "Free Skill Development & Awareness Quizzes with Certificate",
    "hi": "कौशल विकास और जागरूकता क्विज़ — मुफ़्त, प्रमाण पत्र के साथ",
    "ta": "திறன் மேம்பாடு மற்றும் விழிப்புணர்வு வினாடி வினா — இலவசம், சான்றிதழுடன்",
    "te": "నైపుణ్యాభివృద్ధి, అవగాహన క్విజ్‌లు — ఉచితం, సర్టిఫికెట్‌తో",
    "gu": "કૌશલ્ય વિકાસ અને જાગૃતિ ક્વિઝ — મફત, પ્રમાણપત્ર સાથે",
    "mr": "कौशल्य विकास आणि जागरूकता क्विझ — मोफत, प्रमाणपत्रासह",
    "bn": "দক্ষতা উন্নয়ন ও সচেতনতা কুইজ — বিনামূল্যে, সার্টিফিকেট সহ",
    "or": "ଦକ୍ଷତା ବିକାଶ ଓ ସଚେତନତା କୁଇଜ — ମାଗଣା, ସାର୍ଟିଫିକେଟ ସହ",
}

LIST_DESC = {
    "en": "Free skill development and awareness quizzes on self-help groups, cyber safety, government schemes, "
          "business and livelihood skills. Play in 9 languages, alone or as a group, and get a certificate.",
    "hi": "स्वयं सहायता समूह, साइबर सुरक्षा, सरकारी योजनाएँ, व्यवसाय और आजीविका कौशल पर मुफ़्त कौशल विकास और "
          "जागरूकता क्विज़। 9 भाषाओं में अकेले या समूह में खेलें और प्रमाण पत्र पाएँ।",
    "ta": "சுய உதவிக் குழுக்கள், இணையப் பாதுகாப்பு, அரசுத் திட்டங்கள், தொழில் மற்றும் வாழ்வாதாரத் திறன்கள் பற்றிய "
          "இலவச வினாடி வினா. 9 மொழிகளில் தனியாக அல்லது குழுவாக விளையாடி சான்றிதழ் பெறுங்கள்.",
    "te": "స్వయం సహాయక సంఘాలు, సైబర్ భద్రత, ప్రభుత్వ పథకాలు, వ్యాపారం, జీవనోపాధి నైపుణ్యాలపై ఉచిత క్విజ్‌లు. "
          "9 భాషల్లో ఒంటరిగా లేదా బృందంగా ఆడి సర్టిఫికెట్ పొందండి.",
    "gu": "સ્વ-સહાય જૂથો, સાયબર સુરક્ષા, સરકારી યોજનાઓ, વ્યવસાય અને આજીવિકા કૌશલ્ય પર મફત ક્વિઝ. "
          "9 ભાષાઓમાં એકલા કે જૂથમાં રમો અને પ્રમાણપત્ર મેળવો.",
    "mr": "स्वयं सहायता गट, सायबर सुरक्षा, सरकारी योजना, व्यवसाय आणि उपजीविका कौशल्यांवर मोफत क्विझ. "
          "9 भाषांमध्ये एकट्याने किंवा गटात खेळा आणि प्रमाणपत्र मिळवा.",
    "bn": "স্বনির্ভর গোষ্ঠী, সাইবার নিরাপত্তা, সরকারি প্রকল্প, ব্যবসা ও জীবিকার দক্ষতা নিয়ে বিনামূল্যে কুইজ। "
          "9টি ভাষায় একা বা দলে খেলুন এবং সার্টিফিকেট পান।",
    "or": "ସ୍ୱୟଂ ସହାୟକ ଗୋଷ୍ଠୀ, ସାଇବର ସୁରକ୍ଷା, ସରକାରୀ ଯୋଜନା, ବ୍ୟବସାୟ ଓ ଜୀବିକା ଦକ୍ଷତା ଉପରେ ମାଗଣା କୁଇଜ। "
          "9ଟି ଭାଷାରେ ଏକା ବା ଦଳରେ ଖେଳନ୍ତୁ ଏବଂ ସାର୍ଟିଫିକେଟ ପାଆନ୍ତୁ।",
}

KEYWORDS = "skill development, awareness, free quiz, online quiz with certificate, self-help group, SHG, " \
           "cyber safety, government schemes, entrepreneurship, livelihood skills, financial literacy"


def page_url(path, lang):
    return f"{BASE}{path}" + (f"?lang={lang}" if lang != "en" else "")


def alternates(path, codes):
    """[(hreflang, url)]: English is x-default; every other language this page really has gets its own URL."""
    out = [("en", page_url(path, "en")), ("x-default", page_url(path, "en"))]
    out += [(c, page_url(path, c)) for c in codes if c != "en"]
    return out


def quiz_title(title, lang):
    return f"{title} — {SUFFIX.get(lang, SUFFIX['en'])} | Sahyog Setu"


def list_title(lang):
    return f"{LIST_TITLE.get(lang, LIST_TITLE['en'])} | Sahyog Setu"


def _ld(obj):
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def quiz_jsonld(*, name, desc, url, image, langs, programme, question_count, list_url):
    quiz = {"@type": "Quiz", "name": name, "description": desc, "url": url, "inLanguage": langs,
            "isAccessibleForFree": True, "educationalLevel": "Beginner", "learningResourceType": "Quiz",
            "keywords": (programme + ", " if programme else "") + KEYWORDS,
            "teaches": programme or "Skill development and awareness",
            "educationalUse": ["skill development", "awareness"],
            "audience": {"@type": "EducationalAudience", "educationalRole": "student",
                         "audienceType": "Self-help group members, youth, women and small business owners"},
            "provider": {"@type": "Organization", "name": "Uplift Live Foundation", "url": BASE + "/"},
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "INR", "category": "Free"}}
    if question_count:
        quiz["numberOfQuestions"] = question_count
    if image:
        quiz["image"] = image
    crumbs = {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Sahyog Setu", "item": BASE + "/"},
        {"@type": "ListItem", "position": 2, "name": "Quizzes", "item": list_url},
        {"@type": "ListItem", "position": 3, "name": name, "item": url}]}
    return _ld({"@context": "https://schema.org", "@graph": [quiz, crumbs]})


def list_jsonld(*, name, desc, url, items):
    """items = [(title, url)]"""
    return _ld({"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "name": name, "description": desc, "url": url, "keywords": KEYWORDS,
         "isAccessibleForFree": True},
        {"@type": "ItemList", "itemListElement": [
            {"@type": "ListItem", "position": i, "name": t, "url": u} for i, (t, u) in enumerate(items, 1)]}]})

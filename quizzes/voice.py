"""2026-12-09 (user: "AI awaaz nahi, real voice chahiye" -> both questions and host lines -> "ElevenLabs" ->
"free mein dekho" -> samples -> "aurat wali aawaaz achhi hai, wahi lagao").

Natural voice for Jaagruk Champion: AI4Bharat IndicF5 (MIT licence, IIT Madras) speaking in the voice of AI4Bharat's
female reference speaker (MAR_F_WIKI_00001), made once on Google Colab and kept as MP3 files (VoiceClip). The
phone's own robot voice is never used in the game.
* Colab notebook /i18n-job/<token>/voice.ipynb asks /i18n-job/<token>/voice/items.json?lang=hi for clips still
  missing (new question, or its text changed), makes them, and posts each MP3 to /i18n-job/<token>/voice/upload.
* Each question = its text + each of its 4 options as separate clips (the game shuffles options; the option
  numbers are the separate host lines opt1..opt4).
* The game reads a question only when the question and all 4 options have clips in that language; host lines
  (right / wrong / safe step ...) play with sound on, and the short tone plays where a line has no clip yet.
* IndicF5 has no English, so English games have no read-aloud.
"""
import hashlib
import json
import os
import re

from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.utils.html import strip_tags
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import Questions, Quizzes, VoiceClip

MAX_BYTES = 1900 * 1024       # /i18n-job/ accepts 2 MB
VOICE_LANGS = ("hi", "mr", "gu", "ta", "te")          # IndicF5 languages we use (no English)
REF_DIR = "/var/lib/sahyog-i18n/voice"
REF_TEXT = "दिगंतराव्दारे अंतराळ कक्षेतला कचरा चिन्हित करण्यासाठी प्रयत्न केले जात आहे."

# key -> {lang: what the host says}. 2026-12-09 (user: "AI feel na aaye, bolchal ki bhasha"): everyday spoken
# words, not formal/bookish; no TV-show catchphrases. Options are read as "First, <option>. Second, ..."
LINES = {
    "welcome": {"hi": "नमस्ते! जागरूक चैंपियन में आपका स्वागत है। चलिए, खेल शुरू करते हैं!",
                "mr": "नमस्कार! जागरूक चॅम्पियनमध्ये तुमचं स्वागत आहे. चला, खेळ सुरू करूया!",
                "gu": "નમસ્તે! જાગૃત ચેમ્પિયનમાં તમારું સ્વાગત છે. ચાલો, રમત શરૂ કરીએ!",
                "ta": "வணக்கம்! விழிப்புணர்வு சாம்பியனுக்கு வாங்க. விளையாட்டை ஆரம்பிக்கலாம்!",
                "te": "నమస్తే! జాగృత ఛాంపియన్‌కు స్వాగతం. ఆట మొదలుపెడదాం!"},
    "opt1": {"hi": "पहला,", "mr": "पहिला,", "gu": "પહેલો,", "ta": "ஒன்று,", "te": "ఒకటి,"},
    "opt2": {"hi": "दूसरा,", "mr": "दुसरा,", "gu": "બીજો,", "ta": "இரண்டு,", "te": "రెండు,"},
    "opt3": {"hi": "तीसरा,", "mr": "तिसरा,", "gu": "ત્રીજો,", "ta": "மூன்று,", "te": "మూడు,"},
    "opt4": {"hi": "चौथा,", "mr": "चौथा,", "gu": "ચોથો,", "ta": "நான்கு,", "te": "నాలుగు,"},
    "sure": {"hi": "तो पक्का, यही जवाब?", "mr": "मग, हेच उत्तर पक्कं?", "gu": "તો પાકું, આ જ જવાબ?",
             "ta": "அப்போ, இதுதான் உங்க பதிலா?", "te": "అయితే, ఇదే మీ జవాబా?"},
    "right": {"hi": "अरे वाह! एकदम सही जवाब!", "mr": "अरे वा! एकदम बरोबर उत्तर!", "gu": "અરે વાહ! એકદમ સાચો જવાબ!",
              "ta": "அடடே! சரியான பதில்!", "te": "అరె వాహ్! సరైన జవాబు!"},
    "wrong": {"hi": "ओह! ये सही जवाब नहीं है।", "mr": "अरेरे! हे बरोबर उत्तर नाही.", "gu": "અરેરે! આ સાચો જવાબ નથી.",
              "ta": "அச்சச்சோ! இது சரியான பதில் இல்லை.", "te": "అయ్యో! ఇది సరైన జవాబు కాదు."},
    "safe": {"hi": "बहुत बढ़िया! अब आपके ये अंक पक्के हो गए।", "mr": "खूप छान! आता तुमचे हे गुण पक्के झाले.",
             "gu": "ખૂબ સરસ! હવે તમારા આ અંક પાકા થઈ ગયા.", "ta": "சூப்பர்! இப்போ உங்க மதிப்பெண் பாதுகாப்பா இருக்கு.",
             "te": "సూపర్! ఇప్పుడు మీ పాయింట్లు భద్రంగా ఉన్నాయి."},
    "next": {"hi": "चलिए, अगला सवाल सुनते हैं।", "mr": "चला, पुढचा प्रश्न ऐकूया.", "gu": "ચાલો, આગળનો પ્રશ્ન સાંભળીએ.",
             "ta": "சரி, அடுத்த கேள்வியைக் கேட்போம்.", "te": "సరే, తర్వాతి ప్రశ్న విందాం."},
    "won": {"hi": "वाह, कमाल कर दिया! आप बन गए हैं जागरूक चैंपियन!", "mr": "वा, कमाल केलीत! तुम्ही जागरूक चॅम्पियन झालात!",
            "gu": "વાહ, કમાલ કરી દીધી! તમે જાગૃત ચેમ્પિયન બની ગયા!", "ta": "வாவ், அசத்திட்டீங்க! நீங்க விழிப்புணர்வு சாம்பியன்!",
            "te": "వావ్, అదరగొట్టారు! మీరు జాగృత ఛాంపియన్!"},
    "out": {"hi": "कोई बात नहीं, आपने बहुत अच्छा खेला!", "mr": "काही हरकत नाही, तुम्ही खूप छान खेळलात!",
            "gu": "કંઈ વાંધો નહીં, તમે ખૂબ સરસ રમ્યા!", "ta": "பரவாயில்லை, நீங்க ரொம்ப நல்லா விளையாடினீங்க!",
            "te": "పర్వాలేదు, మీరు చాలా బాగా ఆడారు!"},
    "stopped": {"hi": "बिल्कुल सही फ़ैसला! आपके अंक आपके पास हैं।", "mr": "अगदी योग्य निर्णय! तुमचे गुण तुमच्याकडेच आहेत.",
                "gu": "એકદમ યોગ્ય નિર્ણય! તમારા અંક તમારી પાસે જ છે.", "ta": "நல்ல முடிவு! உங்க மதிப்பெண் உங்ககிட்டயே இருக்கு.",
                "te": "మంచి నిర్ణయం! మీ పాయింట్లు మీ దగ్గరే ఉన్నాయి."},
}


# ------------------------------------------------------------------ used by the game

def lines_for(lang):
    """{key: url} of recorded host lines in this language."""
    return {c.line_key: c.file.url for c in VoiceClip.objects.filter(language=lang, kind="line").order_by("created_at")}


def question_voice(q, lang):
    """{'q': url, 'o': {1: url, ...}} -- only when the question and all 4 options are recorded."""
    clips = list(VoiceClip.objects.filter(language=lang, question=q, kind__in=("q", "o")).order_by("created_at"))
    qurl = next((c.file.url for c in reversed(clips) if c.kind == "q"), None)
    opts = {}
    for c in clips:
        if c.kind == "o":
            opts[c.option] = c.file.url
    if not qurl or any(n not in opts for n in (1, 2, 3, 4)):
        return None
    return {"q": qurl, "o": opts}


def quiz_has_voice(quiz, lang):
    return VoiceClip.objects.filter(language=lang, question__quiz=quiz, kind="q").exists()


# ------------------------------------------------------------------ Colab exchange (token as for translations)

def speech_text(t):
    """What the voice says: plain text; an English word repeated in brackets after the Indian-language word
    ("रैनसमवेयर (Ransomware)") is said once, the way people speak."""
    t = " ".join(strip_tags(str(t or "")).replace("&nbsp;", " ").split())
    if re.search(r"[\u0900-\u0DFF]", t):
        t = re.sub(r"\s*\([A-Za-z0-9][^()]*\)", "", t)
    return t.replace("_", " ").strip()


def _hash(t):
    return hashlib.sha1(t.encode("utf-8")).hexdigest()[:12]


def wanted(lang):
    """Every clip the game can use in this language: [{id, kind, qid, opt, key, text}]."""
    from .views import available_languages_for
    out = [{"kind": "line", "qid": 0, "opt": 0, "key": k, "text": v[lang]} for k, v in LINES.items() if v.get(lang)]
    for quiz in Quizzes.objects.filter(status=True):
        if not quiz.is_live or lang not in available_languages_for(quiz)[1]:
            continue
        for q in Questions.all_objects.filter(quiz=quiz).order_by("difficulty", "id"):
            out.append({"kind": "q", "qid": q.id, "opt": 0, "key": "", "text": speech_text(q.text_for(lang))})
            for n, t in q.options_for(lang):
                out.append({"kind": "o", "qid": q.id, "opt": int(n), "key": "", "text": speech_text(t)})
    for it in out:
        it["id"] = f"{lang}|{it['kind']}|{it['qid']}|{it['opt']}|{it['key']}|{_hash(it['text'])}"
    return [it for it in out if it["text"]]


def missing(lang):
    have = {(c.kind, c.question_id or 0, c.option, c.line_key, _hash(c.text_snapshot))
            for c in VoiceClip.objects.filter(language=lang)}
    return [it for it in wanted(lang) if (it["kind"], it["qid"], it["opt"], it["key"], _hash(it["text"])) not in have]


def _guard(token):
    from languages.views_i18n import _token_ok
    if not _token_ok(token):
        raise Http404()


def items_view(request, token):
    _guard(token)
    lang = request.GET.get("lang", "")
    if lang not in VOICE_LANGS:
        return JsonResponse({"ok": False, "error": "lang must be one of " + ", ".join(VOICE_LANGS)}, status=400)
    todo = missing(lang)
    return JsonResponse({"ok": True, "lang": lang, "total": len(wanted(lang)), "missing": len(todo),
                         "items": todo[:int(request.GET.get("limit") or 400)], "ref_text": REF_TEXT})


def ref_view(request, token):
    _guard(token)
    p = os.path.join(REF_DIR, "ref.wav")
    if not os.path.exists(p):
        raise Http404()
    return FileResponse(open(p, "rb"), content_type="audio/wav")


@csrf_exempt
@require_POST
def upload_view(request, token):
    _guard(token)
    iid, f = request.POST.get("id", ""), request.FILES.get("file")
    if not f or f.size > MAX_BYTES or f.size < 500:
        return JsonResponse({"ok": False, "error": "bad file"}, status=400)
    parts = iid.split("|")
    if len(parts) != 6 or parts[0] not in VOICE_LANGS:
        return JsonResponse({"ok": False, "error": "bad id"}, status=400)
    lang = parts[0]
    it = next((x for x in wanted(lang) if x["id"] == iid), None)
    if not it:
        return JsonResponse({"ok": False, "error": "unknown or changed item"}, status=409)
    head = f.read(4)
    f.seek(0)
    if not (head[:3] == b"ID3" or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")):
        return JsonResponse({"ok": False, "error": "send MP3"}, status=400)
    q = Questions.all_objects.filter(id=it["qid"]).first() if it["qid"] else None
    f.name = f"{lang}-{it['kind']}-{it['qid'] or it['key']}-{it['opt']}.mp3"
    VoiceClip.objects.filter(language=lang, kind=it["kind"], question=q, option=it["opt"], line_key=it["key"]).delete()
    VoiceClip.objects.create(language=lang, kind=it["kind"], question=q, option=it["opt"], line_key=it["key"],
                             file=f, text_snapshot=it["text"])
    return JsonResponse({"ok": True})


def notebook_view(request, token):
    _guard(token)
    p = os.path.join(os.path.dirname(__file__), "colab", "sahyog_voice.ipynb")
    with open(p, encoding="utf-8") as fh:
        nb = fh.read().replace("__SAHYOG_TOKEN__", token)
    resp = HttpResponse(nb, content_type="application/x-ipynb+json")
    resp["Content-Disposition"] = 'attachment; filename="sahyog_voice.ipynb"'
    return resp

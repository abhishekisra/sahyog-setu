"""2026-12-09 (user: "quiz ko KBC ki tarah banao", name chosen: "Jaagruk Champion").

A 12-step ladder game on any live quiz. Our own game and look -- no name, logo, music, colours or catchphrases of
any TV show. Rules:
  * 12 questions, easy (1-4) -> medium (5-8) -> hard (9-12), from the quiz's own levelled bank.
  * Each right answer climbs one step of "Gyan Ank" (points only, never money): LADDER below.
  * Safe steps 4 and 8: a wrong answer after them still keeps that step's points.
  * Three helps, once each: 50-50, "People's choice" (what earlier players picked for this question -- real
    answers, shown only when at least POLL_MIN people answered it), and "Change question" (same level).
  * Before every answer the player may stop and keep the points won so far.
  * No timer (think calmly); the server keeps a generous time budget.

Everything that decides the game lives on the server (attempt.extra); the page only ever gets the current question.
Answers are stored as normal QuestionResponse rows (they feed "People's choice" for later players).
Attempts are kind="champ": hidden from the default manager, so no quiz certificate, no one-attempt lock, not in
the main analytics. The player gets a Jaagruk Champion card (PNG) instead.
"""
import io
import os
import random

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from .models import QuestionResponse, Questions, QuizAttempt, Quizzes

LADDER = [100, 200, 500, 1000, 2000, 5000, 10000, 20000, 30000, 50000, 75000, 100000]
SAFE_STEPS = (4, 8)          # 1-based steps whose points are kept after a wrong answer
STEP_LEVEL = ["easy"] * 4 + ["medium"] * 4 + ["hard"] * 4
POLL_MIN = 10                # People's choice needs at least this many earlier answers
BUDGET_SECONDS = 3 * 3600
CARD_SALT = "champ-card"

S = {
    "en": {
        "share": "Share on WhatsApp", "share_text": "I won {p} Gyan Ank in Jaagruk Champion on Sahyog Setu ({q}). Can you climb higher? Play here:", "sound": "Sound",
        "read": "Read aloud",
        "title": "Jaagruk Champion", "tag": "Climb 12 steps of knowledge. Every right answer takes you one step up.",
        "step": "Step", "of": "of", "points": "Gyan Ank", "safe": "Safe step", "now": "Points now",
        "fifty": "50-50", "poll": "People's choice", "swap": "Change question",
        "stop": "Stop and keep {p} Gyan Ank", "sure": "Final answer?", "yes": "Yes, final", "no": "Change",
        "right": "Right answer!", "wrong": "Not right.", "answer_was": "The right answer:", "next": "Next question →",
        "won": "Jaagruk Champion! You climbed all 12 steps.", "out": "The game is over.",
        "stopped": "You stopped safely.", "you_got": "You won {p} Gyan Ank", "reached": "You reached step {s} of 12.",
        "card": "Download your Champion card", "again": "Play again", "back": "Back to the quiz",
        "poll_few": "Too few people have answered this question yet. This help is still yours.",
        "poll_note": "What earlier players picked", "used": "Used", "level_easy": "Easy", "level_medium": "Medium",
        "level_hard": "Hard", "practical": "Real-life", "points_only": "Gyan Ank are points only, not money.",
        "start": "Play Jaagruk Champion", "rules": "12 questions, easy to hard. 3 helps. 2 safe steps. Stop any time and keep your points.",
        "safe_kept": "Your safe-step points are kept.", "loading": "Please wait…", "error": "Something went wrong. Please try again.",
    },
    "hi": {
        "share": "WhatsApp पर भेजें", "share_text": "मैंने सहयोग सेतु पर जागरूक चैंपियन ({q}) में {p} ज्ञान अंक जीते। क्या आप मुझसे ऊपर जा सकते हैं? यहाँ खेलें:", "sound": "आवाज़",
        "read": "पढ़कर सुनाएँ",
        "title": "जागरूक चैंपियन", "tag": "ज्ञान की 12 सीढ़ियाँ चढ़ें। हर सही जवाब आपको एक सीढ़ी ऊपर ले जाता है।",
        "step": "सीढ़ी", "of": "/", "points": "ज्ञान अंक", "safe": "सुरक्षित पड़ाव", "now": "अभी के अंक",
        "fifty": "50-50", "poll": "लोगों की राय", "swap": "सवाल बदलें",
        "stop": "यहीं रुकें और {p} ज्ञान अंक पक्के करें", "sure": "यही जवाब पक्का?", "yes": "हाँ, पक्का", "no": "बदलें",
        "right": "सही जवाब!", "wrong": "सही नहीं।", "answer_was": "सही जवाब:", "next": "अगला सवाल →",
        "won": "जागरूक चैंपियन! आपने सभी 12 सीढ़ियाँ चढ़ लीं।", "out": "खेल ख़त्म हुआ।",
        "stopped": "आप सुरक्षित रुक गए।", "you_got": "आपने {p} ज्ञान अंक जीते", "reached": "आप 12 में से सीढ़ी {s} तक पहुँचे।",
        "card": "अपना चैंपियन कार्ड डाउनलोड करें", "again": "फिर से खेलें", "back": "क्विज़ पर वापस",
        "poll_few": "इस सवाल पर अभी बहुत कम लोगों ने जवाब दिया है। यह मदद अभी भी आपके पास है।",
        "poll_note": "पहले खेलने वालों ने क्या चुना", "used": "इस्तेमाल हो गई", "level_easy": "आसान", "level_medium": "मध्यम",
        "level_hard": "कठिन", "practical": "असल ज़िंदगी", "points_only": "ज्ञान अंक सिर्फ़ अंक हैं, पैसे नहीं।",
        "start": "जागरूक चैंपियन खेलें", "rules": "12 सवाल, आसान से कठिन। 3 मदद। 2 सुरक्षित पड़ाव। कभी भी रुकें और अपने अंक पक्के करें।",
        "safe_kept": "आपके सुरक्षित पड़ाव के अंक पक्के हैं।", "loading": "कृपया रुकें…", "error": "कुछ गड़बड़ हुई। फिर से कोशिश करें।",
    },
    "ta": {
        "share": "WhatsApp-ல் பகிர்", "share_text": "சஹயோக் சேதுவில் விழிப்புணர்வு சாம்பியன் ({q}) விளையாட்டில் {p} அறிவு மதிப்பெண் வென்றேன். நீங்கள் இன்னும் மேலே ஏற முடியுமா? இங்கே விளையாடுங்கள்:", "sound": "ஒலி",
        "read": "வாசித்துக் காட்டு",
        "title": "விழிப்புணர்வு சாம்பியன்", "tag": "அறிவின் 12 படிகளில் ஏறுங்கள். ஒவ்வொரு சரியான பதிலும் உங்களை ஒரு படி மேலே கொண்டு செல்லும்.",
        "step": "படி", "of": "/", "points": "அறிவு மதிப்பெண்", "safe": "பாதுகாப்பான படி", "now": "இப்போதைய மதிப்பெண்",
        "fifty": "50-50", "poll": "மக்களின் கருத்து", "swap": "கேள்வியை மாற்று",
        "stop": "இங்கே நிறுத்தி {p} அறிவு மதிப்பெண்ணை வைத்துக்கொள்ளுங்கள்", "sure": "இதுதான் இறுதி பதிலா?", "yes": "ஆம், இறுதி", "no": "மாற்று",
        "right": "சரியான பதில்!", "wrong": "சரியில்லை.", "answer_was": "சரியான பதில்:", "next": "அடுத்த கேள்வி →",
        "won": "விழிப்புணர்வு சாம்பியன்! 12 படிகளையும் ஏறிவிட்டீர்கள்.", "out": "விளையாட்டு முடிந்தது.",
        "stopped": "நீங்கள் பாதுகாப்பாக நிறுத்தினீர்கள்.", "you_got": "நீங்கள் {p} அறிவு மதிப்பெண் வென்றீர்கள்", "reached": "12 இல் படி {s} வரை வந்தீர்கள்.",
        "card": "உங்கள் சாம்பியன் அட்டையைப் பதிவிறக்குங்கள்", "again": "மீண்டும் விளையாடு", "back": "வினாடி வினாவுக்குத் திரும்பு",
        "poll_few": "இந்தக் கேள்விக்கு இன்னும் மிகச் சிலரே பதிலளித்துள்ளனர். இந்த உதவி இன்னும் உங்களிடமே உள்ளது.",
        "poll_note": "முன்பு விளையாடியவர்கள் தேர்ந்தெடுத்தது", "used": "பயன்படுத்தப்பட்டது", "level_easy": "எளிது", "level_medium": "நடுத்தரம்",
        "level_hard": "கடினம்", "practical": "நிஜ வாழ்க்கை", "points_only": "அறிவு மதிப்பெண் வெறும் மதிப்பெண் மட்டுமே, பணம் அல்ல.",
        "start": "விழிப்புணர்வு சாம்பியன் விளையாடு", "rules": "12 கேள்விகள், எளிதிலிருந்து கடினம் வரை. 3 உதவிகள். 2 பாதுகாப்பான படிகள். எப்போது வேண்டுமானாலும் நிறுத்தி மதிப்பெண்ணை வைத்துக்கொள்ளலாம்.",
        "safe_kept": "உங்கள் பாதுகாப்பான படி மதிப்பெண் உங்களிடமே உள்ளது.", "loading": "காத்திருக்கவும்…", "error": "ஏதோ தவறு நடந்தது. மீண்டும் முயலவும்.",
    },
    "te": {
        "share": "WhatsAppలో పంపండి", "share_text": "సహయోగ్ సేతులో జాగృత ఛాంపియన్ ({q})లో నేను {p} జ్ఞాన పాయింట్లు గెలిచాను. మీరు ఇంకా పైకి ఎక్కగలరా? ఇక్కడ ఆడండి:", "sound": "శబ్దం",
        "read": "చదివి వినిపించు",
        "title": "జాగృత ఛాంపియన్", "tag": "జ్ఞానపు 12 మెట్లు ఎక్కండి. ప్రతి సరైన జవాబు మిమ్మల్ని ఒక మెట్టు పైకి తీసుకెళ్తుంది.",
        "step": "మెట్టు", "of": "/", "points": "జ్ఞాన పాయింట్లు", "safe": "సురక్షిత మెట్టు", "now": "ఇప్పటి పాయింట్లు",
        "fifty": "50-50", "poll": "ప్రజల అభిప్రాయం", "swap": "ప్రశ్న మార్చు",
        "stop": "ఇక్కడ ఆగి {p} జ్ఞాన పాయింట్లు ఉంచుకోండి", "sure": "ఇదే చివరి జవాబా?", "yes": "అవును, చివరిది", "no": "మార్చు",
        "right": "సరైన జవాబు!", "wrong": "సరైనది కాదు.", "answer_was": "సరైన జవాబు:", "next": "తదుపరి ప్రశ్న →",
        "won": "జాగృత ఛాంపియన్! మీరు 12 మెట్లూ ఎక్కారు.", "out": "ఆట ముగిసింది.",
        "stopped": "మీరు సురక్షితంగా ఆగారు.", "you_got": "మీరు {p} జ్ఞాన పాయింట్లు గెలిచారు", "reached": "మీరు 12లో మెట్టు {s} వరకు చేరారు.",
        "card": "మీ ఛాంపియన్ కార్డ్ డౌన్‌లోడ్ చేయండి", "again": "మళ్ళీ ఆడండి", "back": "క్విజ్‌కు తిరిగి",
        "poll_few": "ఈ ప్రశ్నకు ఇంకా చాలా తక్కువ మంది జవాబిచ్చారు. ఈ సహాయం ఇంకా మీ దగ్గరే ఉంది.",
        "poll_note": "ముందు ఆడినవారు ఎంచుకున్నది", "used": "వాడబడింది", "level_easy": "సులభం", "level_medium": "మధ్యస్థం",
        "level_hard": "కష్టం", "practical": "నిజ జీవితం", "points_only": "జ్ఞాన పాయింట్లు కేవలం పాయింట్లు మాత్రమే, డబ్బు కాదు.",
        "start": "జాగృత ఛాంపియన్ ఆడండి", "rules": "12 ప్రశ్నలు, సులభం నుండి కష్టం వరకు. 3 సహాయాలు. 2 సురక్షిత మెట్లు. ఎప్పుడైనా ఆగి పాయింట్లు ఉంచుకోవచ్చు.",
        "safe_kept": "మీ సురక్షిత మెట్టు పాయింట్లు మీకే ఉంటాయి.", "loading": "దయచేసి వేచి ఉండండి…", "error": "ఏదో పొరపాటు జరిగింది. మళ్ళీ ప్రయత్నించండి.",
    },
    "gu": {
        "share": "WhatsApp પર મોકલો", "share_text": "મેં સહયોગ સેતુ પર જાગૃત ચેમ્પિયન ({q})માં {p} જ્ઞાન અંક જીત્યા. શું તમે મારાથી ઉપર જઈ શકો? અહીં રમો:", "sound": "અવાજ",
        "read": "વાંચીને સંભળાવો",
        "title": "જાગૃત ચેમ્પિયન", "tag": "જ્ઞાનની 12 સીડી ચઢો. દરેક સાચો જવાબ તમને એક સીડી ઉપર લઈ જાય છે.",
        "step": "સીડી", "of": "/", "points": "જ્ઞાન અંક", "safe": "સુરક્ષિત પડાવ", "now": "હાલના અંક",
        "fifty": "50-50", "poll": "લોકોનો મત", "swap": "પ્રશ્ન બદલો",
        "stop": "અહીં રોકાઈ {p} જ્ઞાન અંક પાકા કરો", "sure": "આ જ જવાબ પાકો?", "yes": "હા, પાકો", "no": "બદલો",
        "right": "સાચો જવાબ!", "wrong": "સાચો નથી.", "answer_was": "સાચો જવાબ:", "next": "આગળનો પ્રશ્ન →",
        "won": "જાગૃત ચેમ્પિયન! તમે બધી 12 સીડી ચઢી ગયા.", "out": "રમત પૂરી થઈ.",
        "stopped": "તમે સુરક્ષિત રીતે રોકાયા.", "you_got": "તમે {p} જ્ઞાન અંક જીત્યા", "reached": "તમે 12માંથી સીડી {s} સુધી પહોંચ્યા.",
        "card": "તમારું ચેમ્પિયન કાર્ડ ડાઉનલોડ કરો", "again": "ફરી રમો", "back": "ક્વિઝ પર પાછા",
        "poll_few": "આ પ્રશ્નનો હજી બહુ ઓછા લોકોએ જવાબ આપ્યો છે. આ મદદ હજી તમારી પાસે છે.",
        "poll_note": "પહેલાં રમનારાઓએ શું પસંદ કર્યું", "used": "વપરાઈ ગઈ", "level_easy": "સરળ", "level_medium": "મધ્યમ",
        "level_hard": "કઠિન", "practical": "વાસ્તવિક જીવન", "points_only": "જ્ઞાન અંક માત્ર અંક છે, પૈસા નહીં.",
        "start": "જાગૃત ચેમ્પિયન રમો", "rules": "12 પ્રશ્નો, સરળથી કઠિન. 3 મદદ. 2 સુરક્ષિત પડાવ. ક્યારેય પણ રોકાઈને અંક પાકા કરો.",
        "safe_kept": "તમારા સુરક્ષિત પડાવના અંક પાકા છે.", "loading": "કૃપા કરી રાહ જુઓ…", "error": "કંઈક ખોટું થયું. ફરી પ્રયાસ કરો.",
    },
    "mr": {
        "share": "WhatsApp वर पाठवा", "share_text": "मी सहयोग सेतूवर जागरूक चॅम्पियन ({q}) मध्ये {p} ज्ञान गुण जिंकले. तुम्ही माझ्यापेक्षा वर जाऊ शकता का? इथे खेळा:", "sound": "आवाज",
        "read": "वाचून दाखवा",
        "title": "जागरूक चॅम्पियन", "tag": "ज्ञानाच्या 12 पायऱ्या चढा. प्रत्येक बरोबर उत्तर तुम्हाला एक पायरी वर नेते.",
        "step": "पायरी", "of": "/", "points": "ज्ञान गुण", "safe": "सुरक्षित टप्पा", "now": "सध्याचे गुण",
        "fifty": "50-50", "poll": "लोकांचे मत", "swap": "प्रश्न बदला",
        "stop": "इथेच थांबा आणि {p} ज्ञान गुण पक्के करा", "sure": "हेच उत्तर पक्के?", "yes": "हो, पक्के", "no": "बदला",
        "right": "बरोबर उत्तर!", "wrong": "बरोबर नाही.", "answer_was": "बरोबर उत्तर:", "next": "पुढचा प्रश्न →",
        "won": "जागरूक चॅम्पियन! तुम्ही सर्व 12 पायऱ्या चढलात.", "out": "खेळ संपला.",
        "stopped": "तुम्ही सुरक्षितपणे थांबलात.", "you_got": "तुम्ही {p} ज्ञान गुण जिंकले", "reached": "तुम्ही 12 पैकी पायरी {s} पर्यंत पोहोचलात.",
        "card": "तुमचे चॅम्पियन कार्ड डाउनलोड करा", "again": "पुन्हा खेळा", "back": "क्विझकडे परत",
        "poll_few": "या प्रश्नाला अजून खूप कमी लोकांनी उत्तर दिले आहे. ही मदत अजून तुमच्याकडे आहे.",
        "poll_note": "आधी खेळणाऱ्यांनी काय निवडले", "used": "वापरली", "level_easy": "सोपे", "level_medium": "मध्यम",
        "level_hard": "कठीण", "practical": "प्रत्यक्ष जीवन", "points_only": "ज्ञान गुण फक्त गुण आहेत, पैसे नाहीत.",
        "start": "जागरूक चॅम्पियन खेळा", "rules": "12 प्रश्न, सोप्यापासून कठीणपर्यंत. 3 मदत. 2 सुरक्षित टप्पे. कधीही थांबा आणि गुण पक्के करा.",
        "safe_kept": "तुमचे सुरक्षित टप्प्याचे गुण पक्के आहेत.", "loading": "कृपया थांबा…", "error": "काहीतरी चुकले. पुन्हा प्रयत्न करा.",
    },
}


def strings(lang):
    out = dict(S["en"], **S.get(lang, {}))
    from .views import quiz_ui_strings          # read-aloud words shared with the quiz page
    ui = quiz_ui_strings(lang)
    out.update({k: ui.get(k, "") for k in ("option_word", "tts_offer", "tts_yes", "tts_no")})
    from .daily import strings as daily_strings
    out["daily"] = daily_strings(lang)["title"]
    return out


def _views():
    from . import views
    return views


# ------------------------------------------------------------------ building a game

def _pick(bank, level, n, avoid):
    pool = [q for q in bank if q.difficulty == level and q.id not in avoid]
    random.shuffle(pool)
    return pool[:n]


def _build(quiz):
    """12 ladder ids (easy -> hard) + one reserve per level for 'Change question'."""
    bank = list(Questions.objects.filter(quiz=quiz).only("id", "difficulty", "practical"))
    used, ladder, reserve = set(), [], {}
    order = (("easy", "medium"), ("medium", "easy"), ("hard", "medium"))   # fall back to a near level if short
    for block, (lvl, alt) in enumerate(order):
        got = _pick(bank, lvl, 4, used)
        if len(got) < 4:
            got += _pick(bank, alt, 4 - len(got), used | {q.id for q in got})
        got.sort(key=lambda q: q.practical)                                  # real-life ones later in each block
        ladder += [q.id for q in got]
        used |= {q.id for q in got}
    for lvl in ("easy", "medium", "hard"):
        r = _pick(bank, lvl, 1, used)
        if r:
            reserve[lvl] = r[0].id
            used.add(r[0].id)
    return ladder, reserve


def _get_attempt(request, quiz, lang, new=False):
    v = _views()
    a = QuizAttempt.all_objects.filter(kind=QuizAttempt.KIND_CHAMP, user=request.user, quiz=quiz,
                                       completed_at__isnull=True).first()
    if a and (new or (timezone.now() - a.started_at).total_seconds() > BUDGET_SECONDS):
        _finish(a, "abandoned")
        a = None
    if a:
        return a
    ladder, reserve = _build(quiz)
    if len(ladder) < 12:
        return None
    lock = f"champ_{request.user.id}_{quiz.id}"
    QuizAttempt.all_objects.filter(live_lock=lock).update(live_lock=None)
    return QuizAttempt.all_objects.create(
        user=request.user, quiz=quiz, kind=QuizAttempt.KIND_CHAMP, untimed=True, question_ids=ladder,
        total_questions=12, language=lang, live_lock=lock,
        source=v.clean_source(request.session.get(v._source_session_key(quiz.id), "direct")),
        extra={"step": 0, "reserve": reserve, "used": {}, "hide": [], "poll": None, "ended": ""})


def _banked(step):
    """Points won after clearing `step` questions."""
    return LADDER[step - 1] if step else 0


def _safe_points(step):
    return max([LADDER[s - 1] for s in SAFE_STEPS if s <= step] or [0])


def _finish(a, how):
    ex = dict(a.extra or {})
    step = ex.get("step", 0)
    pts = _banked(step) if how in ("won", "stop") else _safe_points(step) if how == "wrong" else _banked(step)
    ex.update({"ended": how, "points": pts})
    a.extra = ex
    a.score = step
    a.percentage = round(step * 100 / 12, 1)
    a.passed = step >= SAFE_STEPS[0]
    a.completed_at = timezone.now()
    a.time_taken_seconds = int((a.completed_at - a.started_at).total_seconds())
    a.live_lock = None
    a.save(update_fields=["extra", "score", "percentage", "passed", "completed_at", "time_taken_seconds", "live_lock"])


# ------------------------------------------------------------------ state for the page

def _question(a):
    v = _views()
    ex = a.extra
    qid = a.question_ids[ex["step"]]
    q = Questions.objects.get(id=qid)
    opts = dict(q.options_for(a.language))
    from .voice import VOICE_LANGS, question_voice
    order = v.option_order(a, q.id)
    qv = question_voice(q, a.language) if a.language in VOICE_LANGS else None
    return {"id": q.id, "text": q.text_for(a.language), "level": q.difficulty, "practical": q.practical,
            "image": q.image.url if q.image else "",
            "options": [opts[n] for n in order],
            "voice": {"q": qv["q"], "opts": [qv["o"][n] for n in order]} if qv else None}


def state(a):
    ex = a.extra or {}
    st = {"step": ex.get("step", 0), "ladder": LADDER, "safe": list(SAFE_STEPS), "used": ex.get("used", {}),
          "banked": _banked(ex.get("step", 0)), "ended": ex.get("ended", ""), "points": ex.get("points")}
    if a.completed_at:
        st["card"] = reverse("champion_card", kwargs={"token": signing.dumps(a.id, salt=CARD_SALT)})
        return st
    st["q"] = _question(a)
    st["hide"] = ex.get("hide", []) if ex.get("hide_q") == st["q"]["id"] else []
    st["poll"] = ex.get("poll") if ex.get("poll_q") == st["q"]["id"] else None
    return st


# ------------------------------------------------------------------ views

def champion_page(request, slug):
    quiz = get_object_or_404(Quizzes, slug=slug, status=True)
    v = _views()
    lang = v.clean_language(request.GET.get("lang", "en"))
    if not request.user.is_authenticated:
        # no-login path: quiz_go asks name/mobile once, then sends the player back here (sq_next cookie)
        resp = redirect(reverse("quiz_go", kwargs={"slug": quiz.slug}) + f"?lang={lang}")
        resp.set_cookie("sq_next", "champion", max_age=1800, samesite="Lax", secure=True)
        return resp
    if not quiz.is_live:
        return redirect("quiz_landing", slug=quiz.slug)
    request.session.setdefault(v._source_session_key(quiz.id), v.clean_source(request.GET.get("src", "direct")))
    a = _get_attempt(request, quiz, lang, new=request.GET.get("new") == "1")
    if a is None:
        return redirect("quiz_landing", slug=quiz.slug)
    if request.GET.get("new") == "1":
        return redirect(reverse("champion_page", kwargs={"slug": quiz.slug}) + f"?lang={lang}")
    resp = render(request, "custom_admin/quizzes/champion.html", {
        "quiz": quiz, "lang": a.language, "s": strings(a.language), "st": state(a),
        "act_url": reverse("champion_act", kwargs={"quiz_id": quiz.id}),
        "landing": reverse("quiz_landing", kwargs={"slug": quiz.slug}),
        "again": reverse("champion_page", kwargs={"slug": quiz.slug}) + f"?lang={a.language}&new=1",
        **_voice_ctx(quiz, a.language),
    })
    resp.delete_cookie("sq_next")
    return resp


def _voice_ctx(quiz, lang):
    from .voice import VOICE_LANGS, lines_for, quiz_has_voice
    if lang not in VOICE_LANGS:
        return {"voice_lines": {}, "has_voice": False}
    return {"voice_lines": lines_for(lang), "has_voice": quiz_has_voice(quiz, lang)}


@login_required
def champion_act(request, quiz_id):
    if request.method != "POST":
        return JsonResponse({"ok": False}, status=405)
    quiz = get_object_or_404(Quizzes, id=quiz_id, status=True)
    v = _views()
    act = request.POST.get("act", "")
    with transaction.atomic():
        a = (QuizAttempt.all_objects.select_for_update()
             .filter(kind=QuizAttempt.KIND_CHAMP, user=request.user, quiz=quiz, completed_at__isnull=True).first())
        if not a:
            return JsonResponse({"ok": False, "error": "no_game"}, status=409)
        if (timezone.now() - a.started_at).total_seconds() > BUDGET_SECONDS:
            _finish(a, "abandoned")
            return JsonResponse({"ok": True, "st": state(a)})
        ex = dict(a.extra)
        used = dict(ex.get("used", {}))
        qid = a.question_ids[ex["step"]]
        try:
            shown_qid = int(request.POST.get("qid", qid))
        except ValueError:
            shown_qid = -1
        if shown_qid != qid:                       # an old tab: just send the real state back
            return JsonResponse({"ok": True, "st": state(a)})
        out = {"ok": True}

        if act == "stop":
            _finish(a, "stop")

        elif act == "fifty" and not used.get("fifty"):
            used["fifty"] = qid
            ex.update(used=used, hide=v.fifty_hidden_positions(a, qid), hide_q=qid)

        elif act == "poll" and not used.get("poll"):
            rows = (QuestionResponse.objects.filter(question_id=qid).exclude(selected_option="")
                    .values("selected_option").annotate(n=Count("id")))
            counts = {int(r["selected_option"]): r["n"] for r in rows if str(r["selected_option"]).isdigit()}
            total = sum(counts.values())
            if total < POLL_MIN:
                out["poll_few"] = True
            else:
                order = v.option_order(a, qid)                     # authored -> shown position
                pct = [round(counts.get(n, 0) * 100 / total) for n in order]
                used["poll"] = qid
                ex.update(used=used, poll={"pct": pct, "n": total}, poll_q=qid)

        elif act == "swap" and not used.get("swap"):
            lvl = Questions.objects.filter(id=qid).values_list("difficulty", flat=True).first()
            reserve = dict(ex.get("reserve", {}))
            new_id = reserve.pop(lvl, None) or next(iter(reserve.values()), None)
            if new_id:
                reserve = {k: val for k, val in reserve.items() if val != new_id}
                ids = list(a.question_ids)
                ids[ex["step"]] = new_id
                a.question_ids = ids
                used["swap"] = qid
                ex.update(used=used, reserve=reserve, hide=[], poll=None)

        elif act == "answer":
            shown = request.POST.get("choice", "")
            if shown not in ("1", "2", "3", "4"):
                return JsonResponse({"ok": False, "error": "bad_choice"}, status=400)
            q = Questions.objects.get(id=qid)
            order = v.option_order(a, qid)
            sel = str(order[int(shown) - 1])
            ok = sel == str(q.correct_option)
            try:
                QuestionResponse.objects.create(
                    attempt=a, question=q, question_text_snapshot=q.text_for(a.language), selected_option=sel,
                    correct_option=str(q.correct_option), is_correct=ok,
                    explanation_snapshot=q.explanation_for(a.language), answered_at=timezone.now())
            except IntegrityError:
                pass
            out.update(isCorrect=ok, correct=order.index(int(q.correct_option)) + 1,
                       explanation=q.explanation_for(a.language))
            if ok:
                ex["step"] += 1
                ex.update(hide=[], poll=None)
                a.extra = ex
                a.save(update_fields=["extra", "question_ids"])
                if ex["step"] >= 12:
                    _finish(a, "won")
            else:
                a.extra = ex
                _finish(a, "wrong")
            out["st"] = state(a)
            return JsonResponse(out)

        if not a.completed_at:
            a.extra = ex
            a.save(update_fields=["extra", "question_ids"])
        out["st"] = state(a)
        return JsonResponse(out)


# ------------------------------------------------------------------ the Champion card (PNG)

def champion_card(request, token):
    try:
        aid = signing.loads(token, salt=CARD_SALT)
    except signing.BadSignature:
        raise Http404
    a = QuizAttempt.all_objects.filter(id=aid, kind=QuizAttempt.KIND_CHAMP, completed_at__isnull=False).select_related(
        "quiz", "user").first()
    if not a:
        raise Http404
    from PIL import Image, ImageDraw, ImageFont
    s = strings(a.language)
    F = os.path.join(settings.BASE_DIR, "quizzes/fonts")
    deva = a.language in ("hi", "mr")
    body = "NotoSansDevanagari-Regular.ttf"
    bold = "NotoSansDevanagari-Bold.ttf"
    if not deva:
        s = strings("en")                         # card text in English for scripts we have no font for
    def f(name, size):
        return ImageFont.truetype(os.path.join(F, name), size)
    W, H = 1200, 675
    im = Image.new("RGB", (W, H), "#13261b")
    d = ImageDraw.Draw(im)
    for y in range(H):
        k = y / H
        d.line([(0, y), (W, y)], fill=(int(19 + 16 * k), int(38 + 22 * k), int(27 + 12 * k)))
    d.rounded_rectangle([30, 30, W - 30, H - 30], radius=34, outline="#c9a227", width=5)
    step = a.score
    # ladder on the right
    for i in range(12):
        y0 = H - 80 - i * 44
        on = i < step
        d.rounded_rectangle([W - 330, y0, W - 70, y0 + 34], radius=10,
                            fill="#c9a227" if on else "#22392b", outline="#c9a227", width=2)
        d.text((W - 315, y0 + 3), f"{i + 1}", font=f("Cinzel-Bold.ttf", 24), fill="#13261b" if on else "#cfe3d4")
        d.text((W - 230, y0 + 3), f"{LADDER[i]:,}", font=f("Cinzel-Bold.ttf", 24), fill="#13261b" if on else "#cfe3d4")
    d.text((80, 70), "SAHYOG SETU", font=f("Cinzel-Bold.ttf", 40), fill="#f2c94c")
    d.text((80, 140), s["title"], font=f(bold, 64), fill="#ffffff")
    name = (a.user.name or a.user.first_name or "").strip()[:40]
    if name:
        d.text((80, 240), name, font=f(bold, 46), fill="#f6d77a")
    d.text((80, 320), s["reached"].format(s=step), font=f(body, 34), fill="#e8efe9")
    d.text((80, 375), s["you_got"].format(p=f"{(a.extra or {}).get('points', 0):,}"), font=f(bold, 40), fill="#ffffff")
    d.text((80, 450), a.quiz.title[:46], font=f(body, 30), fill="#cfe3d4")
    d.text((80, 500), a.completed_at.strftime("%d-%m-%Y"), font=f(body, 26), fill="#9fb8a6")
    d.text((80, H - 95), s["points_only"], font=f(body, 22), fill="#9fb8a6")
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    resp = HttpResponse(buf.getvalue(), content_type="image/png")
    if request.GET.get("dl") == "1":
        resp["Content-Disposition"] = f'attachment; filename="jaagruk-champion-{a.id}.png"'
    return resp

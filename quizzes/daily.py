"""2026-12-09 (user: Jaagruk Champion improvements #8): "Today's question" -- one question a day for everyone.

* Picked once per day (DailyQuestion) from easy/medium questions of live quizzes; not repeated within a year.
* No login needed. One answer per player per day: logged-in users by id, others by a random browser key (cookie
  sq_pk). No name, mobile or IP kept.
* After answering: right/wrong, explanation, how many got it right today, the player's streak of days, a link to
  play Jaagruk Champion on that quiz, and WhatsApp share.
"""
import hashlib
import random
import secrets
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import DailyAnswer, DailyQuestion, Questions, Quizzes

COOKIE = "sq_pk"

S = {
    "en": {"title": "Today's Champion Question", "sub": "One new question every day. Answer it and keep your streak going.",
           "answer": "Answer", "right": "Right answer!", "wrong": "Not right.", "answer_was": "The right answer:",
           "today": "{p}% of {n} people got it right today.", "streak": "Your streak: {d} days in a row",
           "streak1": "Your streak has started: day 1", "tomorrow": "Come back tomorrow for a new question.",
           "play": "Play Jaagruk Champion on this topic", "share": "Share on WhatsApp", "from": "From the quiz:",
           "share_text": "Today's question on Sahyog Setu. Can you answer it?", "none": "There is no question today. Please come back tomorrow.",
           "error": "Something went wrong. Please try again.", "sure": "Choose one answer."},
    "hi": {"title": "आज का चैंपियन सवाल", "sub": "हर दिन एक नया सवाल। जवाब दें और अपनी लगातार जीत बनाए रखें।",
           "answer": "जवाब दें", "right": "सही जवाब!", "wrong": "सही नहीं।", "answer_was": "सही जवाब:",
           "today": "आज {n} में से {p}% लोगों ने सही जवाब दिया।", "streak": "आप लगातार {d} दिन से खेल रहे हैं",
           "streak1": "आपकी शुरुआत हो गई: पहला दिन", "tomorrow": "कल नए सवाल के लिए फिर आइए।",
           "play": "इस विषय पर जागरूक चैंपियन खेलें", "share": "WhatsApp पर भेजें", "from": "क्विज़:",
           "share_text": "सहयोग सेतु पर आज का सवाल। क्या आप जवाब दे सकते हैं?", "none": "आज कोई सवाल नहीं है। कृपया कल आइए।",
           "error": "कुछ गड़बड़ हुई। फिर से कोशिश करें।", "sure": "एक जवाब चुनें।"},
    "ta": {"title": "இன்றைய சாம்பியன் கேள்வி", "sub": "ஒவ்வொரு நாளும் ஒரு புதிய கேள்வி. பதிலளித்து உங்கள் தொடர் நாட்களைத் தொடருங்கள்.",
           "answer": "பதிலளி", "right": "சரியான பதில்!", "wrong": "சரியில்லை.", "answer_was": "சரியான பதில்:",
           "today": "இன்று {n} பேரில் {p}% சரியாகப் பதிலளித்தனர்.", "streak": "தொடர்ந்து {d} நாட்கள்",
           "streak1": "உங்கள் தொடர் தொடங்கியது: நாள் 1", "tomorrow": "புதிய கேள்விக்கு நாளை மீண்டும் வாருங்கள்.",
           "play": "இந்தத் தலைப்பில் விழிப்புணர்வு சாம்பியன் விளையாடு", "share": "WhatsApp-ல் பகிர்", "from": "வினாடி வினா:",
           "share_text": "சஹயோக் சேதுவில் இன்றைய கேள்வி. உங்களால் பதிலளிக்க முடியுமா?", "none": "இன்று கேள்வி இல்லை. நாளை வாருங்கள்.",
           "error": "ஏதோ தவறு நடந்தது. மீண்டும் முயலவும்.", "sure": "ஒரு பதிலைத் தேர்ந்தெடுக்கவும்."},
    "te": {"title": "నేటి ఛాంపియన్ ప్రశ్న", "sub": "ప్రతిరోజూ ఒక కొత్త ప్రశ్న. జవాబు ఇచ్చి మీ వరుస రోజులను కొనసాగించండి.",
           "answer": "జవాబు ఇవ్వండి", "right": "సరైన జవాబు!", "wrong": "సరైనది కాదు.", "answer_was": "సరైన జవాబు:",
           "today": "ఈరోజు {n} మందిలో {p}% సరైన జవాబు ఇచ్చారు.", "streak": "వరుసగా {d} రోజులు",
           "streak1": "మీ వరుస మొదలైంది: 1వ రోజు", "tomorrow": "కొత్త ప్రశ్న కోసం రేపు మళ్ళీ రండి.",
           "play": "ఈ అంశంపై జాగృత ఛాంపియన్ ఆడండి", "share": "WhatsAppలో పంపండి", "from": "క్విజ్:",
           "share_text": "సహయోగ్ సేతులో నేటి ప్రశ్న. మీరు జవాబు ఇవ్వగలరా?", "none": "ఈరోజు ప్రశ్న లేదు. రేపు రండి.",
           "error": "ఏదో పొరపాటు జరిగింది. మళ్ళీ ప్రయత్నించండి.", "sure": "ఒక జవాబు ఎంచుకోండి."},
    "gu": {"title": "આજનો ચેમ્પિયન પ્રશ્ન", "sub": "દરરોજ એક નવો પ્રશ્ન. જવાબ આપો અને તમારા સતત દિવસો ચાલુ રાખો.",
           "answer": "જવાબ આપો", "right": "સાચો જવાબ!", "wrong": "સાચો નથી.", "answer_was": "સાચો જવાબ:",
           "today": "આજે {n}માંથી {p}% લોકોએ સાચો જવાબ આપ્યો.", "streak": "સતત {d} દિવસ",
           "streak1": "તમારી શરૂઆત થઈ: પહેલો દિવસ", "tomorrow": "નવા પ્રશ્ન માટે કાલે ફરી આવો.",
           "play": "આ વિષય પર જાગૃત ચેમ્પિયન રમો", "share": "WhatsApp પર મોકલો", "from": "ક્વિઝ:",
           "share_text": "સહયોગ સેતુ પર આજનો પ્રશ્ન. શું તમે જવાબ આપી શકો?", "none": "આજે કોઈ પ્રશ્ન નથી. કાલે આવો.",
           "error": "કંઈક ખોટું થયું. ફરી પ્રયાસ કરો.", "sure": "એક જવાબ પસંદ કરો."},
    "mr": {"title": "आजचा चॅम्पियन प्रश्न", "sub": "दररोज एक नवीन प्रश्न. उत्तर द्या आणि तुमचे सलग दिवस चालू ठेवा.",
           "answer": "उत्तर द्या", "right": "बरोबर उत्तर!", "wrong": "बरोबर नाही.", "answer_was": "बरोबर उत्तर:",
           "today": "आज {n} पैकी {p}% लोकांनी बरोबर उत्तर दिले.", "streak": "सलग {d} दिवस",
           "streak1": "तुमची सुरुवात झाली: पहिला दिवस", "tomorrow": "नवीन प्रश्नासाठी उद्या पुन्हा या.",
           "play": "या विषयावर जागरूक चॅम्पियन खेळा", "share": "WhatsApp वर पाठवा", "from": "क्विझ:",
           "share_text": "सहयोग सेतूवर आजचा प्रश्न. तुम्ही उत्तर देऊ शकता का?", "none": "आज प्रश्न नाही. उद्या या.",
           "error": "काहीतरी चुकले. पुन्हा प्रयत्न करा.", "sure": "एक उत्तर निवडा."},
}


def strings(lang):
    return dict(S["en"], **S.get(lang, {}))


def today_question(day=None):
    day = day or timezone.localdate()
    dq = DailyQuestion.objects.filter(day=day).select_related("question__quiz").first()
    if dq:
        return dq.question
    live = [q.id for q in Quizzes.objects.filter(status=True) if q.is_live]
    recent = DailyQuestion.objects.filter(day__gte=day - timedelta(days=365)).values_list("question_id", flat=True)
    # 2026-12-09: Champion's real-life questions first (user: "real life example se jude ho")
    base = Questions.all_objects.filter(quiz_id__in=live, difficulty__in=("easy", "medium")).exclude(id__in=list(recent))
    pool = sorted(base.filter(champ_only=True).values_list("id", flat=True)) or sorted(base.values_list("id", flat=True))
    if not pool:
        pool = sorted(Questions.all_objects.filter(quiz_id__in=live).values_list("id", flat=True))
    if not pool:
        return None
    rng = random.Random(int(hashlib.sha256(day.isoformat().encode()).hexdigest()[:12], 16))
    try:
        with transaction.atomic():
            DailyQuestion.objects.create(day=day, question_id=rng.choice(pool))
    except IntegrityError:
        pass
    return DailyQuestion.objects.select_related("question__quiz").get(day=day).question


def _order(q, day):
    """Shown order of the 4 options for the day (same for everyone that day)."""
    order = [1, 2, 3, 4]
    random.Random(f"{day.isoformat()}-{q.id}").shuffle(order)
    return order


def _player(request):
    if request.user.is_authenticated:
        return f"u{request.user.id}", None
    pk = request.COOKIES.get(COOKIE, "")
    if not (pk.isalnum() and 20 <= len(pk) <= 36):
        pk = secrets.token_hex(12)
        return pk, pk
    return pk, None


def _streak(player, day):
    days = set(DailyAnswer.objects.filter(player=player, day__gte=day - timedelta(days=400)).values_list("day", flat=True))
    n, d = 0, day
    while d in days:
        n += 1
        d -= timedelta(days=1)
    return n


def _result(q, day, lang, ans, player):
    order = _order(q, day)
    total = DailyAnswer.objects.filter(day=day).count()
    right = DailyAnswer.objects.filter(day=day, is_correct=True).count()
    return {"ok": True, "isCorrect": ans.is_correct, "chosen": order.index(ans.choice) + 1,
            "correct": order.index(int(q.correct_option)) + 1, "explanation": q.explanation_for(lang),
            "pct": round(right * 100 / total) if total else 0, "n": total, "streak": _streak(player, day)}


def _lang(request, q):
    from .views import available_languages_for, clean_language
    lang = clean_language(request.GET.get("lang") or request.POST.get("lang") or request.COOKIES.get("ss_lang") or "en")
    if lang != "en" and lang not in available_languages_for(q.quiz)[1]:
        lang = "en"
    return lang


def daily_page(request):
    day = timezone.localdate()
    q = today_question(day)
    lang = _lang(request, q) if q else "en"
    s = strings(lang)
    ctx = {"s": s, "lang": lang, "q": None}
    player, new_key = _player(request)
    if q:
        opts = dict(q.options_for(lang))
        ctx.update(q=q, text=q.text_for(lang), options=[opts[n] for n in _order(q, day)],
                   champ=f"/quiz/{q.quiz.slug}/champion/?lang={lang}")
        ans = DailyAnswer.objects.filter(day=day, player=player).first()
        ctx["done"] = _result(q, day, lang, ans, player) if ans else None
    resp = render(request, "custom_admin/quizzes/daily.html", ctx)
    if new_key:
        resp.set_cookie(COOKIE, new_key, max_age=400 * 86400, samesite="Lax", secure=True, httponly=True)
    return resp


@require_POST
def daily_answer(request):
    day = timezone.localdate()
    q = today_question(day)
    if not q:
        return JsonResponse({"ok": False}, status=404)
    try:
        shown = int(request.POST.get("choice"))
        assert int(request.POST.get("qid")) == q.id and 1 <= shown <= 4
    except (TypeError, ValueError, AssertionError):
        return JsonResponse({"ok": False, "error": "bad"}, status=400)
    lang = _lang(request, q)
    player, new_key = _player(request)
    sel = _order(q, day)[shown - 1]
    try:
        with transaction.atomic():
            ans = DailyAnswer.objects.create(day=day, question=q, player=player,
                                             user=request.user if request.user.is_authenticated else None,
                                             choice=sel, is_correct=sel == int(q.correct_option), language=lang)
    except IntegrityError:
        ans = DailyAnswer.objects.get(day=day, player=player)     # already answered today: show that answer
    resp = JsonResponse(_result(q, day, lang, ans, player))
    if new_key:
        resp.set_cookie(COOKIE, new_key, max_age=400 * 86400, samesite="Lax", secure=True, httponly=True)
    return resp

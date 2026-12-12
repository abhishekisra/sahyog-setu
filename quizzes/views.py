import csv
import html
import re
import logging
import random
from collections import Counter
import urllib.parse
from datetime import date, timedelta
import difflib
from io import BytesIO

from django.db import transaction, IntegrityError
from django.http import HttpResponse, StreamingHttpResponse, JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.views import View
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth import authenticate, login as auth_login, logout
from django.contrib.admin.views.decorators import staff_member_required
from django.utils.decorators import method_decorator
from django.utils import timezone
from django.utils.html import strip_tags

from .prepost import pre_post_summary
from .cert_v2 import certificate_context, render_certificate_jpeg, render_certificate_pdf, render_story_jpeg
from django.utils.text import Truncator
from django.core.paginator import Paginator
from django.db.models import Avg, Count, F, Max, Q
from django.db.models.functions import TruncDate
from django.core.exceptions import ValidationError
from accounts.models import User
from .certificates import generate_certificate_id
from .cert_image import render_certificate_image, render_certificate_story_image
from .cert_v2 import proper_name
from .imaging import validate_image_upload, validate_certificate_background, validate_banner_image
from .models import Questions, Quizzes, QuizAttempt, QuestionResponse, Language, QuizTranslation, QuestionTranslation, Training
from .question_import import SAMPLE_ROWS, normalize_correct_option, parse_upload, validate_rows
from .ai_generate import AIGenerationError, MAX_QUESTIONS_PER_BATCH, generate_questions, generate_explanation

logger = logging.getLogger("django.request")

# Every quiz now runs a fixed 35s-per-question timer (forward-only, no
# going back) instead of quiz.quiz_time as an overall countdown -- that
# field was a longstanding source of bad data (admins had no unit hint on
# the entry field, so values like 1500 ended up meaning 1500 *minutes*).
# +5s/question is network/render slack for the server-side safety check
# below; the client-side 35s countdown is what actually paces the user.
PER_QUESTION_SECONDS = 45   # 2026-12-11 (user: "timer mein thora extra time"): 35 -> 45 s
PER_QUESTION_SERVER_BUDGET = 50
# 2026-12-08 (user "sab karo"): short round size, and the server budget per question when there is no timer
SHORT_QUIZ_QUESTIONS = 10
UNTIMED_SERVER_BUDGET = 900


def attempt_budget(attempt):
    """Whole-attempt server time budget in seconds (timed: 40 s/question; relaxed/no-timer: 15 min/question)."""
    per = UNTIMED_SERVER_BUDGET if getattr(attempt, "untimed", False) else PER_QUESTION_SERVER_BUDGET
    # + 2 minutes (2026-12-09): the first question's clock now waits for the read-aloud offer to be answered
    return (len(attempt.question_ids or []) or 1) * per + 120


def attempt_kind_from(request):
    """Which kind of live attempt a request is about: ?mode=pre / ?mode=short, else the real quiz."""
    m = request.GET.get("mode")
    return {"pre": QuizAttempt.KIND_PRE, "short": QuizAttempt.KIND_SHORT}.get(m, QuizAttempt.KIND_MAIN)


def play_options(request):
    """(short, untimed) chosen on the landing page: ?len=short / ?pace=relaxed, else the sq_play cookie the landing
    page sets (needed because the no-login path goes through quiz_go, which drops extra query params)."""
    ck = (request.COOKIES.get("sq_play") or "").split("-")
    ln = request.GET.get("len") or (ck[0] if ck else "")
    pace = request.GET.get("pace") or (ck[1] if len(ck) > 1 else "")
    return ln == "short", pace == "relaxed"


FOCUS_CHOICES = ("easy", "medium", "hard", "practical")


def play_focus(request):
    """2026-12-09: 'practise only one level' for the short round: ?focus=hard / practical, or the 3rd part of sq_play."""
    ck = (request.COOKIES.get("sq_play") or "").split("-")
    f = request.GET.get("focus") or (ck[2] if len(ck) > 2 else "")
    return f if f in FOCUS_CHOICES else ""


def focus_filter(bank, focus):
    """bank rows (id, difficulty, practical) of one level, or all of them when no focus."""
    if focus == "practical":
        return [b for b in bank if b[2]]
    if focus in ("easy", "medium", "hard"):
        return [b for b in bank if b[1] == focus]
    return bank

# Each question is worth a flat 10 marks -- attempt.score/total_questions
# stay as raw correct-answer COUNTS everywhere internally (percentage,
# pass_threshold, leaderboard ordering, analytics, the CSV export column)
# so none of that math or any existing report changes meaning; this is
# purely the multiplier used wherever a participant-facing mark total is
# displayed.
MARKS_PER_QUESTION = 10



class QuizzesView(View):

    def get(self, request):
        if request.user.is_authenticated:
            quizzes = (
                Quizzes.objects.all()
                .order_by("-id")
                .annotate(
                    question_count=Count("questions", distinct=True),
                    attempt_count=Count("attempts", distinct=True),
                )
            )
            stats = {
                "total": len(quizzes),
                "active": sum(1 for q in quizzes if q.status),
                "questions": sum(q.question_count for q in quizzes),
                "attempts": sum(q.attempt_count for q in quizzes),
            }
            return render(request, "custom_admin/quizzes/quizzes.html", {"quizzes": quizzes, "stats": stats})

        else:
            messages.error(request, "You have to login first.")
            return redirect("adminLogin")



class QuizView(View):

    def get(self, request):
        if request.user.is_authenticated:
            return render(request, "custom_admin/quizzes/add-quiz.html")
        else:
            messages.error(request, "You have to login first.")
            return redirect("adminLogin")

    def post(self, request):
        if not request.user.is_authenticated:
            messages.error(request, "You have to login first.")
            return redirect("adminLogin")

        # Upload validation (Part H) -- max 1MB, png/jpg/jpeg/webp only,
        # min 200px long edge. Runs BEFORE the quiz is created, so a bad
        # image never reaches Quizzes.save()'s normalize() step at all.
        # "image" (banner) deliberately excluded here -- it has its own,
        # more permissive validate_banner_image() check below (2MB, 16:10
        # ratio required), which would conflict with this 1MB logo/signature cap.
        for field_name in ("logo_1", "logo_2", "authority1_sign_image", "authority2_sign_image"):
            f = request.FILES.get(field_name)
            if f:
                try:
                    validate_image_upload(f)
                except ValidationError as e:
                    messages.error(request, e.message)
                    return render(request, "custom_admin/quizzes/add-quiz.html")

        # Certificate background validation (Part J) -- different rules
        # (aspect ratio, bigger size cap) since it's a full-page backdrop,
        # not a logo. Low resolution is a warning, not a hard reject.
        bg_file = request.FILES.get("certificate_background")
        if bg_file:
            try:
                warning = validate_certificate_background(bg_file)
                if warning:
                    messages.warning(request, warning)
            except ValidationError as e:
                messages.error(request, e.message)
                return render(request, "custom_admin/quizzes/add-quiz.html")

        # Banner aspect-ratio validation -- 16:10, hard reject (wrong ratio
        # means the listing card will crop it wrong, not just "look blurry").
        banner_file = request.FILES.get("image")
        if banner_file:
            try:
                validate_banner_image(banner_file)
            except ValidationError as e:
                messages.error(request, e.message)
                return render(request, "custom_admin/quizzes/add-quiz.html")

        try:
            # ====================== # CREATE QUIZ # ======================
            quiz = Quizzes.objects.create( title = request.POST.get("title"),
                                    description = request.POST.get("description"),
                                    certificate_text = request.POST.get("certificate_text"),
                                    image = request.FILES.get("image"),
                                    logo_1 = request.FILES.get("logo_1"),
                                    logo_2 = request.FILES.get("logo_2"),
                                    authority1_name = request.POST.get("authority1_name"),
                                    authority1_designation = request.POST.get("authority1_designation"),
                                    authority1_sign_image = request.FILES.get("authority1_sign_image"),
                                    authority2_name = request.POST.get("authority2_name") or "",
                                    authority2_designation = request.POST.get("authority2_designation") or "",
                                    authority2_sign_image = request.FILES.get("authority2_sign_image"),
                                    quiz_time = request.POST.get("quiz_time"),
                                    certificate_background = request.FILES.get("certificate_background"),
                                    name_top_pct = request.POST.get("name_top_pct") or 42.0,
                                    score_top_pct = request.POST.get("score_top_pct") or 64.0,
                                    certificate_enabled = request.POST.get("certificate_enabled", "1") == "1",
                                    programme = request.POST.get("programme") if request.POST.get("programme") in dict(Quizzes.PROGRAMME_CHOICES) else "",
                                    certificate_accent_color = request.POST.get("certificate_accent_color") or "#C8A951",
                                    certificate_name_color = request.POST.get("certificate_name_color") or "#1B4332",
                                    certificate_paper_color = request.POST.get("certificate_paper_color") or "#FAF8EF",
                                    certificate_pattern = request.POST.get("certificate_pattern") or "classic",
                                    certificate_border_style = request.POST.get("certificate_border_style") or "triple",
                                    certificate_title_color = request.POST.get("certificate_title_color") or "#111111",
                                    certificate_corners_enabled = request.POST.get("certificate_corners_enabled", "1") == "1",
                                    certificate_name_font = request.POST.get("certificate_name_font") or "script",
                                    logo1_x_pct = request.POST.get("logo1_x_pct") or 14.0,
                                    logo1_y_pct = request.POST.get("logo1_y_pct") or 11.0,
                                    logo2_x_pct = request.POST.get("logo2_x_pct") or 86.0,
                                    logo2_y_pct = request.POST.get("logo2_y_pct") or 11.0,
                                    status = request.POST.get("status") == "1" )
                                    
            # ====================== # GET QUESTIONS DATA # ======================
            questions = request.POST.getlist("question[]")
            option_1 = request.POST.getlist("option_1[]")
            option_2 = request.POST.getlist("option_2[]")
            option_3 = request.POST.getlist("option_3[]")
            option_4 = request.POST.getlist("option_4[]")
            correct_option = request.POST.getlist("correct_option[]")
            explanation = request.POST.getlist("explanation[]")
            levels = request.POST.getlist("difficulty[]")
            practicals = request.POST.getlist("practical[]")
            # ====================== # SAVE QUESTIONS # ======================
            question_list = []
            for i in range(len(questions)):
                if not questions[i].strip():
                    continue
                question_list.append(Questions(
                    quiz = quiz, question = questions[i], option_1 = option_1[i], option_2 = option_2[i],
                    option_3 = option_3[i], option_4 = option_4[i], correct_option = int(correct_option[i]),
                    explanation = explanation[i].strip() if i < len(explanation) else "",
                    difficulty = levels[i] if i < len(levels) and levels[i] in ("easy", "medium", "hard") else "medium",
                    practical = i < len(practicals) and practicals[i] == "1",
                ) )
            Questions.objects.bulk_create(question_list)
            messages.success(request, "Quiz created successfully")
            if not question_list:
                # No questions typed manually -- straight to bulk import
                # instead of the list, so an admin who plans to upload a
                # CSV/XLSX of questions doesn't have to go find the quiz
                # again first.
                messages.info(request, "Now bulk-import questions, or add them one by one below.")
                return redirect("adminImportQuestions", id=quiz.id)
            return redirect("adminQuizzes")
        except Exception as e: 
            print("Quiz Create Error:", e) 
            messages.error(request, "Something went wrong.") 
            return redirect("adminQuizzes")
            

    
def question_image_ok(up):
    """JPG/PNG/WebP picture up to 2 MB that Pillow can really open."""
    if up.size > 2 * 1024 * 1024 or not up.name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
        return False
    try:
        from PIL import Image
        Image.open(up).verify()
        up.seek(0)
        return True
    except Exception:
        return False


class EditQuizView(View):

    def get(self, request, id):

        if not request.user.is_authenticated:
            messages.error(request,"Login required")
            return redirect("adminLogin")

        quiz = Quizzes.objects.get(id=id)

        # Editing questions deletes+recreates the whole set (see post()
        # below) -- anyone mid-attempt right now would silently hold dead
        # question IDs. Not blocked, just surfaced, so the admin can choose
        # to wait.
        live_attempt_count = QuizAttempt.objects.filter(
            quiz=quiz, completed_at__isnull=True, is_demo=False
        ).count()

        # Same strip_tags+unescape treatment as the public listing's
        # short_desc (see quiz_list below) -- the raw description is rich
        # HTML (<p>/<ul>/<strong>...), and this preview card is plain text,
        # so rendering it unstripped just dumps literal tags on the admin.
        preview_desc = html.unescape(strip_tags(quiz.description or ""))
        preview_desc = Truncator(preview_desc.strip()).chars(100)

        # Warns the admin below (see edit-quiz.html) that saving this form
        # deletes+recreates every Questions row, which cascades onto
        # QuestionTranslation too -- surfaced here for the same reason as
        # live_attempt_count above.
        translated_lang_count = (
            QuestionTranslation.objects.filter(question__quiz=quiz)
            .exclude(question_text="")
            .values("language_id")
            .distinct()
            .count()
        )

        # Quick performance snapshot for the admin, right on the edit page --
        # completed_at__isnull=False so in-progress attempts (score still 0)
        # don't drag the average down; is_demo=False so admin/staff test runs
        # don't pollute a real quiz's numbers.
        completed_attempts = QuizAttempt.objects.filter(
            quiz=quiz, completed_at__isnull=False, is_demo=False
        )
        stats_total = completed_attempts.count()
        stats_passed = completed_attempts.filter(passed=True).count()
        stats_avg_pct = completed_attempts.aggregate(avg=Avg("percentage"))["avg"] or 0

        return render(request, "custom_admin/quizzes/edit-quiz.html", {
            "quiz": quiz,
            "live_attempt_count": live_attempt_count,
            "preview_desc": preview_desc,
            "translated_lang_count": translated_lang_count,
            "stats_total": stats_total,
            "stats_passed": stats_passed,
            "stats_pass_rate": round((stats_passed / stats_total * 100), 1) if stats_total else 0,
            "stats_avg_pct": round(stats_avg_pct, 1),
        })


    def post(self, request, id):

        # Upload validation (Part H) -- same rule as QuizView.post: reject
        # before anything is touched, so a bad image can't half-save.
        # "image" (banner) excluded -- see QuizView.post for why.
        for field_name in ("logo_1", "logo_2", "authority1_sign_image", "authority2_sign_image"):
            f = request.FILES.get(field_name)
            if f:
                try:
                    validate_image_upload(f)
                except ValidationError as e:
                    messages.error(request, e.message)
                    quiz = get_object_or_404(Quizzes, id=id)
                    return render(request, "custom_admin/quizzes/edit-quiz.html", {"quiz": quiz})

        # Certificate background validation (Part J)
        bg_file = request.FILES.get("certificate_background")
        if bg_file:
            try:
                warning = validate_certificate_background(bg_file)
                if warning:
                    messages.warning(request, warning)
            except ValidationError as e:
                messages.error(request, e.message)
                quiz = get_object_or_404(Quizzes, id=id)
                return render(request, "custom_admin/quizzes/edit-quiz.html", {"quiz": quiz})

        # Banner aspect-ratio validation (same rule as QuizView.post)
        banner_file = request.FILES.get("image")
        if banner_file:
            try:
                validate_banner_image(banner_file)
            except ValidationError as e:
                messages.error(request, e.message)
                quiz = get_object_or_404(Quizzes, id=id)
                return render(request, "custom_admin/quizzes/edit-quiz.html", {"quiz": quiz})

        try:
            with transaction.atomic():
                quiz = Quizzes.objects.get(id=id)

                # Update quiz
                quiz.title = request.POST.get("title")
                quiz.description = request.POST.get("description")
                quiz.certificate_text = request.POST.get("certificate_text")
                quiz.certificate_enabled = request.POST.get("certificate_enabled", "1") == "1"
                quiz.pretest_enabled = request.POST.get("pretest_enabled", "0") == "1"
                quiz.group_enabled = request.POST.get("group_enabled", "1" if quiz.group_enabled else "0") == "1"
                if request.POST.get("programme") in dict(Quizzes.PROGRAMME_CHOICES):
                    quiz.programme = request.POST.get("programme")
                quiz.status = request.POST.get("status")
                quiz.quiz_time = request.POST.get("quiz_time")
                quiz.name_top_pct = request.POST.get("name_top_pct") or quiz.name_top_pct
                quiz.score_top_pct = request.POST.get("score_top_pct") or quiz.score_top_pct
                quiz.certificate_accent_color = request.POST.get("certificate_accent_color") or quiz.certificate_accent_color
                quiz.certificate_name_color = request.POST.get("certificate_name_color") or quiz.certificate_name_color
                quiz.certificate_paper_color = request.POST.get("certificate_paper_color") or quiz.certificate_paper_color
                quiz.certificate_pattern = request.POST.get("certificate_pattern") or quiz.certificate_pattern
                quiz.certificate_border_style = request.POST.get("certificate_border_style") or quiz.certificate_border_style
                quiz.certificate_title_color = request.POST.get("certificate_title_color") or quiz.certificate_title_color
                quiz.certificate_corners_enabled = request.POST.get("certificate_corners_enabled", "1") == "1"
                quiz.certificate_name_font = request.POST.get("certificate_name_font") or quiz.certificate_name_font
                quiz.logo1_x_pct = request.POST.get("logo1_x_pct") or quiz.logo1_x_pct
                quiz.logo1_y_pct = request.POST.get("logo1_y_pct") or quiz.logo1_y_pct
                quiz.logo2_x_pct = request.POST.get("logo2_x_pct") or quiz.logo2_x_pct
                quiz.logo2_y_pct = request.POST.get("logo2_y_pct") or quiz.logo2_y_pct
                # Signatory names/designations (the edit form always showed them
                # but never saved them before 2026-11-06). Authority 1 is printed
                # on the certificate, so a blank box keeps the old value;
                # Authority 2 is optional (not printed) and may be cleared.
                # A field missing from the POST is left untouched.
                for field, keep_if_blank in (("authority1_name", True), ("authority1_designation", True),
                                             ("authority2_name", False), ("authority2_designation", False)):
                    value = request.POST.get(field)
                    if value is None:
                        continue
                    value = value.strip()
                    if value or not keep_if_blank:
                        setattr(quiz, field, value)
                if request.FILES.get("image"):
                    quiz.image = request.FILES.get("image")
                if request.FILES.get("logo_1"):
                    quiz.logo_1 = request.FILES.get("logo_1")
                if request.FILES.get("logo_2"):
                    quiz.logo_2 = request.FILES.get("logo_2")
                if request.FILES.get("authority1_sign_image"):
                    quiz.authority1_sign_image = request.FILES.get("authority1_sign_image")
                if request.FILES.get("authority2_sign_image"):
                    quiz.authority2_sign_image = request.FILES.get("authority2_sign_image")
                if request.FILES.get("certificate_background"):
                    quiz.certificate_background = request.FILES.get("certificate_background")
                quiz.save()

                # Update existing questions IN PLACE (matched by the hidden
                # question_id[] each row carries -- see edit-quiz.html) instead
                # of deleting and recreating every row on every save. The old
                # delete-all-then-recreate approach always assigned fresh PKs,
                # which cascade-deleted every QuestionTranslation for the whole
                # quiz on ANY save, even one that didn't touch a single
                # question -- exactly what wiped every quiz's Hindi
                # translations the first time this form became submittable.
                question_ids = request.POST.getlist("question_id[]")
                questions = request.POST.getlist("question[]")
                option_1 = request.POST.getlist("option_1[]")
                option_2 = request.POST.getlist("option_2[]")
                option_3 = request.POST.getlist("option_3[]")
                option_4 = request.POST.getlist("option_4[]")
                correct_option = request.POST.getlist("correct_option[]")
                explanation = request.POST.getlist("explanation[]")
                # 2026-12-04: topic per question (for topic-wise analysis). Only applied when the form
                # sent the field, so an old open tab without it never wipes saved topics.
                topics = request.POST.getlist("topic[]")
                has_topics = len(topics) == len(questions)
                # 2026-12-09: level + practical per question (same "only if sent" rule)
                levels = request.POST.getlist("difficulty[]")
                has_levels = len(levels) == len(questions)
                practicals = request.POST.getlist("practical[]")
                has_practicals = len(practicals) == len(questions)
                def _lvl(i):
                    v = levels[i].strip() if has_levels else ""
                    return v if v in ("easy", "medium", "hard") else "medium"

                kept_ids = []
                for i in range(len(questions)):

                    if not questions[i].strip():   # skip empty
                        continue

                    raw_qid = question_ids[i].strip() if i < len(question_ids) else ""
                    existing = Questions.objects.filter(id=raw_qid, quiz=quiz).first() if raw_qid.isdigit() else None
                    exp_text = explanation[i].strip() if i < len(explanation) else ""

                    if existing:
                        existing.question = questions[i]
                        existing.option_1 = option_1[i]
                        existing.option_2 = option_2[i]
                        existing.option_3 = option_3[i]
                        existing.option_4 = option_4[i]
                        existing.correct_option = int(correct_option[i])
                        existing.explanation = exp_text
                        if has_topics:
                            existing.topic = topics[i].strip()[:80]
                        if has_levels:
                            existing.difficulty = _lvl(i)
                        if has_practicals:
                            existing.practical = practicals[i] == "1"
                        existing.save()
                        kept_ids.append(existing.id)
                    else:
                        new_q = Questions.objects.create(
                            quiz=quiz,
                            question=questions[i],
                            option_1=option_1[i],
                            option_2=option_2[i],
                            option_3=option_3[i],
                            option_4=option_4[i],
                            correct_option=int(correct_option[i]),
                            explanation=exp_text,
                            topic=topics[i].strip()[:80] if has_topics else "",
                            difficulty=_lvl(i),
                            practical=has_practicals and practicals[i] == "1",
                        )
                        kept_ids.append(new_q.id)

                # Only a question actually removed by the admin (trash icon,
                # so it's missing from kept_ids) should cascade-delete its
                # translations -- that's the only case where that's correct.
                Questions.objects.filter(quiz=quiz).exclude(id__in=kept_ids).delete()

                # 2026-12-09: optional picture per saved question (file input qimg_<id>, remove tick qimg_clear_<id>)
                bad_images = 0
                for qobj in Questions.objects.filter(quiz=quiz, id__in=kept_ids):
                    up = request.FILES.get(f"qimg_{qobj.id}")
                    if up:
                        if question_image_ok(up):
                            qobj.image = up
                            qobj.save(update_fields=["image"])
                        else:
                            bad_images += 1
                    elif request.POST.get(f"qimg_clear_{qobj.id}") and qobj.image:
                        qobj.image = None
                        qobj.save(update_fields=["image"])
                if bad_images:
                    messages.warning(request, f"{bad_images} picture(s) not saved: use a JPG, PNG or WebP photo up to 2 MB.")

            messages.success(request, "Quiz updated successfully")

            return redirect("adminQuizzes")

        except Exception as e:
            # transaction.atomic() above means a failure anywhere in this
            # block (bad file, bad question row, etc.) rolls back the WHOLE
            # update -- so this never leaves the quiz half-saved (new logo
            # persisted but questions gone) while telling the admin it failed.
            logger.error("EditQuizView save failed for quiz id=%s: %s", id, e, exc_info=True)
            messages.error(request, f"Update failed: {e}")
            quiz = get_object_or_404(Quizzes, id=id)
            return render(request, "custom_admin/quizzes/edit-quiz.html", {"quiz": quiz})



class QuizTranslationsView(View):
    """Picker page: one row per active Language, showing how many of this
    quiz's questions (plus the title itself) already have a translation, and
    a link into EditTranslationView for that language. No translator name is
    ever recorded or shown anywhere in this flow (by design -- see
    EditTranslationView)."""

    def get(self, request, id):
        if not request.user.is_authenticated:
            messages.error(request, "You have to login first.")
            return redirect("adminLogin")

        quiz = get_object_or_404(Quizzes, id=id)
        question_count = quiz.questions.count()

        translated_counts = dict(
            QuestionTranslation.objects.filter(question__quiz=quiz)
            .exclude(question_text="")
            .values_list("language_id")
            .annotate(c=Count("id"))
        )
        titled_langs = set(
            QuizTranslation.objects.filter(quiz=quiz)
            .exclude(title="")
            .values_list("language_id", flat=True)
        )

        languages = list(Language.objects.filter(is_active=True))
        for lang in languages:
            lang.translated_count = translated_counts.get(lang.code, 0)
            lang.has_title = lang.code in titled_langs
            lang.is_done = question_count > 0 and lang.translated_count == question_count and lang.has_title

        return render(request, "custom_admin/quizzes/quiz_translations.html", {
            "quiz": quiz,
            "languages": languages,
            "question_count": question_count,
        })


class EditTranslationView(View):
    """Add/edit the translation of one quiz (title/description + every
    question's text/options/explanation) into one language. English itself
    is never edited here -- it's shown read-only alongside each field purely
    as a reference for whoever is translating, and is stored as the base
    Quizzes/Questions row, not a translation row. Leaving every field for a
    question blank removes any existing translation for it instead of
    saving an empty row, so a half-started translation never masquerades as
    a finished one in QuizTranslationsView's progress count."""

    def get(self, request, id, lang):
        if not request.user.is_authenticated:
            messages.error(request, "You have to login first.")
            return redirect("adminLogin")

        quiz = get_object_or_404(Quizzes, id=id)
        language = get_object_or_404(Language, code=lang, is_active=True)
        quiz_translation = QuizTranslation.objects.filter(quiz=quiz, language=language).first()

        existing = {
            t.question_id: t
            for t in QuestionTranslation.objects.filter(question__quiz=quiz, language=language)
        }
        rows = [(q, existing.get(q.id)) for q in quiz.questions.all().order_by("id")]

        return render(request, "custom_admin/quizzes/edit_translation.html", {
            "quiz": quiz,
            "language": language,
            "quiz_translation": quiz_translation,
            "rows": rows,
        })

    def post(self, request, id, lang):
        if not request.user.is_authenticated:
            messages.error(request, "You have to login first.")
            return redirect("adminLogin")

        quiz = get_object_or_404(Quizzes, id=id)
        language = get_object_or_404(Language, code=lang, is_active=True)

        try:
            with transaction.atomic():
                title = (request.POST.get("title") or "").strip()
                description = (request.POST.get("description") or "").strip()
                if title or description:
                    QuizTranslation.objects.update_or_create(
                        quiz=quiz, language=language,
                        defaults={"title": title, "description": description},
                    )
                else:
                    QuizTranslation.objects.filter(quiz=quiz, language=language).delete()

                for q in quiz.questions.all():
                    prefix = f"q_{q.id}_"
                    question_text = (request.POST.get(prefix + "question") or "").strip()
                    option_1 = (request.POST.get(prefix + "option_1") or "").strip()
                    option_2 = (request.POST.get(prefix + "option_2") or "").strip()
                    option_3 = (request.POST.get(prefix + "option_3") or "").strip()
                    option_4 = (request.POST.get(prefix + "option_4") or "").strip()
                    explanation = (request.POST.get(prefix + "explanation") or "").strip()

                    if any([question_text, option_1, option_2, option_3, option_4, explanation]):
                        QuestionTranslation.objects.update_or_create(
                            question=q, language=language,
                            defaults={
                                "question_text": question_text,
                                "option_1": option_1,
                                "option_2": option_2,
                                "option_3": option_3,
                                "option_4": option_4,
                                "explanation": explanation,
                            },
                        )
                    else:
                        QuestionTranslation.objects.filter(question=q, language=language).delete()

            messages.success(request, f"{language.name} translation saved.")
        except Exception as e:
            print("Translation Save Error:", e)
            messages.error(request, "Something went wrong while saving the translation.")

        return redirect("adminQuizTranslations", id=quiz.id)


def deleteQuiz(request):
    if request.user.is_authenticated:
        try:
            id = request.POST.get("id")
            quiz = Quizzes.objects.get(id=id)
            quiz.delete()
            messages.success(request, "Quiz deleted successfully.")
        except Quizzes.DoesNotExist:
            messages.error(request, "Quiz not found.")
        return redirect("adminQuizzes")
    else:
        messages.error(request, "You have to login first.")
        return redirect("adminLogin")


# ======================================================================
# AI QUESTION GENERATION
# ======================================================================

def _ai_draft_session_key(quiz_id):
    return f"ai_draft_questions_{quiz_id}"


class GenerateQuestionsView(View):
    """Admin-only: give a topic, get an AI-drafted question batch. Never
    writes to Questions directly -- the draft is stashed in the session
    and handed to ReviewGeneratedQuestionsView, where the admin edits/
    excludes rows before anything is saved. Same manual auth pattern as
    ImportQuestionsView (this is the admin panel's own login, not the
    participant-facing @login_required one)."""

    def get(self, request, id):
        if not request.user.is_authenticated:
            messages.error(request, "You have to login first.")
            return redirect("adminLogin")
        quiz = get_object_or_404(Quizzes, id=id)
        return render(request, "custom_admin/quizzes/generate-questions.html", {
            "quiz": quiz,
            "max_questions": MAX_QUESTIONS_PER_BATCH,
        })

    def post(self, request, id):
        if not request.user.is_authenticated:
            messages.error(request, "You have to login first.")
            return redirect("adminLogin")

        quiz = get_object_or_404(Quizzes, id=id)
        topic = request.POST.get("topic", "").strip()
        count_raw = request.POST.get("count", "10").strip()
        count = int(count_raw) if count_raw.isdigit() else 10

        try:
            draft_rows = generate_questions(topic, count)
        except AIGenerationError as e:
            return render(request, "custom_admin/quizzes/generate-questions.html", {
                "quiz": quiz,
                "max_questions": MAX_QUESTIONS_PER_BATCH,
                "error": str(e),
                "topic": topic,
                "count": count,
            })

        request.session[_ai_draft_session_key(quiz.id)] = draft_rows
        return redirect("adminReviewGeneratedQuestions", id=quiz.id)


@method_decorator(staff_member_required(login_url="adminLogin"), name="dispatch")
class GenerateExplanationView(View):
    """AJAX-only: the admin has already typed a question/options/correct
    answer by hand in add-quiz.html/edit-quiz.html and just wants AI to
    draft the Explanation field for that one question -- see the "Generate
    with AI" button next to each question's Explanation textarea. Never
    touches the database; just returns the drafted text for the admin to
    review/edit before Save, same "AI never saves directly" rule as
    generate_questions()."""

    def post(self, request):
        question = request.POST.get("question", "")
        options = [request.POST.get(f"option_{n}", "") for n in (1, 2, 3, 4)]
        correct_raw = request.POST.get("correct_option", "")
        correct_option = int(correct_raw) if correct_raw.isdigit() else None

        try:
            explanation = generate_explanation(question, options, correct_option)
        except AIGenerationError as e:
            return JsonResponse({"error": str(e)}, status=400)

        return JsonResponse({"explanation": explanation})


class ReviewGeneratedQuestionsView(View):
    """Editable review screen for an AI-drafted batch sitting in the
    session. Each row is independently included/excluded and fully
    editable before Save -- Save only bulk_creates the rows the admin
    left checked, and never touches existing questions in the bank
    (unlike EditQuizView.post's delete-and-replace-everything model,
    which would be the wrong behaviour here: this is meant to ADD to the
    bank, same as ImportQuestionsView)."""

    def get(self, request, id):
        if not request.user.is_authenticated:
            messages.error(request, "You have to login first.")
            return redirect("adminLogin")
        quiz = get_object_or_404(Quizzes, id=id)
        draft_rows = request.session.get(_ai_draft_session_key(quiz.id))
        if not draft_rows:
            messages.error(request, "No AI-generated draft found -- generate questions first.")
            return redirect("adminGenerateQuestions", id=quiz.id)
        return render(request, "custom_admin/quizzes/review-generated-questions.html", {
            "quiz": quiz,
            "draft_rows": draft_rows,
        })

    def post(self, request, id):
        if not request.user.is_authenticated:
            messages.error(request, "You have to login first.")
            return redirect("adminLogin")

        quiz = get_object_or_404(Quizzes, id=id)
        action = request.POST.get("action")

        if action == "regenerate":
            request.session.pop(_ai_draft_session_key(quiz.id), None)
            return redirect("adminGenerateQuestions", id=quiz.id)

        questions = request.POST.getlist("question[]")
        option_1 = request.POST.getlist("option_1[]")
        option_2 = request.POST.getlist("option_2[]")
        option_3 = request.POST.getlist("option_3[]")
        option_4 = request.POST.getlist("option_4[]")
        correct_option = request.POST.getlist("correct_option[]")
        explanation = request.POST.getlist("explanation[]")
        included = {int(i) for i in request.POST.getlist("include[]") if i.isdigit()}

        existing_titles_lower = {
            t.strip().lower() for t in quiz.questions.values_list("question", flat=True)
        }

        clean_rows = []
        skipped = 0
        for i in range(len(questions)):
            if i not in included:
                continue
            q_text = questions[i].strip()
            opts = [option_1[i].strip(), option_2[i].strip(), option_3[i].strip(), option_4[i].strip()]
            correct_int = normalize_correct_option(correct_option[i]) if i < len(correct_option) else None
            if not q_text or any(not o for o in opts) or correct_int is None:
                skipped += 1
                continue
            if q_text.lower() in existing_titles_lower:
                skipped += 1
                continue
            clean_rows.append(Questions(
                quiz=quiz,
                question=q_text,
                option_1=opts[0], option_2=opts[1], option_3=opts[2], option_4=opts[3],
                correct_option=correct_int,
                explanation=explanation[i].strip() if i < len(explanation) else "",
            ))

        if not clean_rows:
            messages.error(request, "No question was fit to save (either all were unchecked or duplicates).")
            return redirect("adminReviewGeneratedQuestions", id=quiz.id)

        with transaction.atomic():
            Questions.objects.bulk_create(clean_rows)

        request.session.pop(_ai_draft_session_key(quiz.id), None)
        messages.success(request, f"{len(clean_rows)} AI-generated questions added.")
        if skipped:
            messages.warning(request, f"{skipped} question(s) were skipped (empty/duplicate/unchecked).")
        return redirect("adminEditQuiz", id=quiz.id)


# ======================================================================
# BULK QUESTION IMPORT (Part G)
# ======================================================================

class ImportQuestionsView(View):
    """Admin-only bulk question upload for one quiz. Uses the same manual
    is_authenticated + redirect('adminLogin') pattern as QuizView/
    EditQuizView above -- NOT @login_required, because that decorator
    redirects to settings.LOGIN_URL (/accounts/login/), which is the
    PARTICIPANT login page, not this admin panel's own login."""

    def get(self, request, id):
        if not request.user.is_authenticated:
            messages.error(request, "You have to login first.")
            return redirect("adminLogin")
        quiz = get_object_or_404(Quizzes, id=id)
        return render(request, "custom_admin/quizzes/import-questions.html", {"quiz": quiz})

    def post(self, request, id):
        if not request.user.is_authenticated:
            messages.error(request, "You have to login first.")
            return redirect("adminLogin")

        quiz = get_object_or_404(Quizzes, id=id)
        uploaded = request.FILES.get("file")

        if not uploaded:
            messages.error(request, "No file selected.")
            return redirect("adminImportQuestions", id=quiz.id)

        try:
            raw_rows = parse_upload(uploaded)
        except Exception as e:
            messages.error(request, f"Could not parse the file: {e}")
            return redirect("adminImportQuestions", id=quiz.id)

        existing_titles_lower = {
            t.strip().lower() for t in quiz.questions.values_list("question", flat=True)
        }

        clean_rows, errors, warnings = validate_rows(raw_rows, existing_titles_lower)

        if errors:
            # Reject the whole file -- show every problem row at once so
            # the admin can fix the sheet in one pass instead of trial-and-error.
            return render(request, "custom_admin/quizzes/import-questions.html", {
                "quiz": quiz,
                "errors": errors,
                "warnings": warnings,
                "row_count": len(raw_rows),
            })

        # All rows import, or none -- bulk_create runs exactly once, after
        # the loop that built clean_rows in question_import.validate_rows,
        # same fix as QuizView.post's bulk_create bug.
        with transaction.atomic():
            Questions.objects.bulk_create([
                Questions(quiz=quiz, **row) for row in clean_rows
            ])

        messages.success(request, f"{len(clean_rows)} questions imported.")
        if warnings:
            messages.warning(request, f"{len(warnings)} duplicate warning(s) (imported anyway).")
        return redirect("adminEditQuiz", id=quiz.id)


def download_question_template(request):
    if not request.user.is_authenticated:
        messages.error(request, "You have to login first.")
        return redirect("adminLogin")

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="question_import_template.csv"'
    writer = csv.writer(response)
    for row in SAMPLE_ROWS:
        writer.writerow(row)
    return response


# ======================================================================
# PARTICIPANT QUIZ FLOW
# ======================================================================

ALLOWED_SOURCES = {"whatsapp", "sms", "facebook", "email", "qr", "story", "direct", "session"}  # session: 2026-12-04 trainer quiz session


def clean_source(raw):
    """Whitelist ?src= against ALLOWED_SOURCES -- never store raw user
    input here. This value gets rendered back in the admin analytics
    dashboard's source breakdown, so an unvalidated value is an XSS vector,
    and would otherwise pollute the analytics with arbitrary junk."""
    return raw if raw in ALLOWED_SOURCES else "direct"


def _source_session_key(quiz_id):
    return f"quiz_{quiz_id}_src"


# Quiz question text/options/explanation are already fully language-aware
# (Questions.text_for/options_for/explanation_for, backed by
# QuestionTranslation rows) -- but every surrounding UI label/button in
# quiz_take.html's gamified single-card experience was still hardcoded
# English (confirmed by reading the template: "Question", "Score",
# "Streak", "Correct", "Submitting your answer...", "Skip", "Next",
# verdict text like "Wrong answer"/"Correct answer! ", etc.), so a
# participant taking the quiz in Hindi still saw an all-English interface
# around their Hindi questions. This is the one small, flat lookup table
# needed to fix that -- deliberately NOT Django's full i18n/gettext
# framework (locale files, {% trans %}, LocaleMiddleware) since this app's
# only two "locales" are the quiz content's own per-question
# Language/Translation rows and a single plain `lang` context string
# already threaded through every quiz view; adding a second, heavier i18n
# system alongside that one would be two parallel translation mechanisms
# for the same feature. QuizTakeView resolves this down to one flat
# {key: text} dict for the attempt's actual language and ships it inside
# quiz_data (so the single-card JS UI can read it, e.g. data.strings.next)
# -- quiz_take.html's server-rendered static labels use the same `lang`
# context var directly via {% if lang == 'hi' %}, matching how the
# language-pill selector in quiz_landing.html already branches on `lang`.
QUIZ_UI_STRINGS = {
    # 2026-12-08 (user "sab karo"): change window, progress, read-aloud offer, practice, share card
    "change": {"en": "Change", "hi": "बदलें", "ta": "மாற்று", "te": "మార్చు", "gu": "બદલો", "mr": "बदला"},
    "change_hint": {"en": "Saving your answer… tap Change to pick again", "hi": "आपका उत्तर सेव हो रहा है… दोबारा चुनने के लिए 'बदलें' दबाएँ", "ta": "உங்கள் விடை சேமிக்கப்படுகிறது… மீண்டும் தேர்வு செய்ய 'மாற்று' அழுத்தவும்", "te": "మీ సమాధానం సేవ్ అవుతోంది… మళ్ళీ ఎంచుకోవడానికి 'మార్చు' నొక్కండి", "gu": "તમારો જવાબ સેવ થઈ રહ્યો છે… ફરી પસંદ કરવા 'બદલો' દબાવો", "mr": "तुमचे उत्तर सेव्ह होत आहे… पुन्हा निवडण्यासाठी 'बदला' दाबा"},
    "half_done": {"en": "Half done! Keep going", "hi": "आधा हो गया! ऐसे ही आगे बढ़ें", "ta": "பாதி முடிந்தது! தொடருங்கள்", "te": "సగం పూర్తయింది! ఇలాగే కొనసాగించండి", "gu": "અડધું થઈ ગયું! આગળ વધો", "mr": "अर्धे झाले! असेच पुढे चला"},
    "five_left": {"en": "Only 5 questions left!", "hi": "बस 5 प्रश्न बाकी!", "ta": "இன்னும் 5 கேள்விகள் மட்டுமே!", "te": "ఇంకా 5 ప్రశ్నలు మాత్రమే!", "gu": "હવે ફક્ત 5 પ્રશ્નો બાકી!", "mr": "फक्त 5 प्रश्न बाकी!"},
    "last_q": {"en": "Last question!", "hi": "आखिरी प्रश्न!", "ta": "கடைசி கேள்வி!", "te": "చివరి ప్రశ్న!", "gu": "છેલ્લો પ્રશ્ન!", "mr": "शेवटचा प्रश्न!"},
    "no_timer": {"en": "No timer", "hi": "टाइमर नहीं", "ta": "நேர வரம்பு இல்லை", "te": "టైమర్ లేదు", "gu": "ટાઈમર નથી", "mr": "टायमर नाही"},
    "tts_offer": {"en": "Shall we read each question aloud for you?", "hi": "क्या हम हर प्रश्न आपको पढ़कर सुनाएँ?", "ta": "ஒவ்வொரு கேள்வியையும் உங்களுக்கு வாசித்துக் காட்டவா?", "te": "ప్రతి ప్రశ్నను మీకు చదివి వినిపించమంటారా?", "gu": "શું દરેક પ્રશ્ન તમને વાંચીને સંભળાવીએ?", "mr": "प्रत्येक प्रश्न तुम्हाला वाचून दाखवू का?"},
    "tts_yes": {"en": "Yes, read aloud", "hi": "हाँ, पढ़कर सुनाएँ", "ta": "ஆம், வாசியுங்கள்", "te": "అవును, చదవండి", "gu": "હા, વાંચી સંભળાવો", "mr": "हो, वाचून दाखवा"},
    "tts_no": {"en": "No, thanks", "hi": "नहीं, धन्यवाद", "ta": "வேண்டாம், நன்றி", "te": "వద్దు, ధన్యవాదాలు", "gu": "ના, આભાર", "mr": "नको, धन्यवाद"},
    "option_word": {"en": "Option", "hi": "विकल्प", "ta": "விருப்பம்", "te": "ఎంపిక", "gu": "વિકલ્પ", "mr": "पर्याय"},
    "practice_title": {"en": "Practice: the ones you got wrong", "hi": "अभ्यास: जो प्रश्न गलत हुए", "ta": "பயிற்சி: தவறிய கேள்விகள்", "te": "సాధన: తప్పిన ప్రశ్నలు", "gu": "અભ્યાસ: જે પ્રશ્નો ખોટા થયા", "mr": "सराव: चुकलेले प्रश्न"},
    "practice_done": {"en": "Practice done! Right: {n} of {t}", "hi": "अभ्यास पूरा! सही: {t} में से {n}", "ta": "பயிற்சி முடிந்தது! சரி: {t} இல் {n}", "te": "సాధన పూర్తయింది! సరైనవి: {t} లో {n}", "gu": "અભ્યાસ પૂરો! સાચા: {t} માંથી {n}", "mr": "सराव पूर्ण! बरोबर: {t} पैकी {n}"},
    "practice_again": {"en": "Practise again", "hi": "फिर से अभ्यास करें", "ta": "மீண்டும் பயிற்சி", "te": "మళ్ళీ సాధన చేయండి", "gu": "ફરી અભ્યાસ કરો", "mr": "पुन्हा सराव करा"},
    "close": {"en": "Close", "hi": "बंद करें", "ta": "மூடு", "te": "మూసివేయి", "gu": "બંધ કરો", "mr": "बंद करा"},
    "card_score": {"en": "My score", "hi": "मेरा स्कोर", "ta": "என் மதிப்பெண்", "te": "నా స్కోరు", "gu": "મારો સ્કોર", "mr": "माझा स्कोअर"},
    "card_cta": {"en": "You can play too:", "hi": "आप भी खेलें:", "ta": "நீங்களும் விளையாடலாம்:", "te": "మీరు కూడా ఆడండి:", "gu": "તમે પણ રમો:", "mr": "तुम्हीही खेळा:"},
    "card_passed": {"en": "Passed", "hi": "उत्तीर्ण", "ta": "தேர்ச்சி", "te": "ఉత్తీర్ణత", "gu": "પાસ", "mr": "उत्तीर्ण"},
    "fifty_btn": {"en": "50-50 help", "hi": "50-50 मदद", "ta": "50-50 உதவி", "te": "50-50 సహాయం", "gu": "50-50 મદદ", "mr": "50-50 मदत"},
    "fifty_hint": {"en": "Two wrong answers removed. A right answer now gives 5 marks.", "hi": "दो ग़लत जवाब हटा दिए गए। अब सही जवाब पर 5 अंक मिलेंगे।", "ta": "இரண்டு தவறான பதில்கள் நீக்கப்பட்டன. இப்போது சரியான பதிலுக்கு 5 மதிப்பெண்கள்.", "te": "రెండు తప్పు సమాధానాలు తొలగించబడ్డాయి. ఇప్పుడు సరైన సమాధానానికి 5 మార్కులు.", "gu": "બે ખોટા જવાબ હટાવી દીધા. હવે સાચા જવાબ પર 5 ગુણ મળશે.", "mr": "दोन चुकीची उत्तरे काढली. आता बरोबर उत्तराला 5 गुण मिळतील."},
    "fifty_used": {"en": "50-50 help already used in this quiz", "hi": "इस क्विज़ में 50-50 मदद पहले ही ली जा चुकी है", "ta": "இந்த வினாடி வினாவில் 50-50 உதவி ஏற்கனவே பயன்படுத்தப்பட்டது", "te": "ఈ క్విజ్‌లో 50-50 సహాయం ఇప్పటికే వాడారు", "gu": "આ ક્વિઝમાં 50-50 મદદ પહેલેથી લેવાઈ ગઈ છે", "mr": "या क्विझमध्ये 50-50 मदत आधीच घेतली आहे"},
    "fifty_once": {"en": "You can use 50-50 help once in this quiz: it removes two wrong answers, and that question gives 5 marks instead of 10.", "hi": "इस क्विज़ में आप एक बार 50-50 मदद ले सकते हैं: इससे दो ग़लत जवाब हट जाते हैं, और उस सवाल पर 10 की जगह 5 अंक मिलते हैं।", "ta": "இந்த வினாடி வினாவில் ஒருமுறை 50-50 உதவி பெறலாம்: இது இரண்டு தவறான பதில்களை நீக்கும்; அந்தக் கேள்விக்கு 10-க்குப் பதில் 5 மதிப்பெண்கள்.", "te": "ఈ క్విజ్‌లో ఒకసారి 50-50 సహాయం వాడవచ్చు: ఇది రెండు తప్పు సమాధానాలను తొలగిస్తుంది, ఆ ప్రశ్నకు 10కి బదులు 5 మార్కులు.", "gu": "આ ક્વિઝમાં તમે એક વાર 50-50 મદદ લઈ શકો: તેનાથી બે ખોટા જવાબ હટી જાય છે, અને તે સવાલ પર 10ને બદલે 5 ગુણ મળે છે.", "mr": "या क्विझमध्ये तुम्ही एकदा 50-50 मदत घेऊ शकता: त्याने दोन चुकीची उत्तरे निघतात, आणि त्या प्रश्नाला 10 ऐवजी 5 गुण मिळतात."},
    "lvl_easy": {"en": "Easy", "hi": "आसान", "ta": "எளிது", "te": "సులభం", "gu": "સરળ", "mr": "सोपा"},
    "lvl_medium": {"en": "Medium", "hi": "मध्यम", "ta": "நடுத்தரம்", "te": "మధ్యస్థం", "gu": "મધ્યમ", "mr": "मध्यम"},
    "lvl_hard": {"en": "Hard", "hi": "कठिन", "ta": "கடினம்", "te": "కఠినం", "gu": "અઘરો", "mr": "कठीण"},
    "lvl_practical": {"en": "Real-life", "hi": "असल ज़िंदगी", "ta": "நிஜ வாழ்க்கை", "te": "నిజ జీవితం", "gu": "વાસ્તવિક જીવન", "mr": "प्रत्यक्ष जीवन"},
    "card_share_text": {"en": "I scored {p}% in the \"{q}\" quiz on Sahyog Setu. You can play too:", "hi": "मैंने सहयोग सेतु पर \"{q}\" क्विज़ में {p}% अंक पाए। आप भी खेलें:", "ta": "சஹயோக் சேதுவில் \"{q}\" வினாடி வினாவில் நான் {p}% பெற்றேன். நீங்களும் விளையாடலாம்:", "te": "సహయోగ్ సేతులో \"{q}\" క్విజ్‌లో నాకు {p}% వచ్చింది. మీరు కూడా ఆడండి:", "gu": "મેં સહયોગ સેતુ પર \"{q}\" ક્વિઝમાં {p}% મેળવ્યા. તમે પણ રમો:", "mr": "मी सहयोग सेतूवर \"{q}\" क्विझमध्ये {p}% मिळवले. तुम्हीही खेळा:"},
    "submitting": {"en": "Submitting your answer…", "hi": "आपका उत्तर सबमिट हो रहा है…", "ta": "உங்கள் விடை சமர்ப்பிக்கப்படுகிறது…", "te": "మీ సమాధానం సమర్పిస్తున్నాం…", "gu": "તમારો જવાબ મોકલાઈ રહ્યો છે…", "mr": "तुमचे उत्तर पाठवले जात आहे…"},
    "still_trying": {"en": "Still trying — checking your connection…", "hi": "फिर से कोशिश कर रहे हैं — आपका कनेक्शन जांच रहे हैं…", "ta": "மீண்டும் முயற்சிக்கிறோம் — உங்கள் இணைப்பைச் சரிபார்க்கிறோம்…", "te": "మళ్లీ ప్రయత్నిస్తున్నాం — మీ కనెక్షన్ తనిఖీ చేస్తున్నాం…", "gu": "ફરી પ્રયાસ કરી રહ્યા છીએ — તમારું કનેક્શન તપાસી રહ્યા છીએ…", "mr": "पुन्हा प्रयत्न करत आहोत — तुमचे कनेक्शन तपासत आहोत…"},
    "network_error": {"en": "Answer could not be saved — check your network.", "hi": "उत्तर सेव नहीं हो सका — अपना नेटवर्क जांचें।", "ta": "விடையைச் சேமிக்க முடியவில்லை — உங்கள் இணைய இணைப்பைச் சரிபார்க்கவும்.", "te": "సమాధానం సేవ్ కాలేదు — మీ నెట్‌వర్క్‌ను తనిఖీ చేయండి.", "gu": "જવાબ સેવ થઈ શક્યો નહીં — તમારું નેટવર્ક તપાસો.", "mr": "उत्तर जतन होऊ शकले नाही — तुमचे नेटवर्क तपासा."},
    "skipped": {"en": "Skipped", "hi": "छोड़ दिया", "ta": "தவிர்க்கப்பட்டது", "te": "దాటవేశారు", "gu": "છોડી દીધો", "mr": "वगळले"},
    "time_up": {"en": "Time up", "hi": "समय समाप्त", "ta": "நேரம் முடிந்தது", "te": "సమయం ముగిసింది", "gu": "સમય પૂરો", "mr": "वेळ संपली"},
    "correct_answer_exclaim": {"en": "Correct answer!", "hi": "सही उत्तर!", "ta": "சரியான விடை!", "te": "సరైన సమాధానం!", "gu": "સાચો જવાબ!", "mr": "बरोबर उत्तर!"},
    "wrong_answer": {"en": "Wrong answer", "hi": "गलत उत्तर", "ta": "தவறான விடை", "te": "తప్పు సమాధానం", "gu": "ખોટો જવાબ", "mr": "चुकीचे उत्तर"},
    "correct_answer_prefix": {"en": "Correct answer: ", "hi": "सही उत्तर: ", "ta": "சரியான விடை: ", "te": "సరైన సమాధానం: ", "gu": "સાચો જવાબ: ", "mr": "बरोबर उत्तर: "},
    "next": {"en": "Next →", "hi": "अगला →", "ta": "அடுத்து →", "te": "తదుపరి →", "gu": "આગળ →", "mr": "पुढे →"},
    "view_results": {"en": "View Results", "hi": "परिणाम देखें", "ta": "முடிவுகளைப் பார்", "te": "ఫలితాలు చూడండి", "gu": "પરિણામ જુઓ", "mr": "निकाल पहा"},
    "seconds_left": {"en": " seconds left", "hi": " सेकंड शेष", "ta": " வினாடிகள் மீதம்", "te": " సెకన్లు మిగిలాయి", "gu": " સેકન્ડ બાકી", "mr": " सेकंद बाकी"},
    "streak_pop": {"en": "Streak ×", "hi": "स्ट्रीक ×", "ta": "தொடர் ×", "te": "వరుస ×", "gu": "સતત ×", "mr": "सलग ×"},
    "mute_sound": {"en": "Mute sound", "hi": "ध्वनि म्यूट करें", "ta": "ஒலியை நிறுத்து", "te": "ధ్వని ఆపండి", "gu": "અવાજ બંધ કરો", "mr": "आवाज बंद करा"},
    # 2026-12-04 weak network: keep the answer on the phone and send it when the network returns
    "save_continue": {"en": "Save and go to next", "hi": "सेव करके आगे बढ़ें", "gu": "સેવ કરીને આગળ વધો", "ta": "சேமித்து அடுத்ததுக்குச் செல்லவும்", "te": "సేవ్ చేసి తదుపరికి వెళ్ళండి", "mr": "जतन करून पुढे जा"},
    "saved_offline": {"en": "Saved on this phone. It will be sent when the network returns.", "hi": "इस फ़ोन में सेव हो गया। नेटवर्क आने पर भेज दिया जाएगा।", "gu": "આ ફોનમાં સેવ થયું. નેટવર્ક આવતાં મોકલી દેવાશે.", "ta": "இந்தக் கைபேசியில் சேமிக்கப்பட்டது. இணைப்பு வந்ததும் அனுப்பப்படும்.", "te": "ఈ ఫోన్‌లో సేవ్ అయింది. నెట్‌వర్క్ వచ్చాక పంపబడుతుంది.", "mr": "या फोनमध्ये जतन झाले. नेटवर्क आल्यावर पाठवले जाईल."},
    "sending_saved": {"en": "Sending your saved answers…", "hi": "सेव किए गए उत्तर भेजे जा रहे हैं…", "gu": "સેવ કરેલા જવાબો મોકલાઈ રહ્યા છે…", "ta": "சேமித்த பதில்கள் அனுப்பப்படுகின்றன…", "te": "సేవ్ చేసిన జవాబులు పంపబడుతున్నాయి…", "mr": "जतन केलेली उत्तरे पाठवली जात आहेत…"},
    "unmute_sound": {"en": "Unmute sound", "hi": "ध्वनि चालू करें", "ta": "ஒலியை இயக்கு", "te": "ధ్వని ఆన్ చేయండి", "gu": "અવાજ ચાલુ કરો", "mr": "आवाज सुरू करा"},
}

# 2026-12-11: Bengali (bn) + Odia (or) for QUIZ_UI_STRINGS, kept apart so the table above stays readable
QUIZ_UI_BNOR = {
    "change": ("বদলান", "ବଦଳାନ୍ତୁ"),
    "change_hint": ("আপনার উত্তর সেভ হচ্ছে… আবার বাছতে 'বদলান' টিপুন", "ଆପଣଙ୍କ ଉତ୍ତର ସେଭ ହେଉଛି… ପୁଣି ବାଛିବାକୁ 'ବଦଳାନ୍ତୁ' ଦବାନ୍ତୁ"),
    "half_done": ("অর্ধেক শেষ! এভাবেই এগিয়ে চলুন", "ଅଧା ହୋଇଗଲା! ଏମିତି ଆଗକୁ ବଢ଼ନ୍ତୁ"),
    "five_left": ("আর মাত্র 5টি প্রশ্ন বাকি!", "ଆଉ କେବଳ 5ଟି ପ୍ରଶ୍ନ ବାକି!"),
    "last_q": ("শেষ প্রশ্ন!", "ଶେଷ ପ୍ରଶ୍ନ!"),
    "no_timer": ("টাইমার নেই", "ଟାଇମର ନାହିଁ"),
    "tts_offer": ("প্রতিটি প্রশ্ন কি আপনাকে পড়ে শোনাব?", "ପ୍ରତ୍ୟେକ ପ୍ରଶ୍ନ କ'ଣ ଆପଣଙ୍କୁ ପଢ଼ି ଶୁଣାଇବୁ?"),
    "tts_yes": ("হ্যাঁ, পড়ে শোনান", "ହଁ, ପଢ଼ି ଶୁଣାନ୍ତୁ"),
    "tts_no": ("না, ধন্যবাদ", "ନା, ଧନ୍ୟବାଦ"),
    "option_word": ("বিকল্প", "ବିକଳ୍ପ"),
    "practice_title": ("অনুশীলন: যে প্রশ্নগুলো ভুল হয়েছে", "ଅଭ୍ୟାସ: ଯେଉଁ ପ୍ରଶ୍ନ ଭୁଲ ହୋଇଥିଲା"),
    "practice_done": ("অনুশীলন শেষ! সঠিক: {t}-এর মধ্যে {n}", "ଅଭ୍ୟାସ ଶେଷ! ଠିକ୍: {t} ମଧ୍ୟରୁ {n}"),
    "practice_again": ("আবার অনুশীলন করুন", "ପୁଣି ଅଭ୍ୟାସ କରନ୍ତୁ"),
    "close": ("বন্ধ করুন", "ବନ୍ଦ କରନ୍ତୁ"),
    "card_score": ("আমার স্কোর", "ମୋ ସ୍କୋର"),
    "card_cta": ("আপনিও খেলুন:", "ଆପଣ ବି ଖେଳନ୍ତୁ:"),
    "card_passed": ("পাস", "ପାସ"),
    "fifty_btn": ("50-50 সাহায্য", "50-50 ସାହାଯ୍ୟ"),
    "fifty_hint": ("দুটি ভুল উত্তর সরানো হয়েছে। এখন সঠিক উত্তরে 5 নম্বর।", "ଦୁଇଟି ଭୁଲ ଉତ୍ତର ହଟାଯାଇଛି। ଏବେ ଠିକ୍ ଉତ୍ତରରେ 5 ନମ୍ବର।"),
    "fifty_used": ("এই কুইজে 50-50 সাহায্য আগেই নেওয়া হয়েছে", "ଏହି କୁଇଜରେ 50-50 ସାହାଯ୍ୟ ପୂର୍ବରୁ ନିଆଯାଇଛି"),
    "fifty_once": ("এই কুইজে আপনি একবার 50-50 সাহায্য নিতে পারেন: এতে দুটি ভুল উত্তর সরে যায়, আর সেই প্রশ্নে 10-এর বদলে 5 নম্বর মেলে।", "ଏହି କୁଇଜରେ ଆପଣ ଥରେ 50-50 ସାହାଯ୍ୟ ନେଇପାରିବେ: ଏଥିରେ ଦୁଇଟି ଭୁଲ ଉତ୍ତର ହଟିଯାଏ, ଆଉ ସେହି ପ୍ରଶ୍ନରେ 10 ବଦଳରେ 5 ନମ୍ବର ମିଳେ।"),
    "lvl_easy": ("সহজ", "ସହଜ"),
    "lvl_medium": ("মাঝারি", "ମଧ୍ୟମ"),
    "lvl_hard": ("কঠিন", "କଠିନ"),
    "lvl_practical": ("বাস্তব জীবন", "ବାସ୍ତବ ଜୀବନ"),
    "card_share_text": ("আমি সহযোগ সেতুতে \"{q}\" কুইজে {p}% পেয়েছি। আপনিও খেলুন:", "ମୁଁ ସହଯୋଗ ସେତୁରେ \"{q}\" କୁଇଜରେ {p}% ପାଇଛି। ଆପଣ ବି ଖେଳନ୍ତୁ:"),
    "submitting": ("আপনার উত্তর জমা হচ্ছে…", "ଆପଣଙ୍କ ଉତ୍ତର ଦାଖଲ ହେଉଛି…"),
    "still_trying": ("আবার চেষ্টা করছি — আপনার সংযোগ দেখছি…", "ପୁଣି ଚେଷ୍ଟା କରୁଛୁ — ଆପଣଙ୍କ ସଂଯୋଗ ଦେଖୁଛୁ…"),
    "network_error": ("উত্তর সেভ করা যায়নি — আপনার নেটওয়ার্ক দেখুন।", "ଉତ୍ତର ସେଭ ହୋଇପାରିଲା ନାହିଁ — ଆପଣଙ୍କ ନେଟୱର୍କ ଦେଖନ୍ତୁ।"),
    "skipped": ("এড়িয়ে গেছেন", "ଛାଡ଼ିଦେଲେ"),
    "time_up": ("সময় শেষ", "ସମୟ ଶେଷ"),
    "correct_answer_exclaim": ("সঠিক উত্তর!", "ଠିକ୍ ଉତ୍ତର!"),
    "wrong_answer": ("ভুল উত্তর", "ଭୁଲ ଉତ୍ତର"),
    "correct_answer_prefix": ("সঠিক উত্তর: ", "ଠିକ୍ ଉତ୍ତର: "),
    "next": ("পরের →", "ପରବର୍ତ୍ତୀ →"),
    "view_results": ("ফলাফল দেখুন", "ଫଳାଫଳ ଦେଖନ୍ତୁ"),
    "seconds_left": (" সেকেন্ড বাকি", " ସେକେଣ୍ଡ ବାକି"),
    "streak_pop": ("টানা সঠিক ×", "ଲଗାତାର ଠିକ୍ ×"),
    "mute_sound": ("শব্দ বন্ধ করুন", "ଶବ୍ଦ ବନ୍ଦ କରନ୍ତୁ"),
    "save_continue": ("সেভ করে পরেরটিতে যান", "ସେଭ କରି ପରବର୍ତ୍ତୀକୁ ଯାଆନ୍ତୁ"),
    "saved_offline": ("এই ফোনে সেভ হয়েছে। নেটওয়ার্ক ফিরলে পাঠানো হবে।", "ଏହି ଫୋନରେ ସେଭ ହୋଇଛି। ନେଟୱର୍କ ଫେରିଲେ ପଠାଯିବ।"),
    "sending_saved": ("সেভ করা উত্তর পাঠানো হচ্ছে…", "ସେଭ କରାଯାଇଥିବା ଉତ୍ତର ପଠାଯାଉଛି…"),
    "unmute_sound": ("শব্দ চালু করুন", "ଶବ୍ଦ ଚାଲୁ କରନ୍ତୁ"),
}
for _k, (_bn, _or) in QUIZ_UI_BNOR.items():
    QUIZ_UI_STRINGS[_k].update(bn=_bn, **{"or": _or})

# 2026-12-11 (virality idea 1 "challenge a friend"): WhatsApp message + landing banner, in the player's language.
QUIZ_UI_STRINGS.update({
    "challenge_text": {
        "en": "I scored {p}% in the \"{q}\" quiz on Sahyog Setu. Can you beat my score?",
        "hi": "मैंने सहयोग सेतु पर \"{q}\" क्विज़ में {p}% अंक पाए। क्या आप मुझसे ज़्यादा ला सकते हैं?",
        "ta": "சஹயோக் சேதுவில் \"{q}\" வினாடி வினாவில் நான் {p}% பெற்றேன். என்னை விட அதிகம் பெற முடியுமா?",
        "te": "సహయోగ్ సేతులో \"{q}\" క్విజ్‌లో నాకు {p}% వచ్చింది. నాకంటే ఎక్కువ తెచ్చుకోగలరా?",
        "gu": "મેં સહયોગ સેતુ પર \"{q}\" ક્વિઝમાં {p}% મેળવ્યા. શું તમે મારાથી વધુ લાવી શકો?",
        "mr": "मी सहयोग सेतूवर \"{q}\" क्विझमध्ये {p}% मिळवले. तुम्ही माझ्यापेक्षा जास्त मिळवू शकता का?",
        "bn": "আমি সহযোগ সেতুতে \"{q}\" কুইজে {p}% পেয়েছি। আপনি কি আমার চেয়ে বেশি পেতে পারবেন?",
        "or": "ମୁଁ ସହଯୋଗ ସେତୁରେ \"{q}\" କୁଇଜରେ {p}% ପାଇଛି। ଆପଣ ମୋଠାରୁ ଅଧିକ ପାଇପାରିବେ କି?",
    },
    "challenge_banner": {
        "en": "Your friend scored {p}% in this quiz. Can you beat it?",
        "hi": "आपके दोस्त ने इस क्विज़ में {p}% अंक पाए हैं। क्या आप उससे ज़्यादा ला सकते हैं?",
        "ta": "உங்கள் நண்பர் இந்த வினாடி வினாவில் {p}% பெற்றார். அதை விட அதிகம் பெற முடியுமா?",
        "te": "మీ స్నేహితుడికి ఈ క్విజ్‌లో {p}% వచ్చింది. దాన్ని మించగలరా?",
        "gu": "તમારા મિત્રએ આ ક્વિઝમાં {p}% મેળવ્યા છે. શું તમે તેનાથી વધુ લાવી શકો?",
        "mr": "तुमच्या मित्राने या क्विझमध्ये {p}% मिळवले. तुम्ही त्यापेक्षा जास्त मिळवू शकता का?",
        "bn": "আপনার বন্ধু এই কুইজে {p}% পেয়েছেন। আপনি কি তার চেয়ে বেশি পেতে পারবেন?",
        "or": "ଆପଣଙ୍କ ବନ୍ଧୁ ଏହି କୁଇଜରେ {p}% ପାଇଛନ୍ତି। ଆପଣ ତାଠାରୁ ଅଧିକ ପାଇପାରିବେ କି?",
    },
    "challenge_btn": {"en": "Challenge a friend", "hi": "दोस्त को चुनौती दें", "ta": "நண்பருக்கு சவால் விடுங்கள்", "te": "స్నేహితుడికి సవాలు చేయండి",
                      "gu": "મિત્રને પડકાર આપો", "mr": "मित्राला आव्हान द्या", "bn": "বন্ধুকে চ্যালেঞ্জ করুন", "or": "ବନ୍ଧୁଙ୍କୁ ଚ୍ୟାଲେଞ୍ଜ କରନ୍ତୁ"},
})


def clean_beat(raw):
    """?beat= on a shared link: a whole percentage 1-100, anything else ignored (it is shown back on the page)."""
    try:
        n = int(str(raw or "").strip())
    except ValueError:
        return None
    return n if 1 <= n <= 100 else None


def quiz_ui_strings(lang):
    """Flat {key: text} for this one language, falling back to English for
    any key that (shouldn't, but) lacks an entry for it."""
    # 2026-11-23: languages other than en/hi come from languages/ui_strings.json (machine-filled, checked)
    from languages.templatetags.ui import ui_text
    return {k: v.get(lang) or ui_text(v["en"], lang) for k, v in QUIZ_UI_STRINGS.items()}


def clean_language(raw):
    """Whitelist ?lang= against active Language rows, same reasoning as
    clean_source above -- 'en' is always valid without a DB row (it's the
    base/fallback text on Quizzes/Questions themselves, not a translation),
    anything else must be an active Language.code."""
    if not raw or raw == "en":
        return "en"
    if Language.objects.filter(code=raw, is_active=True).exists():
        return raw
    # 2026-12-01 (user: quiz in Tamil, Telugu, Gujarati): a language can serve QUIZ pages before it is switched on
    # for the whole site, once quiz questions have been translated into it (available_languages_for() still
    # offers it only for a quiz that is fully translated).
    if Language.objects.filter(code=raw, question_translations__question_text__gt="").exists():
        return raw
    return "en"


QUIZ_LANG_COOKIE = "sq_lang"
QUIZ_LANGS = [("en", "English"), ("hi", "हिन्दी"), ("ta", "தமிழ்"), ("te", "తెలుగు"), ("gu", "ગુજરાતી"), ("mr", "मराठी"),
              ("bn", "বাংলা"), ("or", "ଓଡ଼ିଆ")]   # 2026-12-11 Bengali + Odia


def quiz_lang_pref(request, allowed=None, default="en"):
    """2026-12-10 (user: "language quiz page ke shuruwat mein hi select kare, wo hi pure quiz section mein har quiz
    mein nahi puche"): ONE language for the whole quiz section. Order: ?lang= in the link > the choice made on
    /quizzes/ (sq_lang cookie) > the site language (ss_lang) > the phone language > default.
    `allowed` = codes this quiz has; a choice the quiz lacks falls through to the next."""
    accept = (request.META.get("HTTP_ACCEPT_LANGUAGE") or "").split(",")[0].split(";")[0].strip().lower()[:2]
    for cand in (request.POST.get("lang") if request.method == "POST" else None, request.GET.get("lang"),
                 request.COOKIES.get(QUIZ_LANG_COOKIE), request.COOKIES.get("ss_lang"), accept):
        c = (cand or "").strip().lower()[:8]
        if c and (allowed is None and c in dict(QUIZ_LANGS) or allowed is not None and (c in allowed or c == "en")):
            return c
    return default


def quiz_lang_chosen(request):
    """True once the visitor picked a language on /quizzes/ -- then no quiz asks again."""
    return (request.COOKIES.get(QUIZ_LANG_COOKIE) or "") in dict(QUIZ_LANGS)


def available_languages_for(quiz):
    """Only offer languages this SPECIFIC quiz actually has at least one
    translated question in -- an active Language with zero translations
    for this quiz would silently fall back to English everywhere (see
    Questions.text_for), which is a confusing, apparently-broken toggle to
    show at all. Shared by QuizLandingView (pre-start) and QuizTakeView
    (mid-quiz) so both ever show exactly the same set of languages for a
    given quiz -- distinct() because a language could have translations on
    multiple questions."""
    translated_codes = list(
        Language.objects.filter(
            is_active=True, question_translations__question__quiz=quiz
        ).exclude(question_translations__question_text="").distinct().values_list("code", flat=True)
    )
    # 2026-12-01: languages not yet switched on for the whole site (Tamil, Telugu, Gujarati) are offered for a quiz
    # only when EVERY question of that quiz is translated -- never a half-translated quiz.
    from django.db.models import Count, Q as _Q
    total = Questions.objects.filter(quiz=quiz).count()
    if total:
        for row in (QuestionTranslation.objects.filter(question__quiz=quiz, language__is_active=False)
                    .exclude(question_text="").values("language__code").annotate(n=Count("question", distinct=True))):
            if row["n"] >= total and row["language__code"] not in translated_codes:
                translated_codes.append(row["language__code"])
    languages = [{"code": "en", "name": "English", "native_name": "English"}] + [
        {"code": l.code, "name": l.name, "native_name": l.native_name}
        for l in Language.objects.filter(code__in=translated_codes)
    ]
    return languages, translated_codes


# Hand-authored line-icons (24x24, stroke=currentColor) instead of emoji --
# emoji render inconsistently across OS/browsers (different art style per
# platform, some literally missing), so this keeps every card's icon
# looking identical everywhere and matching the site's premium
# gold/dark-green theme instead of whatever emoji set the visitor's
# device ships.
QUIZ_ICON_SVGS = {
    "rocket": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M12 2c2.5 2 4 5.5 4 9 0 2-.5 4-1.5 6l-2.5 3-2.5-3C8.5 15 8 13 8 11c0-3.5 1.5-7 4-9z"/>'
        '<circle cx="12" cy="10" r="1.6"/>'
        '<path d="M8.5 15c-2 .5-3 2-3.5 4.5 2.5-.5 4-1.5 4.5-3.5"/>'
        '<path d="M15.5 15c2 .5 3 2 3.5 4.5-2.5-.5-4-1.5-4.5-3.5"/>'
        '</svg>'
    ),
    "users": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="9" cy="8" r="3"/>'
        '<path d="M3.5 19c0-3 2.5-5.5 5.5-5.5s5.5 2.5 5.5 5.5"/>'
        '<circle cx="17" cy="8.5" r="2.3"/>'
        '<path d="M15 13.8c2.5.2 4.5 2.3 5.5 5"/>'
        '</svg>'
    ),
    "shield": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M12 3l7 3v5.5c0 4.5-3 8-7 9.5-4-1.5-7-5-7-9.5V6l7-3z"/>'
        '<path d="M9 12l2 2 4-4.5"/>'
        '</svg>'
    ),
    "landmark": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M2.5 10.5L12 4l9.5 6.5z"/>'
        '<path d="M4.5 21V10.5M9 21V10.5M15 21V10.5M19.5 21V10.5"/>'
        '<path d="M3 21h18"/>'
        '</svg>'
    ),
    "book": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M6 3.5C4.9 3.5 4 4.4 4 5.5v14c0 1.1.9 2 2 2h11.5V5.5c0-1.1-.9-2-2-2H6z"/>'
        '<path d="M8 8h6M8 11.5h6"/>'
        '</svg>'
    ),
    "share": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="18" cy="5" r="2.5"/><circle cx="6" cy="12" r="2.5"/><circle cx="18" cy="19" r="2.5"/>'
        '<path d="M8.2 10.8l7.6-4.4M8.2 13.2l7.6 4.4"/>'
        '</svg>'
    ),
    "megaphone": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M3 11v2a2 2 0 0 0 2 2h1l4 4V5L6 9H5a2 2 0 0 0-2 2z"/>'
        '<path d="M15 8a3 3 0 0 1 0 8"/>'
        '<path d="M18 5a7 7 0 0 1 0 14"/>'
        '</svg>'
    ),
    "tag": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M20.6 13.4 11 3.8A2 2 0 0 0 9.6 3H4.5A1.5 1.5 0 0 0 3 4.5v5.1a2 2 0 0 0 .6 1.4l9.6 9.6a2 2 0 0 0 2.8 0l4.6-4.6a2 2 0 0 0 0-2.6z"/>'
        '<circle cx="7.5" cy="7.5" r="1.3"/>'
        '</svg>'
    ),
}

QUIZ_ICON_SVGS["leaf"] = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" '
    'stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M5 19c0-8 5-13 15-14-1 10-6 15-14 15"/>'
    '<path d="M5 19c3-4 6-7 10-9"/>'
    '</svg>'
)
QUIZ_ICON_SVGS["flame"] = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" '
    'stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M12 3c1 3 5 5.5 5 10a5 5 0 0 1-10 0c0-2.5 1.5-4 2.5-5 .3 1.6 1 2.5 2 3 .5-2.5-.5-5.5.5-8z"/>'
    '<path d="M10 21h4"/>'
    '</svg>'
)

# 2026-12-08 (user: "quiz ke saare page ka look ek jaisa" -> fix all): every quiz has its own tag/icon and its own
# eyebrow on the landing page (was "Government Scheme · Knowledge Test" on every quiz). Eyebrows are {% ui %} strings
# in languages/ui_strings.json.
QUIZ_LIST_CARD_META = {
    # No "subtitle" here -- quiz.title is already descriptive enough on its
    # own, so appending a second subtitle line just duplicated the same text.
    "government-welfare-schemes": {"icon": "landmark", "tag": "Yojana", "accent": "#35d67f", "eyebrow": "Government Scheme · Knowledge Test"},
    "shg-training-quiz": {"icon": "users", "tag": "SHG", "accent": "#ffd75e", "eyebrow": "Self-Help Groups · Knowledge Test"},
    "cyber-security": {"icon": "shield", "tag": "Cyber", "accent": "#5eb8ff", "eyebrow": "Cyber Safety · Knowledge Test"},
    "yuvakendra-need-assessment-planning-document-for-startup": {"icon": "rocket", "tag": "Startup", "accent": "#ff9d6e", "eyebrow": "Entrepreneurship · Knowledge Test"},
    "branding-and-marketing": {"icon": "megaphone", "tag": "Marketing", "accent": "#a78bfa", "eyebrow": "Business Skills · Knowledge Test"},
    "pricing-strategies-and-standards": {"icon": "tag", "tag": "Pricing", "accent": "#f472b6", "eyebrow": "Business Skills · Knowledge Test"},
    "bio-enzyme-training-quiz": {"icon": "leaf", "tag": "Bio-Enzyme", "accent": "#7bd88f", "eyebrow": "Livelihood Skills · Knowledge Test"},
    "candle-making-training-quiz": {"icon": "flame", "tag": "Candle", "accent": "#ffb454", "eyebrow": "Livelihood Skills · Knowledge Test"},
    "business-plan": {"icon": "rocket", "tag": "Business Plan", "accent": "#ff9d6e", "eyebrow": "Business Skills · Knowledge Test"},
    "bookkeeping": {"icon": "book", "tag": "Bookkeeping", "accent": "#4fd1b8", "eyebrow": "Self-Help Groups · Knowledge Test"},
    "social-media-use": {"icon": "share", "tag": "Social Media", "accent": "#7aa2ff", "eyebrow": "Digital Literacy · Knowledge Test"},
}
QUIZ_LIST_CARD_DEFAULT = {"icon": "book", "tag": "Quiz", "accent": "#c9a227", "eyebrow": "Training · Knowledge Test"}


class QuizListView(View):
    """Public, no-login quiz listing -- data-driven replacement for the
    React SPA's own /quizzes card grid (which showed uploaded banner
    images, a stale '0 min' badge, and full question-bank sizes instead
    of the actual per-attempt sample size). Reuses the same
    questions_per_attempt/MARKS_PER_QUESTION logic as QuizLandingView so
    the numbers shown here always match what the landing page promises."""

    def get(self, request):
        # Logged-in participants: which of these quizzes they've already
        # completed, so the card can show "Completed" + their score instead
        # of "Start Quiz" -- QuizTakeView already redirects a one_attempt_only
        # quiz straight to the old result if they click in anyway, this just
        # makes that lock visible *before* the click instead of a surprise
        # after it. is_demo=False for the same reason as MyResultsView: a
        # stale/timed-out attempt auto-closed by _get_or_create_attempt was
        # never really "completed" by the participant.
        my_attempts_by_quiz = {}
        if request.user.is_authenticated:
            my_attempts = (
                QuizAttempt.objects.filter(user=request.user, completed_at__isnull=False, is_demo=False)
                .order_by("quiz_id", "-completed_at")
            )
            for a in my_attempts:
                my_attempts_by_quiz.setdefault(a.quiz_id, a)
        # Unfinished attempts -> card shows "Adhoora" + "Complete" button
        # (same rule as the site-wide reminder strip, quizzes/reminder.py).
        from .reminder import pending_quizzes
        pending_by_quiz = {p["quiz"].id: p for p in pending_quizzes(request.user)}

        lang = clean_language(quiz_lang_pref(request))
        quizzes = []
        for quiz in Quizzes.objects.filter(status=True).order_by("id"):
            if not quiz.is_live:
                continue
            meta = QUIZ_LIST_CARD_META.get(quiz.slug, QUIZ_LIST_CARD_DEFAULT)
            question_count = min(quiz.questions_per_attempt, quiz.questions.count())
            # strip_tags() alone leaves entities like "&amp;" as literal
            # text, which autoescaping then re-escapes on render (visible
            # as "&amp;" on the page) -- unescape() first so what's left
            # is plain text with real "&" characters for autoescape to
            # handle correctly, exactly once.
            # 2026-12-08: the card shows the quiz's own intro line, not the Instructions block (same on every quiz)
            _d = re.sub(r"(?is)<p>\s*<strong>\s*Instructions:?\s*</strong>\s*</p>\s*<ul>.*?</ul>", " ", quiz.description_for(lang) or "")
            short_desc = " ".join(html.unescape(strip_tags(_d.replace("</p>", "</p> ").replace("</li>", "</li> "))).split())
            short_desc = Truncator(short_desc.strip()).chars(140)
            my_attempt = my_attempts_by_quiz.get(quiz.id)
            quizzes.append({
                "quiz": quiz,
                "title": quiz.title_for(lang),   # 2026-12-10: card in the chosen language
                "icon_svg": QUIZ_ICON_SVGS[meta["icon"]],
                "tag": meta["tag"],
                # 2026-12-08: colour = the quiz's Uplift programme (thematic area); topic accent only as fallback
                "accent": (quiz.programme_info or {}).get("color") or meta["accent"],
                "programme": quiz.programme_info,
                "question_count": question_count,
                "total_marks": question_count * MARKS_PER_QUESTION,
                "short_desc": short_desc,
                # Same PER_QUESTION_SECONDS the actual quiz-take timer uses
                # (not a separate guess), so this can never drift out of
                # sync with the real per-question countdown.
                "estimated_minutes": round(question_count * PER_QUESTION_SECONDS / 60),
                # Only actually "locked" if the quiz itself is one-attempt AND
                # that attempt was a PASS -- a repeatable quiz still shows the
                # participant's last score but Start Quiz stays live, and so
                # does a one-attempt quiz someone previously failed (see the
                # matching passed-only check in QuizTakeView.get).
                "my_attempt": my_attempt,
                "locked": bool(my_attempt) and my_attempt.passed and quiz.one_attempt_only,
                "pending": pending_by_quiz.get(quiz.id),
            })
        # 2026-12-08: grouped by Uplift programme (same colours together), then the old order; filter chips on top
        order = list(Quizzes.PROGRAMMES)
        quizzes.sort(key=lambda it: order.index(it["programme"]["key"]) if it["programme"] else len(order))
        programmes = []
        for key in order:
            n = sum(1 for it in quizzes if it["programme"] and it["programme"]["key"] == key)
            if n:
                programmes.append(dict(Quizzes.PROGRAMMES[key], key=key, name=dict(Quizzes.PROGRAMME_CHOICES)[key], count=n))
        # 2026-12-11 SEO: title/description/canonical/hreflang per language + CollectionPage/ItemList data
        from . import seo as qseo
        _lp = reverse("quiz_list")
        _items = [(it["title"], qseo.page_url(reverse("quiz_landing", kwargs={"slug": it["quiz"].slug}), lang))
                  for it in quizzes]
        seo = {"title": qseo.list_title(lang), "desc": qseo.LIST_DESC.get(lang, qseo.LIST_DESC["en"]),
               "canonical": qseo.page_url(_lp, lang), "alternates": qseo.alternates(_lp, [c for c, _ in QUIZ_LANGS])}
        seo["jsonld"] = qseo.list_jsonld(name=seo["title"], desc=seo["desc"], url=seo["canonical"], items=_items)
        return render(request, "custom_admin/quizzes/quiz_list.html", {
            "seo": seo,
            "quizzes": quizzes,
            "programmes": programmes,
            "is_authenticated": request.user.is_authenticated,
            # Only the top banner is bilingual so far (2026-11-05).
            "lang": lang,
            "quiz_langs": QUIZ_LANGS,
            "lang_chosen": quiz_lang_chosen(request),
            "per_question_seconds": PER_QUESTION_SECONDS,
        })


class QuizLandingView(View):
    """Public, no login required -- this is the ONLY URL ever put into a
    WhatsApp/QR/social share. Reads ?src=, stashes it in session so
    QuizTakeView can attribute the eventual attempt, and carries Open Graph
    tags so WhatsApp's link-preview crawler (not logged in, so it can only
    ever see this page) shows a real title/image instead of a bare URL."""

    def get(self, request, slug):
        quiz = get_object_or_404(Quizzes, slug=slug, status=True)

        src = clean_source(request.GET.get("src", "direct"))
        request.session[_source_session_key(quiz.id)] = src

        share_url = request.build_absolute_uri(reverse("quiz_landing", kwargs={"slug": quiz.slug}))
        # 2026-12-09: real quiz picture if there is one, else the drawn 1200x630 share picture (share_image.py)
        from .share_image import has_real_image
        og_image = (request.build_absolute_uri(quiz.image.url) if has_real_image(quiz)
                    else request.build_absolute_uri(reverse("quiz_share_image", kwargs={"slug": quiz.slug})))
        whatsapp_text = f"Try the \"{quiz.title}\" quiz on Sahyog Setu: {share_url}?src=whatsapp"
        # 2026-12-09: Google description = first paragraph of the quiz description, without the instructions list
        import re as _re
        from django.utils.html import strip_tags as _strip
        _first = _re.split(r"(?i)</p>|<br\s*/?>|<ul|<ol|instructions\s*:", quiz.description or "", maxsplit=1)[0]
        seo_desc = " ".join(_strip(_first).split())[:155] or f"Free {quiz.title} quiz on Sahyog Setu with a certificate."

        # How many questions THIS attempt will actually contain, not the
        # size of the full bank -- quiz.questions.count() (e.g. 100) was
        # shown here before, but QuizTakeView only ever samples
        # questions_per_attempt (e.g. 10), so the old number promised
        # far more than the quiz actually delivers.
        question_count = min(quiz.questions_per_attempt, quiz.questions.count())

        available_languages, translated_codes = available_languages_for(quiz)

        # 2026-12-08 (user "sab karo"): no ?lang= -> the visitor's own language: the site language they picked
        # (ss_lang cookie), else the phone/browser language, when this quiz is translated into it.
        # 2026-12-10: one language for the whole quiz section (quiz_lang_pref: link > /quizzes/ choice > site > phone)
        lang = clean_language(quiz_lang_pref(request, allowed=set(translated_codes)))
        if lang != "en" and lang not in translated_codes:
            lang = "en"

        # Built here (not in the template) so the ?lang= carries through to
        # Start Quiz correctly encoded even when nested inside next= for the
        # logged-out case -- letting the template hand-assemble a query
        # string inside another query string is exactly how that kind of
        # link quietly breaks.
        take_url = reverse("quiz_take", kwargs={"quiz_id": quiz.id}) + f"?lang={lang}"
        # 2026-12-11 SEO: each language version is its own page for search (title/description/canonical/hreflang)
        from . import seo as qseo
        _first = _re.split(r"(?i)</p>|<br\s*/?>|<ul|<ol|instructions\s*:|निर्देश", quiz.description_for(lang) or "", maxsplit=1)[0]
        seo_desc = " ".join(_strip(_first).split())[:155] or seo_desc
        _path = reverse("quiz_landing", kwargs={"slug": quiz.slug})
        _prog = (quiz.programme_info or {}).get("name", "")
        seo = {
            "title": qseo.quiz_title(quiz.title_for(lang), lang),
            "canonical": qseo.page_url(_path, lang),
            "alternates": qseo.alternates(_path, translated_codes),
            "jsonld": qseo.quiz_jsonld(name=quiz.title_for(lang), desc=seo_desc, url=qseo.page_url(_path, lang),
                                       image=og_image, langs=["en"] + [c for c in translated_codes if c != "en"],
                                       programme=_prog, question_count=question_count,
                                       list_url=qseo.page_url(reverse("quiz_list"), lang)),
        }
        # Pre-training test link (trainer shares <landing>?mode=pre before
        # the training) -- only when the quiz has it switched on.
        is_pretest = request.GET.get("mode") == "pre" and quiz.pretest_enabled
        if is_pretest:
            take_url += "&mode=pre"
        login_url = f"{reverse('login')}?next={urllib.parse.quote(take_url)}"

        # Trainer/Training (user-requested: let a participant say which
        # training they attended before this quiz, and let each trainer
        # later see only outcomes tied to THEIR OWN sessions -- see
        # Training's own docstring and TrainerDashboardView). Listed here,
        # newest first, so a trainer who just set up today's batch sees it
        # offered to participants right away.
        trainings = list(Training.objects.filter(quiz=quiz).order_by("-created_at").values("id", "name"))
        # 2026-12-09: tell a returning participant about their unfinished attempt right on this page
        from .reminder import pending_quizzes
        pending = next((p for p in pending_quizzes(request.user) if p["quiz"].id == quiz.id), None)

        return render(request, "custom_admin/quizzes/quiz_landing.html", {
            "quiz": quiz,
            "share_url": share_url,
            "whatsapp_text": whatsapp_text,
            "og_image": og_image,
            "question_count": question_count,
            "total_marks": question_count * MARKS_PER_QUESTION,
            # Same constant the quiz-take timer uses -- the chip was a
            # hard-coded "20s" left over from before the timer became 35s.
            "per_question_seconds": PER_QUESTION_SECONDS,
            "take_url": take_url,
            "login_url": login_url,
            "lang": lang,
            "languages": available_languages,
            "lang_chosen": quiz_lang_chosen(request),
            "quiz_title": quiz.title_for(lang),
            "quiz_description": quiz.description_for(lang),
            "eyebrow": QUIZ_LIST_CARD_META.get(quiz.slug, QUIZ_LIST_CARD_DEFAULT)["eyebrow"],
            "trainings": trainings,
            "is_pretest": is_pretest,
            "short_count": SHORT_QUIZ_QUESTIONS if question_count > SHORT_QUIZ_QUESTIONS else 0,
            "pending": pending,
            "seo_desc": seo_desc,
            "seo": seo,
            "champ": __import__("quizzes.champion", fromlist=["strings"]).strings(lang),
            "round_mix": round_mix(quiz, lang),
            "fifty_note": "" if is_pretest else quiz_ui_strings(lang)["fifty_once"],
            "beat_text": (quiz_ui_strings(lang)["challenge_banner"].replace("{p}", str(clean_beat(request.GET.get("beat"))))
                          if clean_beat(request.GET.get("beat")) and not is_pretest else ""),
            "focus_opts": focus_options(quiz, lang) if question_count > SHORT_QUIZ_QUESTIONS else [],
        })


def round_mix(quiz, lang):
    """2026-12-09: what one full round will contain, for the landing page ('10 easy, 9 medium ...').
    Same targets as mixed_question_sample; the real counts can differ by one or two if a level runs short."""
    bank = list(quiz.questions.values_list("id", "difficulty", "practical"))
    n = min(quiz.questions_per_attempt, len(bank))
    if not n:
        return []
    have = Counter(b[1] for b in bank)
    strings = quiz_ui_strings(lang)
    out = [{"key": lv, "label": strings["lvl_" + lv], "n": min(round(n * share), have.get(lv, 0))}
           for lv, share in DIFFICULTY_SHARE]
    prac = min(sum(1 for b in bank if b[2]), -(-n // 4))
    if prac:
        out.append({"key": "practical", "label": strings["lvl_practical"], "n": prac})
    return [o for o in out if o["n"]]


def focus_options(quiz, lang):
    bank = list(quiz.questions.values_list("id", "difficulty", "practical"))
    strings = quiz_ui_strings(lang)
    return [{"key": f, "label": strings["lvl_" + f]} for f in ("easy", "hard", "practical")
            if len(focus_filter(bank, f)) >= 3]


@staff_member_required(login_url="adminLogin")
def quiz_qr_code(request, slug):
    """PNG QR code of the public landing page URL, tagged ?src=qr, for
    field staff to print for village meetings / SHG training sessions.
    Uses reportlab's QR encoder to build the module matrix (already a
    dependency for certificate generation), then rasterizes it with Pillow
    directly -- reportlab's own PNG renderer (renderPM) needs a rlPyCairo
    or compiled _rl_renderPM backend that isn't installed in this
    environment, and Pillow is already a hard dependency (see imaging.py),
    so this needs no new package either way."""
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from PIL import Image, ImageDraw

    quiz = get_object_or_404(Quizzes, slug=slug)
    # 2026-12-04 (user: "scan karo quiz do"): the QR opens the no-login start page (name + details first)
    target_url = request.build_absolute_uri(reverse("quiz_go", kwargs={"slug": quiz.slug}))

    widget = QrCodeWidget(target_url)
    widget.qr.make()
    matrix = widget.qr.modules
    module_count = widget.qr.moduleCount

    scale = 10
    border = 4  # quiet zone, per QR spec minimum
    size = (module_count + border * 2) * scale
    img = Image.new("RGB", (size, size), "white")
    draw = ImageDraw.Draw(img)
    for row in range(module_count):
        for col in range(module_count):
            if matrix[row][col]:
                x0, y0 = (col + border) * scale, (row + border) * scale
                draw.rectangle([x0, y0, x0 + scale - 1, y0 + scale - 1], fill="black")

    buf = BytesIO()
    img.save(buf, format="PNG")
    response = HttpResponse(buf.getvalue(), content_type="image/png")
    response["Content-Disposition"] = f'inline; filename="quiz-{quiz.slug}-qr.png"'
    return response


@method_decorator(login_required, name='dispatch')
class QuizTakeView(View):

    def get(self, request, quiz_id):
        quiz = get_object_or_404(Quizzes, id=quiz_id, status=True)

        if not quiz.is_live:
            messages.error(request, "This quiz is not available right now.")
            return redirect("/")

        # is_demo=False here too -- a seeded demo row must never count toward
        # a real participant's one-attempt limit or their displayed average.
        completed_attempts = QuizAttempt.objects.filter(quiz=quiz, completed_at__isnull=False, is_demo=False)

        # Pre-training test (2026-11-05): same quiz, kind="pre", never
        # counted as a real attempt (QuizAttempt.objects hides it). Only
        # once per person, and only BEFORE their real attempt -- after it,
        # a "before training" score would mean nothing.
        is_pretest = request.GET.get("mode") == "pre" and quiz.pretest_enabled
        if is_pretest:
            done_pre = QuizAttempt.all_objects.filter(
                kind=QuizAttempt.KIND_PRE, user=request.user, quiz=quiz, completed_at__isnull=False, is_demo=False
            ).order_by("-completed_at").first()
            if done_pre:
                return redirect("quiz_result", pk=done_pre.id)
            if completed_attempts.filter(user=request.user).exists():
                messages.info(request, "You have already taken this quiz, so the before-training test is closed for you.")
                return redirect("quiz_list")

        want_short, untimed = play_options(request)
        bank_size = quiz.questions.count()
        is_short = (not is_pretest and want_short
                    and min(quiz.questions_per_attempt, bank_size) > SHORT_QUIZ_QUESTIONS)

        if quiz.one_attempt_only and not is_pretest and not is_short:
            existing = completed_attempts.filter(user=request.user).order_by('-completed_at').first()
            # Only a PASSED attempt locks retakes -- one_attempt_only exists
            # to stop someone re-rolling for a better score/another
            # certificate once they've already passed, not to permanently
            # lock out someone who failed. Blocking on any completed attempt
            # regardless of pass/fail meant "Try Again" on the result page
            # just redirected back to the same failed result forever.
            if existing and existing.passed:
                return redirect("quiz_result", pk=existing.id)

        lang = clean_language(request.GET.get("lang", "en"))

        # Which training (if any) the participant said they attended --
        # ?training=<Training id> from the landing page's dropdown (a real
        # FK match, scoped to THIS quiz so one quiz's training id can't be
        # misapplied to another), or free-text ?training_other= when they
        # picked "Other"/typed their own instead of picking from the list.
        # Resolved here (not inside _get_or_create_attempt) so an invalid/
        # stale id just silently falls through to "no training" rather
        # than ever raising -- same tolerance clean_language already
        # applies to a bad ?lang=.
        training_obj = None
        raw_training_id = request.GET.get("training")
        if raw_training_id:
            try:
                training_obj = Training.objects.filter(id=int(raw_training_id), quiz=quiz).first()
            except (TypeError, ValueError):
                training_obj = None
        training_other = "" if training_obj else request.GET.get("training_other", "").strip()[:255]

        attempt = self._get_or_create_attempt(
            request, quiz, lang, training_obj, training_other,
            kind=QuizAttempt.KIND_PRE if is_pretest else (QuizAttempt.KIND_SHORT if is_short else QuizAttempt.KIND_MAIN),
            untimed=untimed, focus=play_focus(request) if is_short else "",
        )

        # Resolve against attempt.question_ids -- NEVER request.session.
        # gunicorn restarts, session expiry, and a second browser tab all
        # destroy session state mid-quiz; this row survives all three.
        # IDs that no longer resolve (admin deleted the question mid-attempt
        # via EditQuizView) are simply skipped here -- quiz_submit excludes
        # them from total_questions too, never counts them wrong.
        questions_by_id = Questions.objects.in_bulk(attempt.question_ids)
        questions = [questions_by_id[qid] for qid in attempt.question_ids if qid in questions_by_id]

        # Already-saved answers, so a resumed attempt (crash/reload/new tab)
        # shows correct palette state on first paint, not just after JS runs.
        existing_answers = dict(
            attempt.responses.exclude(question_id__isnull=True).values_list("question_id", "selected_option")
        )

        # Server is the only clock. remaining_seconds here is the whole-
        # attempt safety budget backing quiz_answer's server-side rejection
        # below, NOT what drives the client's visible countdown any more --
        # the client now runs its own fixed 30s-per-question timer (see
        # quiz_take.html), reset locally on every question change.
        elapsed = (timezone.now() - attempt.started_at).total_seconds()
        remaining_seconds = max(0, attempt_budget(attempt) - int(elapsed))

        avg_percentage = completed_attempts.aggregate(avg=Avg('percentage'))['avg'] or 0

        # Forward-only + one-shot answers (see quiz_answer) mean an already-
        # answered question is never shown again -- resume at the first
        # question that has no saved response yet, not always index 0,
        # otherwise reloading mid-quiz would strand the participant back on
        # a locked, already-answered Q1.
        resume_index = next(
            (i for i, q in enumerate(questions) if q.id not in existing_answers),
            len(questions),
        )

        # Question text/options travel to the client (needed to render the
        # gamified single-card UI without a full-page reload per question),
        # but correct_option/explanation never do -- those only ever come
        # back from quiz_answer(), after an answer for that specific
        # question is already locked in, same secure boundary as before.
        quiz_data = {
            "attemptId": attempt.id,
            "answerUrl": reverse("quiz_answer", kwargs={"quiz_id": quiz.id}) + (
                "?mode=pre" if is_pretest else ("?mode=short" if attempt.kind == QuizAttempt.KIND_SHORT else "")),
            "isPretest": is_pretest,
            "isShort": attempt.kind == QuizAttempt.KIND_SHORT,
            "untimed": attempt.untimed,
            # 0 = no visible timer (relaxed play); the server still has a generous budget (attempt_budget)
            "perQuestionSeconds": 0 if attempt.untimed else PER_QUESTION_SECONDS,
            "resumeIndex": resume_index,
            # 2026-12-09: one 50-50 help per attempt (not in the before-training test)
            "fiftyUrl": "" if is_pretest else reverse("quiz_fifty", kwargs={"quiz_id": quiz.id}) + (
                "?mode=short" if attempt.kind == QuizAttempt.KIND_SHORT else ""),
            "fiftyQid": attempt.fifty_qid,
            "fiftyHide": fifty_hidden_positions(attempt, attempt.fifty_qid) if attempt.fifty_qid else [],
            "strings": quiz_ui_strings(attempt.language),
            "questions": [
                {
                    "id": q.id,
                    "text": q.text_for(attempt.language),
                    "level": q.difficulty,
                    "image": q.image.url if q.image else "",
                    "practical": q.practical,
                    "options": (lambda o: [o[n] for n in option_order(attempt, q.id)])(dict(q.options_for(attempt.language))),
                    # 2026-12-12 (CEO: quiz audio should sound like a real Indian voice): recorded IndicF5 clips when made
                    "voice": (lambda v: {"q": v["q"], "o": [v["o"][n] for n in option_order(attempt, q.id)]} if v else None)(_qvoice(q, attempt.language)),
                }
                for q in questions
            ],
            "voiceLines": _qvoice_lines(attempt.language),
        }

        available_languages, _ = available_languages_for(quiz)

        return render(request, "custom_admin/quizzes/quiz_take.html", {
            "quiz": quiz,
            "attempt": attempt,
            "questions": questions,
            "existing_answers": existing_answers,
            "total_questions": len(questions),
            "remaining_seconds": remaining_seconds,
            "completed_count": completed_attempts.count(),
            "avg_percentage": round(avg_percentage, 1),
            "quiz_data": quiz_data,
            "lang": attempt.language,
            "languages": available_languages,
            "is_pretest": is_pretest,
            "is_short": attempt.kind == QuizAttempt.KIND_SHORT,
            "untimed": attempt.untimed,
            "per_question_seconds": PER_QUESTION_SECONDS,
        })

    def _get_or_create_attempt(self, request, quiz, lang="en", training=None, training_other="", kind="main", untimed=False, focus=""):
        # Reusing an in-progress attempt (rather than always creating a new
        # one) is what makes the timer un-resettable by just reloading the
        # page, AND is what makes a resubmit idempotent later in
        # quiz_submit -- there's only ever one live row per (user, quiz).
        #
        # That guarantee is enforced by QuizAttempt.live_lock's real unique
        # constraint (see the field's docstring for why it's this and not a
        # Meta.UniqueConstraint(condition=...) -- MySQL doesn't support
        # conditional unique constraints, so that declaration would silently
        # create nothing). The .filter().first() below is just a fast-path
        # read for the common case; live_lock's uniqueness is what actually
        # stops two simultaneous taps on "Start Quiz" from both
        # succeeding.
        live = QuizAttempt.all_objects.filter(kind=kind, user=request.user, quiz=quiz, completed_at__isnull=True)
        attempt = live.first()

        # An incomplete attempt whose own time budget has already run out
        # (abandoned tab, browser crash, or the participant simply never
        # came back) was being resumed here unconditionally -- reloading
        # attempt.started_at from hours/days ago, so elapsed already exceeds
        # the budget and quiz_answer rejects the very first answer as
        # time_up (403). The client correctly treats time_up as terminal
        # and finishes immediately, which reads as the whole quiz being
        # broken: every attempt instantly fails on question one. Close the
        # stale row out here (is_demo=True so it never counts against
        # one_attempt_only, certificates, or the average-score stat -- same
        # exclusion seeded/demo rows already get) to free live_lock, then
        # fall through and create a genuinely fresh attempt below.
        if attempt:
            if (timezone.now() - attempt.started_at).total_seconds() > attempt_budget(attempt):
                attempt.completed_at = timezone.now()
                attempt.is_demo = True
                # Same release quiz_submit does on a normal finish (see
                # below) -- live_lock is a real unique column that isn't
                # freed just by setting completed_at, so skipping this
                # would leave the stale row still holding "{user}_{quiz}"
                # and the create() below would IntegrityError right away.
                attempt.live_lock = None
                attempt.save(update_fields=["completed_at", "is_demo", "live_lock"])
                attempt = None

        # A resumed attempt kept its ORIGINAL locked language regardless of
        # what the landing page's dropdown was just showing/set to, which
        # reads as "language selector doesn't do anything" -- reload the
        # landing page after starting a Hindi attempt, it still defaults to
        # showing English, but clicking Start/Continue silently dropped you
        # right back into Hindi. take_url always threads the landing page's
        # current lang through as ?lang=... (see QuizLandingView.get), so
        # arriving here with a different lang than the attempt's is always
        # a genuine, explicit choice, not incidental -- safe to honor it:
        # remaining unanswered questions render fresh via text_for(attempt.
        # language) every time anyway, nothing about already-answered ones
        # (frozen in their QuestionResponse snapshots) changes retroactively.
        if attempt and untimed and not attempt.untimed:
            attempt.untimed = True
            attempt.save(update_fields=["untimed"])
        if attempt and attempt.language != lang:
            attempt.language = lang
            attempt.save(update_fields=["language"])

        created = False

        if not attempt:
            try:
                with transaction.atomic():
                    attempt = QuizAttempt.objects.create(
                        user=request.user, quiz=quiz, kind=kind,
                        # pre-tests get their own lock so they never collide with a real attempt
                        live_lock={QuizAttempt.KIND_PRE: "pre_", QuizAttempt.KIND_SHORT: "short_"}.get(kind, "") + f"{request.user.id}_{quiz.id}",
                        untimed=bool(untimed),
                        source=clean_source(request.session.get(_source_session_key(quiz.id), "direct")),
                        language=lang,
                        # Set once, at creation, same as source above -- a
                        # resumed attempt keeps whatever training it was
                        # first created with regardless of what the
                        # landing page shows on a later reload (unlike
                        # language just above, which a participant can
                        # deliberately switch mid-resume -- there's no
                        # equivalent "switch training" UI, so there's
                        # nothing for a later value here to mean).
                        training=training,
                        training_other_text=training_other,
                        # Staff/admin accounts taking a quiz (testing a fix,
                        # spot-checking a new question set, etc.) is real
                        # activity but not a real PARTICIPANT -- several
                        # places already assumed this was excluded via
                        # is_demo (see the stats-bar comment in EditQuizView),
                        # but nothing ever actually set it, so admin test
                        # attempts sat in is_demo=False and quietly counted
                        # toward real participant lists/analytics.
                        is_demo=request.user.is_staff,
                    )
                    created = True
            except IntegrityError:
                # Someone else's concurrent request won the race and holds
                # live_lock for this (user, quiz) pair right now -- re-fetch
                # their row instead of erroring out.
                attempt = live.get()

        # A short (practice) round not yet answered is re-drawn each time, so a newly chosen
        # "practise only" level takes effect even if an earlier short round was left open.
        redraw = (not created and attempt.kind == QuizAttempt.KIND_SHORT and attempt.question_ids
                  and not attempt.responses.exists())
        if created or not attempt.question_ids or redraw:
            bank = list(quiz.questions.values_list("id", "difficulty", "practical"))
            sample_size = min(quiz.questions_per_attempt, len(bank))
            if attempt.kind == QuizAttempt.KIND_SHORT:
                sample_size = min(SHORT_QUIZ_QUESTIONS, sample_size)
                picked = focus_filter(bank, focus)
                if focus and len(picked) >= 3:
                    bank, sample_size = picked, min(SHORT_QUIZ_QUESTIONS, len(picked))
            attempt.question_ids = mixed_question_sample(bank, sample_size)
            attempt.save(update_fields=["question_ids"])

        return attempt


# 2026-12-09: every round mixes easy, medium and hard questions (about
# 40/35/25) and always carries real-life practical questions (about one in
# four, capped by what the bank has). Order is shuffled so levels are mixed.
DIFFICULTY_SHARE = (("easy", 0.40), ("medium", 0.35), ("hard", 0.25))


def mixed_question_sample(bank, n):
    """bank: [(id, difficulty, practical)] -> list of n ids."""
    if not bank or n <= 0:
        return []
    rng = random.Random()
    pool = list(bank)
    rng.shuffle(pool)
    practical = [b for b in pool if b[2]]
    chosen = practical[: min(len(practical), -(-n // 4))]
    left = [b for b in pool if b not in chosen]
    for level, share in DIFFICULTY_SHARE:
        want = round(n * share) - sum(1 for b in chosen if b[1] == level)
        take = [b for b in left if b[1] == level][: max(0, want)]
        chosen += take
        left = [b for b in left if b not in take]
    chosen = chosen[:n]
    chosen += left[: n - len(chosen)]
    rng.shuffle(chosen)
    return [b[0] for b in chosen]


# 2026-11-05: options are shown in a different order per attempt. Before
# this every quiz showed option 1..4 as authored, and most answer keys sat on
# one position (Yuvakendra 71/100 on option 1, Candle/Cyber 16/25 on option
# 2), so guessing the usual slot passed people. The order is a pure function
# of (attempt, question) -- nothing stored, the same on every reload/resume.
# Everything saved stays in the AUTHORED numbering (selected_option /
# correct_option), so results, analytics and exports are unchanged; only
# quiz_take's payload and quiz_answer's in/out are mapped. Attempts started
# before the cut-over keep the authored order so a page already open in
# someone's browser doesn't get its answers mis-mapped.
import datetime as _dt
OPTION_SHUFFLE_FROM = _dt.datetime(2026, 11, 5, 16, 50, tzinfo=_dt.timezone.utc)


def _qvoice(q, lang):
    try:
        from .voice import question_voice
        return question_voice(q, lang)
    except Exception:
        return None


def _qvoice_lines(lang):
    try:
        from .voice import lines_for
        return {k: v for k, v in lines_for(lang).items() if k.startswith("opt")}
    except Exception:
        return {}


def option_order(attempt, question_id):
    """Authored option numbers in the order this attempt shows them."""
    order = [1, 2, 3, 4]
    if attempt.started_at and attempt.started_at >= OPTION_SHUFFLE_FROM:
        random.Random(f"sq-opt:{attempt.id}:{question_id}").shuffle(order)
    return order


@login_required
def quiz_answer(request, quiz_id):
    """Per-question answer, called via fetch() the instant the participant
    picks an option (or a question times out/is skipped) -- NOT at final
    submit (quiz_submit reads no client answers at all; everything
    scoreable is already here). Also the ONLY place correct_option/
    explanation are ever revealed to the client, and only for the one
    question just answered -- the gamified UI shows an immediate right/
    wrong reveal, so this response carries isCorrect/correctOption/
    explanation back down.

    One-shot, not update_or_create: the new UI locks a question's options
    the instant it's answered (no "change your mind" affordance left on
    the client), so the server enforces the same rule -- otherwise, since
    this endpoint now echoes back whether an answer was correct, a client
    that ignored its own UI lock could brute-force every question by
    POSTing each option in turn and reading isCorrect. First answer for a
    question is final; a repeat POST just replays the original result
    instead of erroring, so a network retry after a dropped response is
    harmless."""
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "post_required"}, status=405)

    quiz = get_object_or_404(Quizzes, id=quiz_id, status=True)
    kind = attempt_kind_from(request)
    attempt = QuizAttempt.all_objects.filter(kind=kind, user=request.user, quiz=quiz, completed_at__isnull=True).first()
    if not attempt:
        return JsonResponse({"ok": False, "error": "no_active_attempt"}, status=409)
    # A before-training test never reveals right/wrong or the answer --
    # otherwise people would simply learn the answers for the real quiz.
    pre_reply = {"ok": True, "recorded": True, "isCorrect": None, "correctOption": None, "explanation": ""}

    # Server is the only clock -- reject anything POSTed after time's up.
    # Budget is per-attempt question count * PER_QUESTION_SERVER_BUDGET,
    # matching the client's fixed 30s-per-question pacing (not quiz.quiz_time,
    # which no longer drives timing -- see PER_QUESTION_SECONDS above).
    # (quiz_submit re-derives elapsed time independently too; this is just
    # the earliest point an over-time answer can be caught.)
    elapsed = (timezone.now() - attempt.started_at).total_seconds()
    if elapsed > attempt_budget(attempt):
        return JsonResponse({"ok": False, "error": "time_up"}, status=403)

    try:
        question_id = int(request.POST.get("question_id", ""))
    except (TypeError, ValueError):
        return JsonResponse({"ok": False, "error": "bad_question_id"}, status=400)

    # Must be a question actually sampled for THIS attempt -- closes off
    # answering something that was never assigned to this participant.
    if question_id not in attempt.question_ids:
        return JsonResponse({"ok": False, "error": "not_in_attempt"}, status=400)

    question = Questions.objects.filter(id=question_id, quiz=quiz).first()
    if not question:
        # Deleted mid-attempt by EditQuizView -- nothing to score against.
        # Told to the client so it can grey that palette slot instead of
        # silently failing or retrying forever.
        return JsonResponse({"ok": False, "error": "question_deleted"}, status=410)

    existing = QuestionResponse.objects.filter(attempt=attempt, question=question).first()
    if existing and kind == QuizAttempt.KIND_PRE:
        return JsonResponse(pre_reply)
    if existing:
        return JsonResponse({
            "ok": True,
            "isCorrect": existing.is_correct,
            "correctOption": option_order(attempt, question.id).index(int(existing.correct_option)) + 1,
            "explanation": existing.explanation_snapshot,
        })

    # selected_option is "" for a skip/timeout -- never equals correct_option
    # ("1".."4"), so it scores as wrong exactly like any other wrong answer.
    # The client sends the 1-based position it SHOWED; store the authored number.
    shown = request.POST.get("selected_option", "")
    order = option_order(attempt, question.id)
    selected_option = str(order[int(shown) - 1]) if shown in ("1", "2", "3", "4") else ""
    correct_option = str(question.correct_option)
    is_correct = selected_option == correct_option

    try:
        response = QuestionResponse.objects.create(
            attempt=attempt, question=question,
            question_text_snapshot=question.text_for(attempt.language),
            selected_option=selected_option,
            correct_option=correct_option,
            is_correct=is_correct,
            explanation_snapshot=question.explanation_for(attempt.language),
            answered_at=timezone.now(),
        )
    except IntegrityError:
        # Two near-simultaneous POSTs for the same question (e.g. a
        # double-tap before the client-side lock kicks in) -- the
        # UniqueConstraint on (attempt, question) means only one could have
        # won the create(); hand back that winner's real result instead of
        # 500ing on the loser.
        response = QuestionResponse.objects.get(attempt=attempt, question=question)

    if kind == QuizAttempt.KIND_PRE:
        return JsonResponse(pre_reply)
    return JsonResponse({
        "ok": True,
        "isCorrect": response.is_correct,
        "correctOption": order.index(int(response.correct_option)) + 1,
        "explanation": response.explanation_snapshot,
    })


def fifty_hidden_positions(attempt, question_id):
    """The two wrong options 50-50 hides, as shown positions (1-4). Fixed per
    attempt+question, so a reload or a repeat call hides the same two."""
    q = Questions.objects.filter(id=question_id).only("correct_option").first()
    if not q:
        return []
    wrong = [n for n in (1, 2, 3, 4) if n != int(q.correct_option)]
    hide = random.Random(f"sq-ff:{attempt.id}:{question_id}").sample(wrong, 2)
    order = option_order(attempt, question_id)
    return sorted(order.index(n) + 1 for n in hide)


def fifty_was_correct(attempt):
    """True when the 50-50 question was answered right: it counts half (5 marks)."""
    return bool(attempt.fifty_qid) and attempt.responses.filter(
        question_id=attempt.fifty_qid, is_correct=True).exists()


@login_required
def quiz_fifty(request, quiz_id):
    """2026-12-09: 50-50 help -- once per attempt, on a question not yet
    answered. Hides two wrong options; that question then gives half marks."""
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "post_required"}, status=405)
    quiz = get_object_or_404(Quizzes, id=quiz_id, status=True)
    kind = attempt_kind_from(request)
    if kind == QuizAttempt.KIND_PRE:
        return JsonResponse({"ok": False, "error": "not_allowed"}, status=400)
    attempt = QuizAttempt.all_objects.filter(kind=kind, user=request.user, quiz=quiz, completed_at__isnull=True).first()
    if not attempt:
        return JsonResponse({"ok": False, "error": "no_active_attempt"}, status=409)
    if (timezone.now() - attempt.started_at).total_seconds() > attempt_budget(attempt):
        return JsonResponse({"ok": False, "error": "time_up"}, status=403)
    try:
        question_id = int(request.POST.get("question_id", ""))
    except (TypeError, ValueError):
        return JsonResponse({"ok": False, "error": "bad_question_id"}, status=400)
    if question_id not in attempt.question_ids or not Questions.objects.filter(id=question_id, quiz=quiz).exists():
        return JsonResponse({"ok": False, "error": "not_in_attempt"}, status=400)
    if attempt.fifty_qid != question_id:
        if attempt.fifty_qid:
            return JsonResponse({"ok": False, "error": "used"}, status=409)
        if QuestionResponse.objects.filter(attempt=attempt, question_id=question_id).exists():
            return JsonResponse({"ok": False, "error": "answered"}, status=409)
        # conditional update: two quick taps on two questions cannot both win
        won = QuizAttempt.all_objects.filter(id=attempt.id, fifty_qid__isnull=True).update(fifty_qid=question_id)
        if not won:
            return JsonResponse({"ok": False, "error": "used"}, status=409)
        attempt.fifty_qid = question_id
    return JsonResponse({"ok": True, "hide": fifty_hidden_positions(attempt, question_id)})


@login_required
def quiz_submit(request, pk):
    """Idempotent finalize. The client sends NO answers and NO score --
    everything is already in QuestionResponse, saved incrementally by
    quiz_answer() as the participant went. A question with no response row
    is unanswered = wrong. select_for_update + an already-completed
    short-circuit closes the same double-scoring hole /api/quiz/certificate
    had: a double-tap, a network retry, or a queued offline POST replaying
    after the attempt already finished all just redirect to the existing
    result instead of re-scoring."""
    if request.method != "POST":
        attempt = get_object_or_404(QuizAttempt.all_objects, pk=pk, user=request.user)
        return redirect("quiz_take", quiz_id=attempt.quiz_id)

    with transaction.atomic():
        attempt = get_object_or_404(
            QuizAttempt.all_objects.select_for_update(), pk=pk, user=request.user
        )

        if attempt.completed_at:
            return redirect("quiz_result", pk=attempt.pk)

        quiz = attempt.quiz

        # Recompute elapsed from started_at server-side -- never trust
        # anything the client sends about timing.
        elapsed_seconds = (timezone.now() - attempt.started_at).total_seconds()

        # Resolve against question_ids fixed at attempt creation. Any ID
        # that no longer exists (admin deleted the question mid-attempt) is
        # excluded from total_questions entirely, never counted wrong --
        # the user is never punished for an admin's edit.
        live_question_ids = set(
            Questions.objects.filter(id__in=attempt.question_ids).values_list("id", flat=True)
        )
        total_questions = len(live_question_ids)

        responses_by_qid = dict(
            attempt.responses.filter(question_id__in=live_question_ids)
            .values_list("question_id", "is_correct")
        )
        # A live question with no saved response = never answered = wrong.
        score = sum(1 for qid in live_question_ids if responses_by_qid.get(qid))

        # 50-50 help: that question, if right, counts half (5 of 10 marks)
        half = 0.5 if (attempt.fifty_qid in live_question_ids and responses_by_qid.get(attempt.fifty_qid)) else 0
        percentage = ((score - half) / total_questions * 100) if total_questions else 0
        # A before-training test is never "passed" (no certificate, no lock).
        passed = attempt.kind == QuizAttempt.KIND_MAIN and percentage >= quiz.pass_threshold

        attempt.score = score
        attempt.total_questions = total_questions
        attempt.percentage = percentage
        attempt.passed = passed
        attempt.time_taken_seconds = int(elapsed_seconds)
        attempt.completed_at = timezone.now()
        # Release live_lock -- this is what lets the same user start a NEW
        # live attempt later (repeat attempts, if one_attempt_only=False)
        # without live_lock's unique constraint blocking them.
        attempt.live_lock = None
        attempt.save()

    return redirect("quiz_result", pk=attempt.pk)


# 2026-12-09: result-page sentences in all 6 quiz languages (were Hindi/English only).
# {q} quiz title, {m}/{t} marks, {p} percent, {th} pass mark, {n} count. <b> = bold.
RESULT_LINES = {
    "scored": {
        "en": "You scored <b>{m}/{t}</b> marks in <b>{q}</b>.",
        "hi": "आपने <b>{q}</b> में <b>{m}/{t}</b> अंक प्राप्त किए।",
        "ta": "<b>{q}</b> வினாடி வினாவில் நீங்கள் <b>{m}/{t}</b> மதிப்பெண்கள் பெற்றீர்கள்.",
        "te": "<b>{q}</b> క్విజ్‌లో మీకు <b>{m}/{t}</b> మార్కులు వచ్చాయి.",
        "gu": "<b>{q}</b> ક્વિઝમાં તમે <b>{m}/{t}</b> ગુણ મેળવ્યા.",
        "mr": "<b>{q}</b> क्विझमध्ये तुम्हाला <b>{m}/{t}</b> गुण मिळाले.",
    },
    "passed": {
        "en": "You passed this quiz with <b>{p}%</b> (pass mark was {th}%).",
        "hi": "आप यह क्विज़ <b>{p}%</b> अंकों के साथ उत्तीर्ण हुए (पास होने के लिए {th}% आवश्यक था)।",
        "ta": "நீங்கள் <b>{p}%</b> பெற்று இந்த வினாடி வினாவில் தேர்ச்சி பெற்றீர்கள் (தேர்ச்சி மதிப்பெண் {th}%).",
        "te": "మీరు <b>{p}%</b>తో ఈ క్విజ్‌లో ఉత్తీర్ణులయ్యారు (ఉత్తీర్ణత మార్కు {th}%).",
        "gu": "તમે <b>{p}%</b> સાથે આ ક્વિઝ પાસ કરી (પાસ થવા માટે {th}% જરૂરી હતા).",
        "mr": "तुम्ही <b>{p}%</b> सह ही क्विझ उत्तीर्ण झालात (उत्तीर्ण होण्यासाठी {th}% आवश्यक होते).",
    },
    "need": {
        "en": "You need at least <b>{th}%</b> to pass. Keep practising!",
        "hi": "पास होने के लिए कम से कम <b>{th}%</b> आवश्यक है। अभ्यास जारी रखें!",
        "ta": "தேர்ச்சி பெறக் குறைந்தது <b>{th}%</b> தேவை. பயிற்சியைத் தொடருங்கள்!",
        "te": "ఉత్తీర్ణత కోసం కనీసం <b>{th}%</b> కావాలి. సాధన కొనసాగించండి!",
        "gu": "પાસ થવા માટે ઓછામાં ઓછા <b>{th}%</b> જરૂરી છે. અભ્યાસ ચાલુ રાખો!",
        "mr": "उत्तीर्ण होण्यासाठी किमान <b>{th}%</b> आवश्यक आहेत. सराव चालू ठेवा!",
    },
    "schemes": {
        "en": "<b>Which government schemes are for you?</b> Tell us your age, state and work — we will pick the right schemes for you.",
        "hi": "<b>आपके लिए कौन सी सरकारी योजनाएँ हैं?</b> अपनी उम्र, राज्य और काम बताइए — हम आपके लिए सही योजनाएँ छाँटकर दिखाएँगे।",
        "ta": "<b>உங்களுக்கு எந்த அரசுத் திட்டங்கள் பொருந்தும்?</b> உங்கள் வயது, மாநிலம், வேலையைச் சொல்லுங்கள் — உங்களுக்குச் சரியான திட்டங்களைத் தேர்ந்தெடுத்துக் காட்டுவோம்.",
        "te": "<b>మీకు ఏ ప్రభుత్వ పథకాలు వర్తిస్తాయి?</b> మీ వయసు, రాష్ట్రం, పని చెప్పండి — మీకు సరైన పథకాలను ఎంచుకుని చూపిస్తాం.",
        "gu": "<b>તમારા માટે કઈ સરકારી યોજનાઓ છે?</b> તમારી ઉંમર, રાજ્ય અને કામ જણાવો — અમે તમારા માટે યોગ્ય યોજનાઓ પસંદ કરી બતાવીશું.",
        "mr": "<b>तुमच्यासाठी कोणत्या सरकारी योजना आहेत?</b> तुमचे वय, राज्य आणि काम सांगा — आम्ही तुमच्यासाठी योग्य योजना निवडून दाखवू.",
    },
    "only_wrong": {
        "en": "Show only wrong and missed ({n})",
        "hi": "सिर्फ़ गलत और छूटे प्रश्न दिखाएँ ({n})",
        "ta": "தவறான மற்றும் விடுபட்ட கேள்விகளை மட்டும் காட்டு ({n})",
        "te": "తప్పు మరియు వదిలేసిన ప్రశ్నలు మాత్రమే చూపించు ({n})",
        "gu": "ફક્ત ખોટા અને છૂટી ગયેલા સવાલ બતાવો ({n})",
        "mr": "फक्त चुकीचे आणि सुटलेले प्रश्न दाखवा ({n})",
    },
}


def result_lines(lang, **vals):
    from django.utils.html import escape
    from django.utils.safestring import mark_safe
    safe = {k: escape(v) for k, v in vals.items()}
    out = {}
    for key, by_lang in RESULT_LINES.items():
        t = by_lang.get(lang) or by_lang["en"]
        out[key] = mark_safe(t.replace("<b>", "<strong>").replace("</b>", "</strong>").format(**safe))
    return out



@method_decorator(login_required, name='dispatch')
class QuizResultView(View):

    def get(self, request, pk):
        attempt = get_object_or_404(QuizAttempt.all_objects, pk=pk, user=request.user)
        is_pretest = attempt.kind == QuizAttempt.KIND_PRE
        responses = attempt.responses.select_related("question").all()
        correct = responses.filter(is_correct=True).count()
        # "Wrong" (picked an option, got it wrong) vs "missed" (skipped, or
        # timed out with no answer -- quiz_answer records those with
        # selected_option="") are shown as separate states in the gamified
        # navigator grid/report, matching the taking flow's own reveal.
        # missed is total-minus-the-rest rather than its own filter so a
        # question with NO response row at all (the network gave up after
        # retries in quiz_take.html, see submitAnswer there) still counts
        # toward it -- correct+wrong+missed always equals total_questions
        # even in that edge case, even though that particular question has
        # no snapshot to show in the review list below.
        wrong = responses.filter(is_correct=False).exclude(selected_option="").count()
        missed = attempt.total_questions - correct - wrong
        incorrect = attempt.total_questions - correct

        # The number-grid navigator only ever showed a color per question --
        # no way to see WHAT was skipped or wrong, just an abstract green/red/
        # yellow square. Built here (not in the template) because "your
        # answer" / "correct answer" need the actual option TEXT, not just
        # the option number stored on the response -- and that text only
        # exists live on Questions (option_1..4), not snapshotted. Falls back
        # to "Option N" for the rare case the question was later deleted
        # (question=NULL via on_delete=SET_NULL).
        def _option_text(question, option_num):
            if not option_num:
                return None
            if question:
                # option_num is the stored CharField ("1".."4") and
                # options_for yields ints -- compare as ints (comparing as-is
                # never matched, so every review row said "Option N").
                for i, text in question.options_for(attempt.language):
                    if str(i) == str(option_num):
                        return text or f"Option {option_num}"
                return f"Option {option_num}"
            return f"Option {option_num}"

        review_items = []
        for i, r in enumerate(responses, start=1):
            status = "correct" if r.is_correct else ("wrong" if r.selected_option else "missed")
            review_items.append({
                "num": i,
                "question_text": r.question_text_snapshot,
                "status": status,
                "your_answer": _option_text(r.question, r.selected_option) if r.selected_option else None,
                "correct_answer": _option_text(r.question, r.correct_option),
                "explanation": r.explanation_snapshot,
            })

        # 2026-12-09: score by level (Easy / Medium / Hard / Real-life) so people see where they are weak.
        level_rows = []
        if not is_pretest:
            right_ids = {r.question_id for r in responses if r.is_correct}
            qmeta = list(Questions.objects.filter(id__in=attempt.question_ids).values_list("id", "difficulty", "practical"))
            lvl_strings = quiz_ui_strings(attempt.language)
            for key, test in (("easy", lambda m: m[1] == "easy"), ("medium", lambda m: m[1] == "medium"),
                              ("hard", lambda m: m[1] == "hard"), ("practical", lambda m: m[2])):
                rows = [m for m in qmeta if test(m)]
                if rows:
                    level_rows.append({"key": key, "label": lvl_strings["lvl_" + key],
                                       "right": sum(1 for m in rows if m[0] in right_ids), "total": len(rows)})

        marks = attempt.score * MARKS_PER_QUESTION
        fifty_half = fifty_was_correct(attempt)
        if fifty_half:
            marks -= MARKS_PER_QUESTION // 2
        total_marks = attempt.total_questions * MARKS_PER_QUESTION

        # 2026-12-08 (user "sab karo"): "Play only the wrong ones again" -- practice on this page, nothing saved.
        # Options in authored order; the right answer is already shown in the review below, so nothing new leaks.
        from languages.templatetags.ui import ui_text
        practice = []
        if not is_pretest:
            for r in responses:
                if r.is_correct or not r.question:
                    continue
                opts = [t for _, t in r.question.options_for(attempt.language)]
                try:
                    ci = int(r.correct_option) - 1
                except (TypeError, ValueError):
                    continue
                if 0 <= ci < len(opts):
                    practice.append({"text": r.question_text_snapshot, "options": opts, "correct": ci,
                                     "explanation": r.explanation_snapshot or ""})

        # Share the QUIZ landing page, never this result page -- /quiz/result/<id>/
        # is private and guessable by id; sharing it would leak this user's
        # score to whoever clicks the link.
        share_url = request.build_absolute_uri(reverse("quiz_landing", kwargs={"slug": attempt.quiz.slug}))

        # The attempt's own language is permanently fixed once the attempt
        # was created (see _get_or_create_attempt) -- re-reading ?lang= here
        # was never actually carried through quiz_submit's redirect anyway
        # (redirect("quiz_result", pk=attempt.pk) has no lang param), so this
        # silently defaulted to English on every result page regardless of
        # what language the quiz was taken in. attempt.language is simpler
        # AND correct: a finished attempt's language can't change.
        available_languages, _ = available_languages_for(attempt.quiz)
        lang = attempt.language
        quiz_title = attempt.quiz.title_for(lang)

        # 2026-12-11 "challenge a friend": in the attempt's language, link carries the score (?beat=) so the
        # friend's landing page shows "Your friend scored N%. Can you beat it?" -- only the number, no name.
        _pct = round(attempt.percentage or 0)
        _beat = f"&beat={_pct}" if _pct >= 1 else ""
        whatsapp_text = (quiz_ui_strings(lang)["challenge_text"].replace("{p}", str(_pct)).replace("{q}", quiz_title)
                         + f"\n{share_url}?src=whatsapp{_beat}")

        next_quizzes = next_quizzes_for(request, attempt, lang)

        return render(request, "custom_admin/quizzes/quiz_result.html", {
            "next_quizzes": next_quizzes,
            "dl_left": cert_downloads_left(request.user, attempt.quiz_id) if request.user.is_authenticated else None,
            "attempt": attempt,
            "responses": responses,
            "review_items": review_items,
            "correct": correct,
            "wrong": wrong,
            "missed": missed,
            "incorrect": incorrect,
            "marks": marks,
            "fifty_half": fifty_half,
            "level_rows": level_rows,
            "total_marks": total_marks,
            "percentage": attempt.percentage,
            "pass_threshold": attempt.quiz.pass_threshold,
            "certificate_min_percentage": CERTIFICATE_MIN_PERCENTAGE,
            "share_url": share_url,
            "whatsapp_text": whatsapp_text,
            "lang": lang,
            "languages": available_languages,
            "quiz_title": quiz_title,
            "rl": result_lines(lang, q=quiz_title, m=marks, t=total_marks,
                               p=f"{(attempt.percentage or 0):.1f}", th=attempt.quiz.pass_threshold,
                               n=(wrong or 0) + (missed or 0)),
            "is_pretest": is_pretest,
            "is_short": attempt.kind == QuizAttempt.KIND_SHORT,
            "practice": practice,
            "practice_strings": quiz_ui_strings(lang),
            "challenge_btn": quiz_ui_strings(lang)["challenge_btn"],
            "share_card": {
                "title": quiz_title, "pct": round(attempt.percentage or 0), "passed": bool(attempt.passed),
                "url": re.sub(r"^https?://", "", share_url), "color": (attempt.quiz.programme_info or {}).get("color") or "#ffd75e",
                "programme": ui_text((attempt.quiz.programme_info or {}).get("name", ""), lang) if attempt.quiz.programme_info else "",
            },
        })


@method_decorator(login_required, name='dispatch')
class QuizLeaderboardView(View):

    def get(self, request, quiz_id):
        quiz = get_object_or_404(Quizzes, id=quiz_id)
        is_staff = request.user.is_authenticated and request.user.is_staff

        if not is_staff and not quiz.leaderboard_public:
            messages.error(request, "This leaderboard is not public.")
            return redirect("quiz_take", quiz_id=quiz.id)

        attempts = QuizAttempt.objects.filter(
            quiz=quiz, completed_at__isnull=False
        ).select_related("user").annotate(
            marks=F("score") * MARKS_PER_QUESTION,
            total_marks=F("total_questions") * MARKS_PER_QUESTION,
        ).order_by("-score", "time_taken_seconds")[:100]

        available_languages, translated_codes = available_languages_for(quiz)
        lang = clean_language(request.GET.get("lang", "en"))
        if lang != "en" and lang not in translated_codes:
            lang = "en"

        return render(request, "custom_admin/quizzes/quiz_leaderboard.html", {
            "quiz": quiz,
            "attempts": attempts,
            "lang": lang,
            "languages": available_languages,
            "quiz_title": quiz.title_for(lang),
        })


# ======================================================================
# CERTIFICATE (Part I) -- HTML + browser print-to-PDF, no WeasyPrint/
# wkhtmltopdf, so no new system deps on the VPS.
# ======================================================================

# Hard floor, independent of quiz.pass_threshold -- pass_threshold is
# admin-configurable per quiz (e.g. for leaderboard/analytics "did they
# pass" purposes) and could be set below 60 for some future quiz. A
# certificate must never go out under 60% regardless of that setting.
CERTIFICATE_MIN_PERCENTAGE = 60


@method_decorator(login_required, name='dispatch')
class CertificateView(View):

    def get(self, request, pk):
        # passed=True in the lookup itself -- a failed attempt 404s here
        # rather than needing a separate "sorry, you didn't pass" branch.
        # is_demo=False -- a demo/seed row can never issue a real certificate.
        # percentage__gte -- see CERTIFICATE_MIN_PERCENTAGE above.
        attempt = get_object_or_404(
            QuizAttempt, pk=pk, user=request.user, passed=True, is_demo=False,
            percentage__gte=CERTIFICATE_MIN_PERCENTAGE,
        )

        if not attempt.quiz.certificate_enabled:
            messages.error(request, "Certificate is not available for this quiz.")
            return redirect("quiz_result", pk=attempt.id)

        # Some users registered with mobile only and have a blank first_name
        # -- get_full_name() then returns ''. username is required NOT NULL
        # for auth so this should be unreachable in practice, but a blank
        # name signed onto a certificate is bad enough to guard explicitly
        # rather than trust that invariant silently.
        display_name = proper_name((attempt.user.get_full_name() or attempt.user.username or "").strip())
        if not display_name:
            messages.error(request, "Your profile has no name on file — a certificate cannot be issued. Please contact support.")
            return redirect("quiz_result", pk=attempt.id)

        if not attempt.certificate_id:
            attempt.certificate_id = generate_certificate_id(QuizAttempt)
            attempt.certificate_issued_at = timezone.now()
            attempt.save(update_fields=["certificate_id", "certificate_issued_at"])

        # Share URL is ALWAYS the public quiz landing page, never this
        # certificate page -- the certificate URL is private and user-scoped
        # by id; sharing it would leak this attempt to whoever clicks the link.
        landing_path = reverse("quiz_landing", kwargs={"slug": attempt.quiz.slug})
        share_url = request.build_absolute_uri(landing_path)
        share_text = (
            f"I completed the \"{attempt.quiz.title}\" quiz on Sahyog Setu "
            f"with {round(attempt.percentage)}%\n"
            f"You try it too: {share_url}?src=whatsapp"
        )

        ctx = {
            "attempt": attempt,
            "quiz": attempt.quiz,
            "display_name": display_name,
            "share_url": share_url,
            "share_text": share_text,
            "lang": attempt.language or "en",
            "dl_left": cert_downloads_left(request.user, attempt.quiz_id),
            "dl_limit": CERT_DOWNLOAD_LIMIT,
            "dl_blocked": request.GET.get("limit") == "1",
            "next_quizzes": next_quizzes_for(request, attempt, attempt.language or "en"),
        }
        ctx.update(certificate_context(attempt, display_name))  # design v2 sheet
        return render(request, "custom_admin/quizzes/certificate.html", ctx)


# 2026-12-10 (user: "ek quiz khatam to wahi se aur quiz khelne ka option mile, baar baar back na karna pade"):
# the other live quizzes, ones this person has not passed yet first, in the chosen language.
# Used by the result page and the certificate page.
def next_quizzes_for(request, attempt, lang):
    passed = set(QuizAttempt.objects.filter(user=request.user, passed=True, completed_at__isnull=False)
                 .values_list("quiz_id", flat=True)) if request.user.is_authenticated else set()
    out = []
    for q in Quizzes.objects.filter(status=True).exclude(id=attempt.quiz_id).order_by("id"):
        if not q.is_live:
            continue
        out.append({"title": q.title_for(lang), "url": reverse("quiz_landing", kwargs={"slug": q.slug}),
                    "done": q.id in passed, "color": (q.programme_info or {}).get("color") or "#ffd75e"})
    out.sort(key=lambda x: x["done"])
    return out


# 2026-12-10 (user: "1 certificate 5 baar se jyada download na ho -- ek hi aadmi, ek hi topic, baar baar download kar
# rahe hain"): at most CERT_DOWNLOAD_LIMIT downloads per person per quiz, all attempts and all formats together
# (image, PDF, Status image, Share). Counted in QuizAttempt.extra["dl"]; staff are not limited.
CERT_DOWNLOAD_LIMIT = 5


def cert_downloads_used(user, quiz_id):
    return sum(int((x or {}).get("dl") or 0) for x in
               QuizAttempt.all_objects.filter(user=user, quiz_id=quiz_id).values_list("extra", flat=True))


def cert_downloads_left(user, quiz_id):
    if user.is_staff:
        return None
    return max(0, CERT_DOWNLOAD_LIMIT - cert_downloads_used(user, quiz_id))


def _cert_download_take(request, attempt):
    """Counts one download; None = allowed, else the response to send instead."""
    if request.user.is_staff:
        return None
    with transaction.atomic():
        a = QuizAttempt.all_objects.select_for_update().get(pk=attempt.pk)
        if cert_downloads_used(request.user, a.quiz_id) >= CERT_DOWNLOAD_LIMIT:
            if request.GET.get("share") == "1":
                return HttpResponse("limit", status=429, content_type="text/plain")
            return redirect(reverse("quiz_certificate", kwargs={"pk": attempt.id}) + "?limit=1")
        ex = dict(a.extra or {})
        ex["dl"] = int(ex.get("dl") or 0) + 1
        a.extra = ex
        a.save(update_fields=["extra"])
    return None


@method_decorator(login_required, name='dispatch')
class CertificateImageDownloadView(View):
    """PNG download (Part K) -- same eligibility checks as CertificateView
    (own attempt, passed, not demo) since this bypasses the certificate
    page entirely; without them a logged-in user could download any
    attempt's certificate by guessing a pk."""

    def get(self, request, pk):
        attempt = get_object_or_404(
            QuizAttempt, pk=pk, user=request.user, passed=True, is_demo=False,
            percentage__gte=CERTIFICATE_MIN_PERCENTAGE,
        )
        if not attempt.certificate_id:
            messages.error(request, "Certificate has not been issued yet.")
            return redirect("quiz_result", pk=attempt.id)
        stop = _cert_download_take(request, attempt)
        if stop:
            return stop

        # 2026-11-05: same sheet as the page, screenshotted by headless
        # Chromium (cert_v2). Falls back to the older Pillow drawing if the
        # browser can't start, so a download never just fails.
        display_name = proper_name((attempt.user.get_full_name() or attempt.user.username or "").strip())
        try:
            image_bytes, ctype, ext = render_certificate_jpeg(attempt, display_name), "image/jpeg", "jpg"
        except Exception:
            logging.getLogger(__name__).exception("cert v2 image failed, using Pillow fallback")
            image_bytes, ctype, ext = render_certificate_image(attempt), "image/png", "png"
        response = HttpResponse(image_bytes, content_type=ctype)
        # certificate_id now contains "/" (SAHYOG/MM/YY/NN) -- can't go
        # straight into a filename (nested-path-like, and rejected/mangled
        # by most OSes/browsers), so swap it for "-" here only. The stored
        # ID and every displayed/verify-link use of it keep the real slashes.
        safe_id = attempt.certificate_id.replace("/", "-")
        response["Content-Disposition"] = f'attachment; filename="certificate_{safe_id}.{ext}"'
        # Regenerated fresh every request (background texture has changed
        # more than once already) -- no-store so a browser/proxy never
        # hands back a stale pre-fix copy instead of re-fetching.
        response["Cache-Control"] = "no-store"
        return response


@method_decorator(login_required, name='dispatch')
class CertificatePdfDownloadView(View):
    """One-page A4-landscape PDF (user: "ek hi page par, 2 page nahi, blank
    bhi nahi"). Same eligibility checks as the PNG download."""
    def get(self, request, pk):
        attempt = get_object_or_404(
            QuizAttempt, pk=pk, user=request.user, passed=True, is_demo=False,
            percentage__gte=CERTIFICATE_MIN_PERCENTAGE,
        )
        if not attempt.quiz.certificate_enabled or not attempt.certificate_id:
            messages.error(request, "Certificate has not been issued yet.")
            return redirect("quiz_result", pk=attempt.id)
        stop = _cert_download_take(request, attempt)
        if stop:
            return stop
        display_name = proper_name((attempt.user.get_full_name() or attempt.user.username or "").strip())
        try:
            pdf_bytes = render_certificate_pdf(attempt, display_name)
        except Exception:
            logging.getLogger(__name__).exception("cert v2 PDF failed")
            messages.error(request, "PDF could not be created right now. Please use Print or Download as Image.")
            return redirect("quiz_certificate", pk=attempt.id)
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        safe_id = attempt.certificate_id.replace("/", "-")
        response["Content-Disposition"] = f'attachment; filename="certificate_{safe_id}.pdf"'
        response["Cache-Control"] = "no-store"
        return response


@method_decorator(login_required, name='dispatch')
class CertificateStoryDownloadView(View):
    """Vertical 9:16 share-card version (same eligibility checks as
    CertificateImageDownloadView) -- for posting to WhatsApp/Instagram
    Status, where a landscape A4 certificate would render tiny and
    illegible. Bakes the quiz's own landing-page link into the image
    itself (QR + printed domain) so it travels with however this actually
    gets shared, tagged ?src=story the same way other share channels are."""

    def get(self, request, pk):
        attempt = get_object_or_404(
            QuizAttempt, pk=pk, user=request.user, passed=True, is_demo=False,
            percentage__gte=CERTIFICATE_MIN_PERCENTAGE,
        )
        if not attempt.certificate_id:
            messages.error(request, "Certificate has not been issued yet.")
            return redirect("quiz_result", pk=attempt.id)
        stop = _cert_download_take(request, attempt)
        if stop:
            return stop

        landing_path = reverse("quiz_landing", kwargs={"slug": attempt.quiz.slug})
        quiz_url = request.build_absolute_uri(landing_path) + "?src=story"

        # 2026-11-05: v2 design (headless Chromium); old Pillow card as fallback.
        display_name = proper_name((attempt.user.get_full_name() or attempt.user.username or "").strip())
        try:
            image_bytes, ctype, ext = render_story_jpeg(attempt, display_name, quiz_url), "image/jpeg", "jpg"
        except Exception:
            logging.getLogger(__name__).exception("cert v2 story failed, using Pillow fallback")
            image_bytes, ctype, ext = render_certificate_story_image(attempt, quiz_url), "image/png", "png"
        response = HttpResponse(image_bytes, content_type=ctype)
        # Same filename-safe swap as CertificateImageDownloadView above.
        safe_id = attempt.certificate_id.replace("/", "-")
        response["Content-Disposition"] = f'attachment; filename="sahyogsetu_status_{safe_id}.{ext}"'
        response["Cache-Control"] = "no-store"
        return response


def verify_certificate_lookup(request):
    """2026-11-08: public "type your certificate ID" page (the website links
    here as "Verify a Certificate"); ?id=... goes to the normal result page."""
    cid = " ".join((request.GET.get("id") or "").split()).strip("/ ").upper()[:40]
    if cid:
        return redirect("verify_certificate", cert_id=cid)
    return render(request, "custom_admin/quizzes/verify_certificate.html",
                  {"cert_id": "", "attempt": None, "lookup": True, "lang": "en", "languages": []})


def verify_certificate(request, cert_id):
    # Public, no login -- deliberately does not select_related("user") into
    # the template with mobile/email fields; the template only ever
    # receives get_full_name(), never the User object itself, so there's
    # no field to accidentally leak later.
    attempt = QuizAttempt.objects.filter(certificate_id=cert_id).select_related("quiz", "user").first()

    context = {"cert_id": cert_id, "attempt": None, "lang": "en", "languages": []}
    if not attempt and cert_id.startswith("SS-UR-"):
        # 2026-12-11 Udyami Ready combined certificate (entrepreneurship/udyami.py): signed id, passes re-checked live
        from entrepreneurship.udyami import verify as ur_verify
        context["attempt"] = ur_verify(cert_id)
        return render(request, "custom_admin/quizzes/verify_certificate.html", context)
    if not attempt and cert_id.startswith("SS-GQS-"):
        # 2026-12-01 Group Quiz Show certificate: issued in a group's name (no personal data)
        from .group_show import parse_cert_id, group_stats
        show, g = parse_cert_id(cert_id)
        if show is not None:
            context["attempt"] = {
                "name": show.groups[g]["name"] + " (group)",
                "quiz_title": show.quiz.title + " — Group Quiz Show, " + (
                    "conducted by a Sahyog Setu trainer" if show.host and (getattr(show.host, "user_type", 2) in (1, 3) or show.host.is_staff)
                    else "organised by a registered participant" if show.host else "organised by a community group"),
                "percentage": group_stats(show, g)["pct"],
                "issued_at": show.finished_at,
            }
        return render(request, "custom_admin/quizzes/verify_certificate.html", context)
    if attempt:
        available_languages, translated_codes = available_languages_for(attempt.quiz)
        lang = clean_language(request.GET.get("lang", "en"))
        if lang != "en" and lang not in translated_codes:
            lang = "en"
        context["attempt"] = {
            "name": proper_name(attempt.user.get_full_name().strip()) or "Participant",
            "quiz_title": attempt.quiz.title_for(lang),
            "percentage": attempt.percentage,
            "issued_at": attempt.certificate_issued_at,
            "untimed": attempt.untimed,
        }
        context["lang"] = lang
        context["languages"] = available_languages

    return render(request, "custom_admin/quizzes/verify_certificate.html", context)


# ======================================================================
# ANALYTICS -- staff-only, read-only. login_url points at THIS app's own
# admin login (adminLogin), not settings.LOGIN_URL -- that's the
# participant login page (/accounts/login/), same mismatch already
# avoided everywhere else in this file (see the ImportQuestionsView note
# above). is_staff is already the established "staff" marker in this app
# (QuizLeaderboardView checks it too).
# ======================================================================

ALLOWED_ANALYTICS_DAYS = {7, 30, 90}


def _analytics_base_qs(include_demo, date_from=None, date_to=None):
    qs = QuizAttempt.objects.filter(completed_at__isnull=False)
    if not include_demo:
        qs = qs.filter(is_demo=False)
    # 2026-10-14 (user-reported: admin had no way to see analysis for a
    # specific date/period -- every KPI/chart/export on this page was
    # silently all-time regardless of the "7/30/90 days" links; those only
    # ever scoped the daily trend chart below, never this base queryset).
    if date_from:
        qs = qs.filter(completed_at__date__gte=date_from)
    if date_to:
        qs = qs.filter(completed_at__date__lte=date_to)
    return qs


def _parse_analytics_date(raw):
    """?from=/?to= are plain YYYY-MM-DD (native <input type=date> format).
    Invalid/missing -> None, same "just ignore it" tolerance clean_language
    uses elsewhere on this page, rather than a 500 for a malformed query
    string."""
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


class TrainerLoginView(View):
    """Separate login for Training.trainer accounts (user_type=3) --
    deliberately NOT staff_member_required/adminLogin: a trainer must
    never land on the full staff admin panel (Quizzes CRUD, Quiz
    Analytics across every trainer's attempts, etc.), only their own
    training's outcomes below. Mirrors custom_admin.views.LoginView's
    exact pattern (same EmailBackEnd, same user_type-gate-after-auth
    shape), just gated on 3 instead of 1."""

    def get(self, request):
        # 2026-12-04 (user chose ONE account + ONE login): trainers use the normal Sahyog Setu login.
        if request.user.is_authenticated and request.user.user_type == 3:
            return redirect("trainer_dashboard")
        from accounts.views import _safe_next
        nxt = _safe_next(request, request.GET.get("next")) if request.GET.get("next") else reverse("trainer_dashboard")
        return redirect(f"{reverse('login')}?next={nxt}")

    def post(self, request):
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        # 2026-11-05 security check: no attempt limit before. 5 wrong tries per
        # username, then 15 min (same pattern as custom_admin LoginView).
        from django.core.cache import cache
        cache_key = f"trainer_login_attempts_{username.lower()}"
        attempts = cache.get(cache_key, 0)
        if attempts >= 5:
            return render(request, "custom_admin/quizzes/trainer_login.html", {
                "error": "Too many failed attempts. Please try again after 15 minutes.",
            })
        user = authenticate(request, username=username, password=password)
        if user is not None and user.user_type == 3:
            cache.delete(cache_key)
            auth_login(request, user)
            # 2026-12-04 (user: "trainer ek baar hi account banaye, uske baad same id se login"):
            # stay logged in on this phone/laptop for 30 days.
            request.session.set_expiry(30 * 86400)
            return redirect("trainer_dashboard")
        cache.set(cache_key, attempts + 1, 15 * 60)
        return render(request, "custom_admin/quizzes/trainer_login.html", {
            "error": "Invalid mobile number or password.", "username": username,
        })


def trainer_logout(request):
    logout(request)
    return redirect("trainer_login")


@login_required(login_url="trainer_login")
def trainer_dashboard(request):
    if request.user.user_type != 3:
        return redirect("trainer_signup")      # a normal account: show "Become a trainer"

    trainings = list(Training.objects.filter(trainer=request.user).select_related("quiz").order_by("-created_at"))

    FUZZY_CUTOFF = 0.55  # tuned loose on purpose -- a trainer deciding
    # "yes that's mine, just misspelled" is a cheap, low-stakes human
    # judgment call (nothing is merged/written on their behalf, this is
    # read-only grouping for display), so it's far better to show a
    # borderline near-match for them to glance at and dismiss than to
    # silently drop a real misspelled entry into "nobody's".

    rows = []
    for training in trainings:
        base_qs = QuizAttempt.objects.filter(
            training=training, completed_at__isnull=False, is_demo=False,
        )
        agg = base_qs.aggregate(
            total=Count("id"), avg_pct=Avg("percentage"), passed=Count("id", filter=Q(passed=True)),
        )
        total = agg["total"] or 0
        exact = {
            "total": total,
            "avg_pct": round(agg["avg_pct"] or 0, 1),
            "pass_rate": round((agg["passed"] / total * 100), 1) if total else 0,
        }

        # Free-typed names for the SAME quiz, not yet tied to any Training
        # row, that look like a misspelling of THIS training's own name --
        # scoped per-quiz so one trainer's two differently-named sessions
        # on two different quizzes can never bleed into each other.
        other_qs = QuizAttempt.objects.filter(
            quiz=training.quiz, training__isnull=True, completed_at__isnull=False, is_demo=False,
        ).exclude(training_other_text="")
        name_l = training.name.strip().lower()
        fuzzy_variants = {}
        fuzzy_attempt_ids = []
        for a in other_qs.only("id", "training_other_text", "percentage", "passed"):
            typed = a.training_other_text.strip()
            if not typed:
                continue
            ratio = difflib.SequenceMatcher(None, typed.lower(), name_l).ratio()
            if ratio >= FUZZY_CUTOFF:
                fuzzy_variants.setdefault(typed, 0)
                fuzzy_variants[typed] += 1
                fuzzy_attempt_ids.append(a.id)
        if fuzzy_attempt_ids:
            f_qs = QuizAttempt.objects.filter(id__in=fuzzy_attempt_ids)
            f_agg = f_qs.aggregate(avg_pct=Avg("percentage"), passed=Count("id", filter=Q(passed=True)))
            fuzzy = {
                "total": len(fuzzy_attempt_ids),
                "avg_pct": round(f_agg["avg_pct"] or 0, 1),
                "pass_rate": round((f_agg["passed"] / len(fuzzy_attempt_ids) * 100), 1),
                "variants": sorted(fuzzy_variants.items(), key=lambda kv: -kv[1]),
            }
        else:
            fuzzy = None

        rows.append({
            "training": training,
            "exact": exact,
            "fuzzy": fuzzy,
            "combined_total": exact["total"] + (fuzzy["total"] if fuzzy else 0),
        })

    return render(request, "custom_admin/quizzes/trainer_dashboard.html", {
        "tsig": __import__("quizzes.models", fromlist=["TrainerSignature"]).TrainerSignature.objects.filter(user=request.user).first(),
        "trainer_name": request.user.name or request.user.mobile,
        "rows": rows,
        # 2026-12-01: approved trainers add their own trainings (quizzes/trainer_accounts.py).
        "quizzes": Quizzes.objects.filter(status=True).order_by("title").only("id", "title"),
        "today": date.today().isoformat(),
        "no_email": not (request.user.email or "").strip(),
    })


@method_decorator(staff_member_required(login_url="adminLogin"), name="dispatch")
class QuizAnalyticsView(View):

    def get(self, request):
        include_demo = request.GET.get("demo") == "1"

        try:
            days = int(request.GET.get("days", 30))
        except ValueError:
            days = 30
        if days not in ALLOWED_ANALYTICS_DAYS:
            days = 30

        # Custom date range (?from=&to=) takes over from the 7/30/90-day
        # presets the moment either is given -- an admin picking an exact
        # period (e.g. "just the Bio-Enzyme workshop week") wants that
        # range respected everywhere on this page, not just the trend
        # chart the old days-only filter secretly only ever touched.
        date_from = _parse_analytics_date(request.GET.get("from"))
        date_to = _parse_analytics_date(request.GET.get("to"))
        if date_from and date_to and date_from > date_to:
            date_from, date_to = date_to, date_from
        custom_range = bool(date_from or date_to)

        base = _analytics_base_qs(include_demo, date_from, date_to)

        # KPIs -- one aggregate call.
        kpi = base.aggregate(
            total=Count("id"),
            participants=Count("user", distinct=True),
            avg_pct=Avg("percentage"),
            passed=Count("id", filter=Q(passed=True)),
        )
        total = kpi["total"] or 0
        pass_rate = round((kpi["passed"] / total * 100), 1) if total else 0

        # Score distribution -- one aggregate.
        distribution = base.aggregate(
            low=Count("id", filter=Q(percentage__lt=40)),
            mid=Count("id", filter=Q(percentage__gte=40, percentage__lt=70)),
            high=Count("id", filter=Q(percentage__gte=70)),
        )

        # Most-failed questions -- grouped by snapshot text, NOT question_id,
        # because EditQuizView deletes+recreates Questions on every edit,
        # which would null out question_id on every past response.
        # attempt__kind: QuestionResponse isn't covered by QuizAttempt's
        # default manager, so before-training test answers must be excluded here.
        response_qs = QuestionResponse.objects.filter(attempt__completed_at__isnull=False, attempt__kind="main")
        if not include_demo:
            response_qs = response_qs.filter(attempt__is_demo=False)
        if date_from:
            response_qs = response_qs.filter(attempt__completed_at__date__gte=date_from)
        if date_to:
            response_qs = response_qs.filter(attempt__completed_at__date__lte=date_to)

        most_failed = list(
            response_qs.values("question_text_snapshot")
            .annotate(seen=Count("id"), wrong=Count("id", filter=Q(is_correct=False)))
            .filter(seen__gte=5)
            .annotate(pct_wrong=100.0 * F("wrong") / F("seen"))
            .order_by("-pct_wrong")[:10]
        )

        # Per-quiz breakdown -- aggregated from QuizAttempt (never chain
        # Avg()+Count() through Quizzes' reverse FKs -- that JOIN multiplies
        # rows and silently corrupts the average).
        quiz_breakdown = list(
            base.values("quiz_id", "quiz__title")
            .annotate(
                attempts=Count("id"),
                participants=Count("user", distinct=True),
                avg_pct=Avg("percentage"),
                avg_time=Avg("time_taken_seconds"),
                passed=Count("id", filter=Q(passed=True)),
            )
            .order_by("-attempts")
        )

        # Daily attempts -- fill missing days with 0 so the line doesn't
        # jump across gaps and lie about the trend. A custom date range
        # (date_from/date_to) defines its own span directly; the preset
        # "days" dropdown keeps its old today-minus-N-days window when no
        # custom range is active. `base` is already scoped to date_from/
        # date_to above, so re-filtering by completed_at__date__gte=since
        # here would otherwise silently widen a custom range back out --
        # only apply that extra bound in preset mode.
        if custom_range:
            since = date_from or (date_to - timedelta(days=days - 1))
            until = date_to or timezone.localdate()
            span = (until - since).days + 1
        else:
            since = timezone.localdate() - timedelta(days=days - 1)
            until = timezone.localdate()
            span = days
        daily_rows = (
            (base if custom_range else base.filter(completed_at__date__gte=since))
            .annotate(day=TruncDate("completed_at"))
            .values("day")
            .annotate(n=Count("id"))
        )
        daily_by_date = {row["day"]: row["n"] for row in daily_rows}
        daily_series = [
            {"date": (since + timedelta(days=i)).isoformat(), "count": daily_by_date.get(since + timedelta(days=i), 0)}
            for i in range(span)
        ]

        # Source breakdown -- "Traffic Sources" panel.
        source_breakdown = list(
            base.values("source").annotate(n=Count("id")).order_by("-n")
        )

        # 2026-12-10 (user: "kisne kahan se quiz participate kiya"): where participants took the test from
        # (QuizAttempt.place, fixed at attempt creation from the profile district/state)
        place_breakdown = [
            {**r, "avg_pct": round(r["avg_pct"] or 0, 1)} for r in
            base.exclude(place="").values("place")
            .annotate(attempts=Count("id"), participants=Count("user", distinct=True), avg_pct=Avg("percentage"))
            .order_by("-attempts", "place")
        ]
        place_unknown = base.filter(place="").count()

        chart_data = {
            "distribution": distribution,
            "daily": daily_series,
            "quiz_breakdown": [
                {**row, "avg_pct": round(row["avg_pct"] or 0, 1)} for row in quiz_breakdown
            ],
            "source_breakdown": source_breakdown,
        }

        return render(request, "custom_admin/quizzes/quiz_analytics.html", {
            "total": total,
            "participants": kpi["participants"] or 0,
            "avg_pct": round(kpi["avg_pct"] or 0, 1),
            "pass_rate": pass_rate,
            "distribution": distribution,
            "most_failed": most_failed,
            "pre_post": pre_post_summary(include_demo=include_demo),
            "quiz_breakdown": chart_data["quiz_breakdown"],
            "source_breakdown": source_breakdown,
            "place_breakdown": place_breakdown,
            "place_states": len({r["place"].rsplit(", ", 1)[-1] for r in place_breakdown}),
            "place_unknown": place_unknown,
            "registered_users": User.objects.filter(user_type=2).count(),
            "include_demo": include_demo,
            "days": days,
            "date_from": date_from.isoformat() if date_from else "",
            "date_to": date_to.isoformat() if date_to else "",
            "custom_range": custom_range,
            "chart_data": chart_data,
        })


class _Echo:
    """A file-like object that just hands back what it's given -- lets
    csv.writer stream rows through StreamingHttpResponse instead of
    building the whole CSV in memory first."""

    def write(self, value):
        return value


@staff_member_required(login_url="adminLogin")
def quiz_analytics_export(request):
    include_demo = request.GET.get("demo") == "1"
    date_from = _parse_analytics_date(request.GET.get("from"))
    date_to = _parse_analytics_date(request.GET.get("to"))
    qs = _analytics_base_qs(include_demo, date_from, date_to).select_related("user", "quiz").order_by("id").iterator()

    def rows():
        writer = csv.writer(_Echo())
        yield writer.writerow([
            "attempt_id", "username", "quiz", "score", "total_questions",
            "percentage", "passed", "started_at", "completed_at", "time_taken_seconds",
        ])
        for a in qs:
            yield writer.writerow([
                a.id, a.user.username, a.quiz.title, a.score, a.total_questions,
                round(a.percentage, 1), a.passed, a.started_at, a.completed_at, a.time_taken_seconds,
            ])

    filename = f"sahyog-quiz-attempts-{timezone.localdate().isoformat()}.csv"
    response = StreamingHttpResponse(rows(), content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


PARTICIPANTS_PER_PAGE = 25


@method_decorator(staff_member_required(login_url="adminLogin"), name="dispatch")
class ParticipantsListView(View):
    """Every participant who has completed at least one quiz, with
    aggregated stats. Grouped straight off QuizAttempt (its own fields
    only) -- never annotate these aggregates onto User via the reverse FK,
    that's the same join-multiplication trap noted on quiz_breakdown above,
    except worse here since it would also multiply the distinct-quiz count."""

    def get(self, request):
        q = request.GET.get("q", "").strip()

        rows = (
            QuizAttempt.objects.filter(completed_at__isnull=False, is_demo=False)
            .values(
                "user_id", "user__name", "user__first_name", "user__last_name",
                "user__mobile", "user__email", "user__state__state", "user__district__name",
            )
            .annotate(
                attempts=Count("id"),
                quizzes_taken=Count("quiz_id", distinct=True),
                avg_pct=Avg("percentage"),
                passed=Count("id", filter=Q(passed=True)),
                last_attempt=Max("completed_at"),
            )
            .order_by("-last_attempt")
        )

        if q:
            rows = rows.filter(
                Q(user__name__icontains=q) | Q(user__first_name__icontains=q)
                | Q(user__last_name__icontains=q) | Q(user__mobile__icontains=q)
                | Q(user__email__icontains=q)
            )

        rows = list(rows)
        for row in rows:
            row["avg_pct"] = round(row["avg_pct"] or 0, 1)
            row["pass_rate"] = round(row["passed"] / row["attempts"] * 100, 1) if row["attempts"] else 0
            # Real signups only ever populate first_name/last_name (see
            # SignupForm.save()) -- the legacy `name` field is blank for
            # essentially every participant, which is why this list showed
            # no names at all before this fallback chain was added.
            full_name = f"{row['user__first_name'] or ''} {row['user__last_name'] or ''}".strip()
            row["display_name"] = full_name or row["user__name"] or row["user__mobile"] or "—"

        paginator = Paginator(rows, PARTICIPANTS_PER_PAGE)
        page = paginator.get_page(request.GET.get("page"))

        return render(request, "custom_admin/quizzes/quiz_participants.html", {
            "page_obj": page,
            "q": q,
        })


@method_decorator(staff_member_required(login_url="adminLogin"), name="dispatch")
class ParticipantDetailView(View):
    """One participant's full attempt history -- every quiz they've taken,
    not just one. user_type=2 keeps this from ever resolving to an admin
    account by id guess."""

    def get(self, request, user_id):
        participant = get_object_or_404(User, pk=user_id, user_type=2)

        attempts = (
            QuizAttempt.objects.filter(user=participant, completed_at__isnull=False)
            .select_related("quiz")
            .order_by("-completed_at")
        )
        agg = attempts.aggregate(avg_pct=Avg("percentage"), passed=Count("id", filter=Q(passed=True)))
        total = len(attempts)

        return render(request, "custom_admin/quizzes/quiz_participant_detail.html", {
            "participant": participant,
            "attempts": attempts,
            "total": total,
            "avg_pct": round(agg["avg_pct"] or 0, 1),
            "passed": agg["passed"] or 0,
        })


@method_decorator(staff_member_required(login_url="adminLogin"), name="dispatch")
class AdminAttemptDetailView(View):
    """Question-by-question review of a single attempt, for any participant --
    the staff-only counterpart of QuizResultView (which is locked to
    user=request.user). No such lock here; that's the point of this view."""

    def get(self, request, pk):
        attempt = get_object_or_404(
            QuizAttempt.objects.select_related("user", "quiz"), pk=pk, completed_at__isnull=False
        )
        responses = attempt.responses.select_related("question").order_by("id")

        def option_label(opt_str, options_by_number):
            if not opt_str:
                return "Skipped"
            try:
                n = int(opt_str)
            except ValueError:
                return opt_str
            return options_by_number.get(n, f"Option {n}")

        rows = []
        for r in responses:
            # question is SET_NULL on delete -- if the admin has since edited
            # the quiz (EditQuizView deletes+recreates Questions), only the
            # snapshotted question TEXT survives, never the option-text
            # snapshot, so a deleted question can only be labeled by number.
            options_by_number = dict(r.question.options_list) if r.question else {}
            rows.append({
                "question_text": r.question_text_snapshot,
                "selected_label": option_label(r.selected_option, options_by_number),
                "correct_label": option_label(r.correct_option, options_by_number),
                "is_correct": r.is_correct,
                "explanation": r.explanation_snapshot,
            })

        return render(request, "custom_admin/quizzes/quiz_attempt_detail.html", {
            "attempt": attempt,
            "rows": rows,
        })


@method_decorator(login_required, name="dispatch")
class MyResultsView(View):
    """Participant's own attempt history. Only ever queries
    user=request.user -- no other participant's name, score, or rank is
    ever rendered here."""

    def get(self, request):
        attempts = (
            # is_demo=False -- excludes the auto-closed stale attempts
            # QuizTakeView._get_or_create_attempt() marks that way (see its
            # docstring): those are abandoned/timed-out rows, not a real
            # completed 0-score quiz, and would otherwise show up here as a
            # fake "Fail" entry for a quiz the participant never actually
            # got to answer a single question on.
            QuizAttempt.objects.filter(user=request.user, completed_at__isnull=False, is_demo=False)
            .select_related("quiz")
            .annotate(
                marks=F("score") * MARKS_PER_QUESTION,
                total_marks=F("total_questions") * MARKS_PER_QUESTION,
            )
            .order_by("-completed_at")
        )
        passed_count = sum(1 for a in attempts if a.passed)
        # Same eligibility rule quiz_result.html uses for its "View
        # Certificate" link -- kept in lockstep so a certificate link never
        # appears here for an attempt that would 404 on quiz_certificate.
        certificates_earned = sum(
            1 for a in attempts
            if a.passed and a.quiz.certificate_enabled and a.percentage >= CERTIFICATE_MIN_PERCENTAGE
        )
        return render(request, "custom_admin/quizzes/my_results.html", {
            "attempts": attempts,
            "total_attempts": len(attempts),
            "passed_count": passed_count,
            "certificates_earned": certificates_earned,
            "certificate_min_percentage": CERTIFICATE_MIN_PERCENTAGE,
        })


# ---------------------------------------------------------------------------
# 2026-11-05 security check: authority signature images used to sit in public
# /media/quiz/authorities/signatures/ under guessable names (e.g. the CEO's
# own name), i.e. clean transparent PNGs anyone could download and paste onto
# a forged document. nginx now 404s that folder; the browser gets them only
# through this view: staff/admin always, a participant only for a quiz they
# have PASSED (the same people CertificateView already shows them to).
# Server-side certificate PNG/PDF builders read the file from disk, unaffected.
@login_required
def quiz_signature(request, quiz_id, n):
    from django.http import FileResponse, Http404
    import os
    quiz = get_object_or_404(Quizzes, pk=quiz_id)
    field = {1: quiz.authority1_sign_image, 2: quiz.authority2_sign_image}.get(n)
    if not field or not os.path.exists(field.path):
        raise Http404
    u = request.user
    if not (u.is_staff or getattr(u, "user_type", None) == 1 or
            QuizAttempt.objects.filter(user=u, quiz=quiz, passed=True, is_demo=False).exists()):
        raise Http404
    resp = FileResponse(open(field.path, "rb"))
    resp["Cache-Control"] = "private, max-age=3600"
    resp["X-Content-Type-Options"] = "nosniff"
    return resp

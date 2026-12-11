"""2026-12-10: create/update a whole quiz (meta + questions + 5 translations) from quizzes/quiz_data/<name>.py.

File format:
  META = dict(slug=..., programme=..., certificate_text=..., group_enabled=True,
              title={"en":..., "hi":..., ...}, intro={"en":..., ...})        # intro = one sentence
  Q = [dict(lvl="easy|medium|hard", topic=..., practical=bool, champ=bool (optional), ans=1..4,
            en=(question, [4 options], explanation), hi=(...), mr=(...), gu=(...), ta=(...), te=(...)), ...]
A new quiz copies certificate/signature settings from the SHG quiz (id 3) and starts with status=False
unless --live. Questions are matched by English text, so re-running updates instead of duplicating.
Usage: manage.py load_quiz_file business_plan [--live] [--dry-run]"""
import importlib.util
import os

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from quizzes.models import Language, QuestionTranslation, Questions, Quizzes, QuizTranslation

LANGS = ("hi", "mr", "gu", "ta", "te")
INSTR = {
    "en": ("Instructions:", "Each question carries <strong>10 marks</strong>", "You have <strong>45 seconds</strong> per question",
           "Choose the <strong>correct option (1/2/3/4)</strong>", "Total Marks: <strong>{t}</strong>"),
    "hi": ("निर्देश:", "हर प्रश्न के <strong>10 अंक</strong> हैं", "हर प्रश्न के लिए <strong>45 सेकंड</strong> मिलेंगे",
           "<strong>सही विकल्प (1/2/3/4)</strong> चुनें", "कुल अंक: <strong>{t}</strong>"),
    "mr": ("सूचना:", "प्रत्येक प्रश्नाला <strong>10 गुण</strong>", "प्रत्येक प्रश्नासाठी <strong>45 सेकंद</strong>",
           "<strong>योग्य पर्याय (1/2/3/4)</strong> निवडा", "एकूण गुण: <strong>{t}</strong>"),
    "gu": ("સૂચનાઓ:", "દરેક પ્રશ્નના <strong>10 ગુણ</strong> છે", "દરેક પ્રશ્ન માટે <strong>45 સેકન્ડ</strong> મળશે",
           "<strong>સાચો વિકલ્પ (1/2/3/4)</strong> પસંદ કરો", "કુલ ગુણ: <strong>{t}</strong>"),
    "ta": ("வழிமுறைகள்:", "ஒவ்வொரு கேள்விக்கும் <strong>10 மதிப்பெண்கள்</strong>", "ஒவ்வொரு கேள்விக்கும் <strong>45 விநாடிகள்</strong>",
           "<strong>சரியான விடையை (1/2/3/4)</strong> தேர்ந்தெடுக்கவும்", "மொத்த மதிப்பெண்கள்: <strong>{t}</strong>"),
    "te": ("సూచనలు:", "ప్రతి ప్రశ్నకు <strong>10 మార్కులు</strong>", "ప్రతి ప్రశ్నకు <strong>45 సెకన్లు</strong>",
           "<strong>సరైన ఎంపిక (1/2/3/4)</strong> ఎంచుకోండి", "మొత్తం మార్కులు: <strong>{t}</strong>"),
}


def _desc(lang, intro, total):
    h, *items = INSTR[lang]
    li = "".join(f"<li>{x.format(t=total)}</li>" for x in items)
    return f"<p>{intro}</p><p><strong>{h}</strong></p><ul>{li}</ul>"


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("name")
        parser.add_argument("--live", action="store_true")
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *a, **o):
        path = os.path.join(os.path.dirname(__file__), "..", "..", "quiz_data", o["name"] + ".py")
        if not os.path.exists(path):
            raise CommandError(path)
        spec = importlib.util.spec_from_file_location("qd_" + o["name"], path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        M, rows = m.META, m.Q
        langs = {l.code: l for l in Language.objects.filter(code__in=LANGS)}
        main_n = sum(1 for r in rows if not r.get("champ"))
        per = min(25, main_n)
        with transaction.atomic():
            quiz = Quizzes.objects.filter(slug=M["slug"]).first()
            if not quiz:
                quiz = Quizzes.objects.get(id=3)                     # copy certificate + signature settings
                quiz.pk = quiz.id = None
                quiz.slug = M["slug"]
                quiz.status = False
                quiz.save()
                self.stdout.write(f"created quiz {quiz.id}")
            quiz.title = M["title"]["en"]
            quiz.description = _desc("en", M["intro"]["en"], per * 10)
            quiz.certificate_text = M["certificate_text"]
            quiz.programme = M["programme"]
            quiz.group_enabled = M.get("group_enabled", True)
            quiz.questions_per_attempt = per
            if o["live"]:
                quiz.status = True
            quiz.save()
            for code in LANGS:
                QuizTranslation.objects.update_or_create(quiz=quiz, language=langs[code], defaults=dict(
                    title=M["title"][code], description=_desc(code, M["intro"][code], per * 10)))
            made = upd = 0
            for i, r in enumerate(rows, 1):
                en = r["en"]
                assert len(en[1]) == 4 and r["ans"] in (1, 2, 3, 4) and r["lvl"] in ("easy", "medium", "hard"), (i, r)
                vals = dict(option_1=en[1][0], option_2=en[1][1], option_3=en[1][2], option_4=en[1][3],
                            correct_option=r["ans"], explanation=en[2], topic=r.get("topic", ""), difficulty=r["lvl"],
                            practical=bool(r.get("practical")), champ_only=bool(r.get("champ")))
                q = Questions.all_objects.filter(quiz=quiz, question=en[0]).first()
                if q:
                    for k, v in vals.items():
                        setattr(q, k, v)
                    q.save()
                    upd += 1
                else:
                    q = Questions.all_objects.create(quiz=quiz, question=en[0], **vals)
                    made += 1
                for code in LANGS:
                    t = r[code]
                    assert len(t[1]) == 4, (i, code)
                    QuestionTranslation.objects.update_or_create(question=q, language=langs[code], defaults=dict(
                        question_text=t[0], option_1=t[1][0], option_2=t[1][1], option_3=t[1][2], option_4=t[1][3],
                        explanation=t[2]))
            self.stdout.write(f"quiz {quiz.id} {quiz.slug}: {made} new, {upd} updated, {main_n} main, "
                              f"{len(rows) - main_n} champion-only, live={quiz.status}")
            if o["dry_run"]:
                transaction.set_rollback(True)
                self.stdout.write("dry run: rolled back")

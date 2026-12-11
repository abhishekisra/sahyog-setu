"""2026-12-09 (user: Jaagruk Champion questions "real life example se jude ho, sidhe sidhe nahi" -> "Sirf Champion").
Loads quizzes/champ_data/<quiz_id>.json as champ_only real-life questions with their translations.
Idempotent: a question whose English text already exists for that quiz is updated, not duplicated.
Usage: manage.py load_champ_questions [--quiz 4] [--dry-run]"""
import glob
import json
import os

from django.core.management.base import BaseCommand
from django.db import transaction

from quizzes.models import Language, QuestionTranslation, Questions, Quizzes

LANGS = ("hi", "mr", "gu", "ta", "te", "bn", "or")


class Command(BaseCommand):
    help = "Load Jaagruk Champion real-life questions (champ_only) from quizzes/champ_data/*.json"

    def add_arguments(self, parser):
        parser.add_argument("--quiz", type=int)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *a, **o):
        d = os.path.join(os.path.dirname(__file__), "..", "..", "champ_data")
        files = sorted(glob.glob(os.path.join(d, "*.json")))
        langs = {l.code: l for l in Language.objects.filter(code__in=LANGS)}
        with transaction.atomic():
            for f in files:
                stem = os.path.basename(f).split(".")[0]
                if not stem.isdigit():          # e.g. bnor_src.json (source text, not a quiz file)
                    continue
                qid = int(stem)
                if o["quiz"] and qid != o["quiz"]:
                    continue
                quiz = Quizzes.objects.get(id=qid)
                rows = json.load(open(f, encoding="utf-8"))
                made = upd = 0
                for r in rows:
                    en = r["en"]
                    assert len(en["o"]) == 4 and r["ans"] in (1, 2, 3, 4) and r["lvl"] in ("easy", "medium", "hard"), r
                    q = Questions.all_objects.filter(quiz=quiz, champ_only=True, question=en["q"]).first()
                    vals = dict(option_1=en["o"][0], option_2=en["o"][1], option_3=en["o"][2], option_4=en["o"][3],
                                correct_option=r["ans"], explanation=en["e"], topic=r.get("topic", ""),
                                difficulty=r["lvl"], practical=True, champ_only=True)
                    if q:
                        for k, v in vals.items():
                            setattr(q, k, v)
                        q.save()
                        upd += 1
                    else:
                        q = Questions.all_objects.create(quiz=quiz, question=en["q"], **vals)
                        made += 1
                    for code in LANGS:
                        t = r.get(code)
                        if not t:
                            continue
                        assert len(t["o"]) == 4, (code, en["q"])
                        QuestionTranslation.objects.update_or_create(
                            question=q, language=langs[code],
                            defaults=dict(question_text=t["q"], option_1=t["o"][0], option_2=t["o"][1],
                                          option_3=t["o"][2], option_4=t["o"][3], explanation=t["e"]))
                self.stdout.write(f"quiz {qid} {quiz.title}: {made} new, {upd} updated")
            if o["dry_run"]:
                transaction.set_rollback(True)
                self.stdout.write("dry run: rolled back")

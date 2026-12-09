"""2026-12-09: set each question's level (easy / medium / hard) from real answers.

Per quiz, questions with at least MIN_ANSWERS real answers (finished, not demo) are ranked by how many people got them right:
top 40% = easy, next 35% = medium, the rest = hard. Questions with fewer
answers keep the level they have (new questions keep the level the author
gave them). Runs monthly from /etc/cron.d/sahyog-question-levels; a JSON
copy of the old levels is written to /var/backups before anything changes.

    sahyog-manage regrade_question_levels --dry-run
"""
import json
import os
from datetime import date

from django.core.management.base import BaseCommand
from django.db.models import Count, Q

from quizzes.models import Questions, QuestionResponse

MIN_ANSWERS = 8
BACKUP_DIR = "/var/backups"


class Command(BaseCommand):
    help = "Update question levels (easy/medium/hard) from real answer data."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **opts):
        stats = (
            QuestionResponse.objects
            .filter(attempt__is_demo=False, attempt__completed_at__isnull=False)
            .values("question_id")
            .annotate(n=Count("id"), right=Count("id", filter=Q(is_correct=True)))
        )
        rate = {s["question_id"]: s["right"] / s["n"] for s in stats if s["n"] >= MIN_ANSWERS}

        changes = []
        by_quiz = {}
        for q in Questions.objects.only("id", "quiz_id", "difficulty"):
            by_quiz.setdefault(q.quiz_id, []).append(q)
        for quiz_id, qs in by_quiz.items():
            rated = sorted((q for q in qs if q.id in rate), key=lambda q: -rate[q.id])
            n = len(rated)
            if n < 5:
                continue
            for i, q in enumerate(rated):
                level = "easy" if i < round(n * 0.40) else ("medium" if i < round(n * 0.75) else "hard")
                if level != q.difficulty:
                    changes.append((q, level))

        self.stdout.write(f"{date.today()}: {len(rate)} questions with {MIN_ANSWERS}+ answers, {len(changes)} level changes")
        for q, level in changes[:50]:
            self.stdout.write(f"  quiz {q.quiz_id} q{q.id}: {q.difficulty} -> {level} ({rate[q.id]:.0%} right)")
        if opts["dry_run"] or not changes:
            return

        backup = os.path.join(BACKUP_DIR, f"sahyog_question_levels_{date.today():%Y-%m-%d}.json")
        with open(backup, "w") as f:
            json.dump({q.id: q.difficulty for q, _ in changes}, f)
        for q, level in changes:
            Questions.objects.filter(id=q.id).update(difficulty=level)
        self.stdout.write(f"saved; old levels in {backup}")

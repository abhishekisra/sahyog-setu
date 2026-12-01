"""Email each trainer the weak-topic report of trainings that got new answers (user 2026-12-01).
Run every 15 minutes from /etc/cron.d/sahyog-trainer-reports; sends only after people took part. --dry-run lists what would be sent."""
from django.core.management.base import BaseCommand

from quizzes.trainer_accounts import send_due_reports


class Command(BaseCommand):
    help = "Email trainers their weak-topic report when new answers have come in."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--training", type=int, default=None)

    def handle(self, *args, **o):
        for row in send_due_reports(dry_run=o["dry_run"], force_training=o["training"]):
            self.stdout.write("training %s -> %s: %s (%s weak topics)" % row)
        self.stdout.write("done")

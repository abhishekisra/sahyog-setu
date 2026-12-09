"""2026-12-09 (user: "latest scheme bhi auto aaye ceo ke mail ke approval ke baad live"): weekly import of new
myScheme schemes (hidden) + CEO approval mail. See schemes/new_schemes.py.
Usage: manage.py check_new_schemes [--no-import] [--no-email]"""
from django.core.management.base import BaseCommand

from schemes import new_schemes


class Command(BaseCommand):
    help = "Weekly: import new myScheme schemes as hidden drafts and mail the CEO Approve / Reject buttons."

    def add_arguments(self, parser):
        parser.add_argument("--no-import", action="store_true", help="Only mail what is already pending.")
        parser.add_argument("--no-email", action="store_true")

    def handle(self, *a, **o):
        new = []
        if not o["no_import"]:
            new, log = new_schemes.import_new()
            self.stdout.write(log.strip().splitlines()[-1] if log.strip() else "import: no output")
        rows = new_schemes.pending()
        self.stdout.write(f"new this run={len(new)} waiting for approval={len(rows)}")
        if rows and not o["no_email"]:
            new_schemes.mail(rows, len(new))
            self.stdout.write("mailed CEO")

"""2026-12-09 (user: "google news feed lagao har hafte"): weekly PIB scheme news mail. See schemes/pib_news.py.
Usage: manage.py check_pib_news [--dry-run] [--no-email]"""
from django.core.management.base import BaseCommand

from schemes import pib_news


class Command(BaseCommand):
    help = "Weekly: PIB scheme news (via Google News RSS) matched to our schemes, mailed to the CEO."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--no-email", action="store_true")

    def handle(self, *a, **o):
        found = pib_news.run(dry_run=o["dry_run"], email=not o["no_email"])
        for k, rows in found.items():
            for it in rows:
                self.stdout.write(f"{k.upper():9} {it['title'][:110]}" + (f"  -> ours {[i for i, _ in it['ours']]}" if it.get("ours") else ""))
        self.stdout.write(" ".join(f"{k}={len(v)}" for k, v in found.items()) + (" (dry run)" if o["dry_run"] else ""))

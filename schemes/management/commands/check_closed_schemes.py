"""2026-12-09 (user: "band scheme ... auto lagao khud se hi update ho"): monthly, after check_myscheme_updates.

Switches off live schemes that have closed (myScheme official close date passed, or the scheme's own text says it
ran only until a past date), and mails the CEO the list with "Turn back on" buttons plus a check list
("Turn off" / "Still running"). Rules and files: schemes/closures.py.

Usage: manage.py check_closed_schemes [--dry-run] [--no-email] [--fetch-closes]
  --fetch-closes  read the official close date of every myScheme scheme now (~1 call per scheme, ~25 min)
                  instead of waiting for the monthly check_myscheme_updates run.
"""
import time
import urllib.error

from django.core.management.base import BaseCommand

from schemes import closures
from schemes.models import Schemes


class Command(BaseCommand):
    help = "Monthly: copy myScheme text changes in, switch off closed schemes, mail the CEO (see schemes/closures.py)."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--no-email", action="store_true")
        parser.add_argument("--fetch-closes", action="store_true")

    def handle(self, *a, **o):
        if o["fetch_closes"]:
            from schemes.management.commands import import_myscheme_schemes as imp
            out, errors = [], 0
            for s in Schemes.objects.filter(status=1).exclude(myscheme_slug__isnull=True).exclude(myscheme_slug="").iterator():
                time.sleep(imp.REQUEST_DELAY)
                try:
                    c = imp.fetch_detail(s.myscheme_slug)["data"]["en"]["basicDetails"].get("schemeCloseDate")
                except urllib.error.HTTPError:
                    errors += 1
                    continue
                except Exception:
                    errors += 1
                    continue
                if c:
                    out.append({"id": s.id, "slug": s.myscheme_slug, "close": c})
            closures.save("closes.json", out)
            self.stdout.write(f"close dates found={len(out)} errors={errors}")
        updated, held = closures.auto_apply_myscheme(dry_run=o["dry_run"])
        for i, t, fs in updated:
            self.stdout.write(f"UPDATED #{i} {t[:70]} -- {', '.join(fs)}")
        for i, t, fs in held:
            self.stdout.write(f"HELD    #{i} {t[:70]} -- edited by hand: {', '.join(fs)}")
        found = closures.find()
        for s, r in found["off"]:
            self.stdout.write(f"OFF   #{s.id} {s.title[:70]} -- {r[:140]}")
            if not o["dry_run"]:
                closures.switch_off(s, r, "automatic monthly check")
        for s, r in found["check"]:
            self.stdout.write(f"CHECK #{s.id} {s.title[:70]} -- {r[:140]}")
        if (found["off"] or found["check"] or updated or held) and not o["dry_run"] and not o["no_email"]:
            closures.mail(found["off"], found["check"], updated, held)
            self.stdout.write("mailed CEO")
        self.stdout.write(f"switched off={len(found['off'])} to check={len(found['check'])}" + (" (dry run)" if o["dry_run"] else ""))

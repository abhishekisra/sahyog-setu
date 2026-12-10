"""Excel sheet of everyone who took a quiz on one day in a place, mailed to the CEO.

2026-12-10 (user: "aaj nagpur mein jitne bhi logo ne quiz diya name, mobile number, score, kisme test diya sab
detail 5 pm mail karna sheet ke roop mein"; chose "All Maharashtra today"): rows = every quiz attempt that day
whose place (District, State -- fixed on the attempt) matches --place. Internal mail to the CEO only (it carries
full mobile numbers); never public.

    sahyog-manage send_place_quiz_sheet --place Maharashtra [--date 2026-12-10] [--dry-run] [--to x@y]
"""
import io
import zoneinfo
from datetime import datetime, time, timedelta

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.core.management.base import BaseCommand
from django.utils.html import escape

IST = zoneinfo.ZoneInfo("Asia/Kolkata")
KIND = {"main": "Full quiz", "champ": "Jaagruk Champion", "short": "Short round", "pre": "Before-training test"}
TEST_NAMES = {"test"}


def _mobile(u):
    gi = getattr(u, "guest_identity", None)
    return (getattr(gi, "mobile", "") or "") or (u.mobile or "")


class Command(BaseCommand):
    help = "Mail the CEO an Excel sheet of one day's quiz participants in a place."

    def add_arguments(self, p):
        p.add_argument("--place", required=True, help="matched inside 'District, State', e.g. Maharashtra or Nagpur")
        p.add_argument("--date", help="YYYY-MM-DD (IST), default today")
        p.add_argument("--to", help="default CEO_EMAIL")
        p.add_argument("--focus", action="append", default=[],
                       help="quiz slug to get its own tab + count in the mail (repeatable), e.g. business-plan")
        p.add_argument("--dry-run", action="store_true", help="write the .xlsx to /tmp, send nothing")

    def handle(self, *a, **o):
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
        from quizzes.models import QuizAttempt

        day = datetime.strptime(o["date"], "%Y-%m-%d").date() if o.get("date") else datetime.now(IST).date()
        start = datetime.combine(day, time.min, IST)
        place = o["place"].strip()
        qs = (QuizAttempt.all_objects
              .filter(started_at__gte=start, started_at__lt=start + timedelta(days=1), is_demo=False, place__icontains=place)
              .select_related("user", "user__guest_identity", "quiz", "training")
              .order_by("started_at"))
        rows = [x for x in qs if ((x.user.name or x.user.get_full_name() or "").strip().lower() not in TEST_NAMES)]

        wb = Workbook()
        ws = wb.active
        ws.title = "All attempts"
        head = ["#", "Name", "Mobile", "District", "State", "Quiz", "Type", "Correct", "Questions", "Score %",
                "Result", "Certificate No.", "Language", "Started (IST)", "Finished (IST)", "Status", "Training"]
        ws.append(head)
        people = {}
        for i, x in enumerate(rows, 1):
            u = x.user
            name = " ".join(w[:1].upper() + w[1:] for w in (u.name or u.get_full_name() or "").split())
            mob = _mobile(u)
            dist, _, st = (x.place or "").partition(", ")
            done = x.completed_at is not None
            ws.append([i, name, mob, dist, st or dist, x.quiz.title, KIND.get(x.kind, x.kind),
                       x.score if done else None, x.total_questions or None,
                       round(x.percentage, 1) if done and x.percentage is not None else None,
                       ("Pass" if x.passed else "Fail") if done else "",
                       x.certificate_id or "", (x.language or "").upper(),
                       x.started_at.astimezone(IST).strftime("%d-%m-%Y %H:%M"),
                       x.completed_at.astimezone(IST).strftime("%d-%m-%Y %H:%M") if done else "",
                       "Finished" if done else "Not finished",
                       (x.training.name if x.training_id else (x.training_other_text or ""))])
            k = mob or f"u{u.pk}"
            pp = people.setdefault(k, {"name": name, "mobile": mob, "district": dist, "quizzes": [], "best": None, "passed": 0})
            if done:
                pp["quizzes"].append(f"{x.quiz.title} ({round(x.percentage or 0)}%)")
                pp["best"] = max(pp["best"] or 0, round(x.percentage or 0))
                pp["passed"] += 1 if x.passed else 0
            else:
                pp["quizzes"].append(f"{x.quiz.title} (not finished)")

        ws2 = wb.create_sheet("One row per person")
        ws2.append(["#", "Name", "Mobile", "District", "Attempts", "Passed", "Best score %", "Quizzes taken"])
        for i, pp in enumerate(sorted(people.values(), key=lambda p: (p["district"], p["name"].lower())), 1):
            ws2.append([i, pp["name"], pp["mobile"], pp["district"], len(pp["quizzes"]), pp["passed"], pp["best"],
                        "; ".join(pp["quizzes"])])

        ws3 = wb.create_sheet("By district")
        ws3.append(["District", "People", "Attempts", "Finished", "Passed"])
        byd = {}
        for x in rows:
            d = (x.place or "").partition(", ")[0]
            b = byd.setdefault(d, {"p": set(), "a": 0, "f": 0, "ok": 0})
            b["p"].add(_mobile(x.user) or x.user_id); b["a"] += 1
            b["f"] += 1 if x.completed_at else 0; b["ok"] += 1 if x.passed and x.completed_at else 0
        for d, b in sorted(byd.items(), key=lambda kv: -kv[1]["a"]):
            ws3.append([d, len(b["p"]), b["a"], b["f"], b["ok"]])

        # 2026-12-10 (user: "business plan quiz mein kitne logo ne participate kiya wo alag se"): own tab per --focus quiz
        focus_lines, focus_sheets = [], []
        for slug in o.get("focus") or []:
            fr = [x for x in rows if x.quiz.slug == slug]
            title = fr[0].quiz.title if fr else slug
            fs = wb.create_sheet(title[:28] or slug[:28])
            fs.append(["#", "Name", "Mobile", "District", "Type", "Correct", "Questions", "Score %", "Result", "Finished (IST)"])
            seen = set()
            for i, x in enumerate(fr, 1):
                u = x.user
                done = x.completed_at is not None
                seen.add(_mobile(u) or u.pk)
                fs.append([i, " ".join(w[:1].upper() + w[1:] for w in (u.name or u.get_full_name() or "").split()), _mobile(u),
                           (x.place or "").partition(", ")[0], KIND.get(x.kind, x.kind), x.score if done else None,
                           x.total_questions or None, round(x.percentage, 1) if done and x.percentage is not None else None,
                           ("Pass" if x.passed else "Fail") if done else "Not finished",
                           x.completed_at.astimezone(IST).strftime("%d-%m-%Y %H:%M") if done else ""])
            for r in fs.iter_rows(min_row=2, min_col=3, max_col=3):
                for c in r:
                    c.number_format = "@"
            fin = [x for x in fr if x.completed_at]
            focus_lines.append(f"<b>{escape(title)}</b>: {len(seen)} people, {len(fr)} attempts, {len(fin)} finished, "
                               f"{sum(1 for x in fin if x.passed)} passed (own tab in the sheet).")
            focus_sheets.append(fs)

        fill = PatternFill("solid", fgColor="1F3A2A")
        for sh in (ws, ws2, ws3, *focus_sheets):
            for c in sh[1]:
                c.font = Font(bold=True, color="FFFFFF"); c.fill = fill; c.alignment = Alignment(vertical="center", wrap_text=True)
            sh.freeze_panes = "A2"
            for col in sh.columns:
                w = max(len(str(c.value or "")) for c in col)
                sh.column_dimensions[get_column_letter(col[0].column)].width = min(max(8, w + 2), 60)
            sh.auto_filter.ref = sh.dimensions
        for r in ws.iter_rows(min_row=2, min_col=3, max_col=3):
            for c in r:
                c.number_format = "@"
        for r in ws2.iter_rows(min_row=2, min_col=3, max_col=3):
            for c in r:
                c.number_format = "@"

        buf = io.BytesIO(); wb.save(buf)
        fname = f"Sahyog_quiz_{place.replace(' ', '_')}_{day:%d-%m-%Y}.xlsx"
        finished = sum(1 for x in rows if x.completed_at)
        passed = sum(1 for x in rows if x.completed_at and x.passed)
        if o["dry_run"]:
            path = f"/tmp/{fname}"
            open(path, "wb").write(buf.getvalue())
            self.stdout.write(f"{len(rows)} attempts, {len(people)} people, {finished} finished, {passed} passed -> {path}")
            for ln in focus_lines:
                self.stdout.write(ln)
            return
        to = o.get("to") or getattr(settings, "CEO_EMAIL", "") or "aabhishek218@gmail.com"
        dist_rows = "".join(f"<tr><td style='padding:4px 10px'>{escape(d)}</td><td style='padding:4px 10px;text-align:right'>{len(b['p'])}</td>"
                            f"<td style='padding:4px 10px;text-align:right'>{b['a']}</td><td style='padding:4px 10px;text-align:right'>{b['ok']}</td></tr>"
                            for d, b in sorted(byd.items(), key=lambda kv: -kv[1]["a"]))
        html = (f"<div style='font-family:Arial,sans-serif;font-size:14px;color:#17281f'>"
                f"<p><b>Sahyog Setu quiz participants: {escape(place)}, {day:%d %b %Y}</b></p>"
                f"<p>{len(people)} people, {len(rows)} attempts, {finished} finished, {passed} passed. "
                f"Full list (name, mobile, district, quiz, score, result, certificate) is in the attached Excel sheet.</p>"
                + "".join(f"<p>{ln}</p>" for ln in focus_lines) +
                f""
                f"<table style='border-collapse:collapse;border:1px solid #ccc'><tr style='background:#1f3a2a;color:#fff'>"
                f"<th style='padding:4px 10px;text-align:left'>District</th><th style='padding:4px 10px'>People</th>"
                f"<th style='padding:4px 10px'>Attempts</th><th style='padding:4px 10px'>Passed</th></tr>{dist_rows}</table>"
                f"<p style='color:#777;font-size:12px'>Contains mobile numbers: internal only, please do not forward outside ULF.</p></div>")
        msg = EmailMultiAlternatives(f"Sahyog quiz sheet: {place}, {day:%d-%m-%Y} ({len(people)} people)",
                                     f"{len(people)} people, {len(rows)} attempts. Excel attached.",
                                     settings.DEFAULT_FROM_EMAIL or settings.EMAIL_HOST_USER, [to])
        msg.attach_alternative(html, "text/html")
        msg.attach(fname, buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        msg.send()
        self.stdout.write(f"sent to {to}: {len(rows)} attempts, {len(people)} people")

"""2026-12-10 (user: "report aaye date wise, session wise, topic wise, jitna detail ho sake ceo ko mail par ...
jitne bhi use karenge kal morning mein 8 am mail"): every morning at 08:00 IST the CEO gets a full report of
the previous day's quiz use on Sahyog Setu.

Sections: totals, last 7 days (date-wise), quiz-wise, sessions (trainer session codes + group quiz shows),
training-wise, topic-wise, level-wise, most-missed questions, place-wise, language / source / hour, and the
list of every participant (name, quiz, score, place -- never a mobile number). Demo and staff test attempts
are left out, as everywhere else. A day with no use gets a one-line mail.

    sahyog-manage send_daily_quiz_report --dry-run            # yesterday, writes the HTML to /tmp, sends nothing
    sahyog-manage send_daily_quiz_report --date 2026-12-09
"""
import datetime as dt
from collections import Counter, defaultdict
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils.html import escape

from quizzes.models import (DailyAnswer, GroupQuizShow, QuestionResponse, QuizAttempt, QuizSession,
                            SessionParticipant)
from quizzes.trainer_accounts import CEO_EMAIL, SITE, _send

IST = ZoneInfo("Asia/Kolkata")
KIND_LABEL = {"main": "Full quiz", "short": "Short round (10)", "champ": "Jaagruk Champion", "pre": "Before-training test"}
LEVEL_LABEL = {"easy": "Easy", "medium": "Medium", "hard": "Hard"}
SOURCE_LABEL = {"direct": "Direct / website", "whatsapp": "WhatsApp", "qr": "QR code", "sms": "SMS",
                "facebook": "Facebook", "email": "Email"}
LANG_LABEL = {"en": "English", "hi": "Hindi", "mr": "Marathi", "gu": "Gujarati", "ta": "Tamil", "te": "Telugu"}
MAX_PEOPLE_ROWS = 150

# ---------------------------------------------------------------- small HTML helpers (email-safe inline CSS)
TH = "padding:6px 8px;background:#1f4d36;color:#fff;font-size:12px;text-align:left;white-space:nowrap"
TD = "padding:5px 8px;border-bottom:1px solid #e3e8e5;font-size:13px;vertical-align:top"


def pct(a, b):
    return round(a * 100 / b) if b else None


def p_txt(v):
    return "—" if v is None else f"{v}%"


def colour(v):
    if v is None:
        return "#555"
    return "#b3261e" if v < 50 else ("#9a6700" if v < 70 else "#1b7a3d")


def table(head, rows, note=""):
    if not rows:
        return f"<p style='color:#777;font-size:13px'>{note or 'Nothing in this period.'}</p>"
    h = "".join(f"<th style='{TH}'>{escape(x)}</th>" for x in head)
    b = "".join("<tr>" + "".join(f"<td style='{TD}'>{c}</td>" for c in r) + "</tr>" for r in rows)
    return (f"<table cellspacing='0' cellpadding='0' style='border-collapse:collapse;width:100%;margin:4px 0 6px'>"
            f"<tr>{h}</tr>{b}</table>" + (f"<p style='color:#777;font-size:12px;margin:0'>{note}</p>" if note else ""))


def h2(t):
    return f"<h3 style='font-size:16px;color:#1f4d36;margin:22px 0 6px;border-bottom:2px solid #d9b44a;padding-bottom:3px'>{t}</h3>"


def score_cell(v):
    return f"<b style='color:{colour(v)}'>{p_txt(v)}</b>"


def bar(n, top, width=120):
    w = int(width * n / top) if top else 0
    return f"<span style='display:inline-block;height:9px;width:{w}px;background:#d9b44a;border-radius:2px'></span> {n}"


# ---------------------------------------------------------------- data
def day_bounds(day):
    start = dt.datetime.combine(day, dt.time.min, tzinfo=IST)
    return start, start + dt.timedelta(days=1)


def real_attempts():
    return QuizAttempt.all_objects.filter(is_demo=False)


def build(day):
    start, end = day_bounds(day)
    active = Q(started_at__gte=start, started_at__lt=end) | Q(completed_at__gte=start, completed_at__lt=end)
    atts = list(real_attempts().filter(active).select_related("quiz", "user", "training", "training__trainer")
                .order_by("started_at"))
    done = [a for a in atts if a.completed_at and start <= a.completed_at < end]
    left = [a for a in atts if not a.completed_at]
    resp = list(QuestionResponse.objects.filter(answered_at__gte=start, answered_at__lt=end, attempt__is_demo=False)
                .select_related("question", "attempt__quiz"))
    sessions = list(QuizSession.objects.filter(Q(created_at__gte=start, created_at__lt=end) |
                                               Q(participants__joined_at__gte=start, participants__joined_at__lt=end))
                    .distinct().select_related("quiz", "training", "started_by", "district", "state"))
    shows = list(GroupQuizShow.objects.filter(finished_at__gte=start, finished_at__lt=end).select_related("quiz", "host"))
    daily = list(DailyAnswer.objects.filter(day=day))
    return dict(day=day, start=start, end=end, atts=atts, done=done, left=left, resp=resp,
                sessions=sessions, shows=shows, daily=daily)


def people_of(atts):
    return {a.user_id for a in atts}


def render(d):
    day, atts, done, left, resp = d["day"], d["atts"], d["done"], d["left"], d["resp"]
    main_done = [a for a in done if a.kind in ("main", "short", "pre")]
    champ = [a for a in atts if a.kind == "champ"]
    certs = [a for a in done if a.certificate_issued_at and d["start"] <= a.certificate_issued_at < d["end"]]
    passed = [a for a in main_done if a.passed]
    right = sum(1 for r in resp if r.is_correct)
    group_people = sum(int(g.get("members") or 0) for s in d["shows"] for g in (s.groups or []) if g.get("members"))
    first_time = {a.user_id for a in atts} - set(
        real_attempts().filter(started_at__lt=d["start"]).values_list("user_id", flat=True))

    out = [f"<div style='font-family:Arial,sans-serif;color:#17281f;max-width:820px'>"
           f"<div style='font-size:20px;font-weight:700'>Sahyog Setu · Daily Quiz Report</div>"
           f"<div style='color:#555;margin-bottom:10px'>{day.strftime('%A, %d %B %Y')} (IST, full day)</div>"]

    # ---- totals
    tiles = [("People", len(people_of(atts))), ("First-time", len(first_time)), ("Quizzes started", len(atts)),
             ("Finished", len(done)), ("Left unfinished", len(left)),
             ("Average score", p_txt(round(sum(a.percentage for a in main_done) / len(main_done)) if main_done else None)),
             ("Passed", f"{len(passed)}/{len(main_done)}"), ("Certificates", len(certs)),
             ("Answers given", len(resp)), ("Answers right", p_txt(pct(right, len(resp)))),
             ("Group shows", len(d["shows"])), ("People in group shows", group_people),
             ("Trainer sessions", len(d["sessions"])), ("Champion games", len(champ)),
             ("Today's Question answers", len(d["daily"]))]
    out.append("<table cellspacing='6' style='width:100%'><tr>" + "".join(
        f"<td style='background:#f2f6f3;border-radius:8px;padding:8px;text-align:center;width:20%'>"
        f"<div style='font-size:20px;font-weight:700;color:#1f4d36'>{v}</div>"
        f"<div style='font-size:11px;color:#555'>{k}</div></td>" + ("</tr><tr>" if i % 5 == 4 else "")
        for i, (k, v) in enumerate(tiles)) + "</tr></table>")

    # ---- date-wise, last 7 days
    out.append(h2("Date-wise: last 7 days"))
    rows, series = [], []
    for k in range(6, -1, -1):
        dd = day - dt.timedelta(days=k)
        s, e = day_bounds(dd)
        q = real_attempts().filter(Q(started_at__gte=s, started_at__lt=e) | Q(completed_at__gte=s, completed_at__lt=e))
        fin = q.filter(completed_at__gte=s, completed_at__lt=e, kind__in=("main", "short", "pre"))
        avg = [a for a in fin.values_list("percentage", flat=True)]
        series.append((dd, q.count(), len(set(q.values_list("user_id", flat=True))),
                       fin.count(), round(sum(avg) / len(avg)) if avg else None,
                       GroupQuizShow.objects.filter(finished_at__gte=s, finished_at__lt=e).count()))
    top = max((x[1] for x in series), default=0)
    for dd, n, ppl, fin, avg, gs in series:
        label = dd.strftime("%a %d %b") + (" <b>(report day)</b>" if dd == day else "")
        rows.append([label, ppl, bar(n, top), fin, score_cell(avg), gs])
    out.append(table(["Date", "People", "Quizzes started", "Finished", "Avg score", "Group shows"], rows))

    # ---- quiz-wise
    out.append(h2("Quiz-wise"))
    byq = defaultdict(list)
    for a in atts:
        byq[a.quiz].append(a)
    rows = []
    for qz, xs in sorted(byq.items(), key=lambda kv: -len(kv[1])):
        fin = [a for a in xs if a.completed_at and a.kind != "champ"]
        kinds = Counter(KIND_LABEL.get(a.kind, a.kind) for a in xs)
        rows.append([escape(qz.title), len({a.user_id for a in xs}), len(xs), len(fin),
                     sum(1 for a in xs if not a.completed_at),
                     score_cell(round(sum(a.percentage for a in fin) / len(fin)) if fin else None),
                     f"{sum(1 for a in fin if a.passed)}/{len(fin)}",
                     "<br>".join(f"{escape(k)}: {v}" for k, v in kinds.most_common())])
    out.append(table(["Quiz", "People", "Started", "Finished", "Unfinished", "Avg", "Passed", "Type"], rows))

    # ---- sessions
    out.append(h2("Session-wise"))
    rows = []
    for s in d["sessions"]:
        parts = SessionParticipant.objects.filter(session=s)
        uids = list(parts.values_list("user_id", flat=True))
        sa = [a for a in real_attempts().filter(user_id__in=uids, quiz=s.quiz, completed_at__isnull=False)
              .exclude(kind="champ")]
        place = ", ".join(x for x in (s.village, s.district.name if s.district_id else "",
                                       s.state.state if s.state_id else "") if x)
        trainer = s.training.trainer if s.training_id else s.started_by
        rows.append([f"<b>{escape(s.code)}</b>", escape(s.quiz.title), escape(s.training.name if s.training_id else "—"),
                     escape(getattr(trainer, "name", "") or getattr(trainer, "username", "") or "—"), escape(place or "—"),
                     len(uids), len(sa), score_cell(round(sum(a.percentage for a in sa) / len(sa)) if sa else None),
                     s.created_at.astimezone(IST).strftime("%d %b %H:%M")])
    out.append("<div style='font-weight:700;font-size:13px;margin-top:6px'>Trainer sessions (session code)</div>")
    out.append(table(["Code", "Quiz", "Training", "Trainer", "Place", "Joined", "Finished", "Avg", "Started"], rows,
                     "No trainer session was used on this day."))
    rows = []
    from quizzes.group_show import group_stats
    for s in d["shows"]:
        gs = [(i, g) for i, g in enumerate(s.groups or [])]
        lines, asked_t, right_t = [], 0, 0
        for i, g in gs:
            st = group_stats(s, i)
            asked_t += st["asked"]; right_t += st["right"]
            where = ", ".join(x for x in (g.get("village"), g.get("district"), g.get("state")) if x)
            lines.append(f"{escape(g.get('name') or 'Group ' + str(i + 1))} ({g.get('members') or '?'} people"
                         f"{', ' + escape(where) if where else ''}): {st['right']}/{st['asked']}")
        host = getattr(s.host, "name", "") or getattr(s.host, "username", "") or "Guest host"
        rows.append([escape(s.quiz.title), escape(host), escape(s.place or "—"), len(gs),
                     sum(int(g.get("members") or 0) for _, g in gs), score_cell(pct(right_t, asked_t)),
                     "<br>".join(lines), s.finished_at.astimezone(IST).strftime("%H:%M")])
    out.append("<div style='font-weight:700;font-size:13px;margin-top:10px'>Group quiz shows</div>")
    out.append(table(["Quiz", "Host", "Place", "Groups", "People", "Right", "Groups (right/asked)", "Ended"], rows,
                     "No group quiz show finished on this day."))

    # ---- training-wise
    out.append(h2("Training-wise (training the participant named)"))
    byt = defaultdict(list)
    for a in done:
        if a.kind == "champ":
            continue
        key = (a.training.name if a.training_id else (a.training_other_text.strip() or "Not named"),
               (getattr(a.training.trainer, "name", "") or "") if a.training_id and a.training.trainer_id else "")
        byt[key].append(a)
    rows = [[escape(k[0]), escape(k[1] or "—"), len({a.user_id for a in xs}), len(xs),
             score_cell(round(sum(a.percentage for a in xs) / len(xs)))]
            for k, xs in sorted(byt.items(), key=lambda kv: -len(kv[1]))]
    out.append(table(["Training", "Trainer", "People", "Finished", "Avg"], rows))

    # ---- topic-wise
    out.append(h2("Topic-wise (all answers given on this day)"))
    byt = defaultdict(lambda: [0, 0, set()])
    for r in resp:
        t = (r.question.topic if r.question_id and getattr(r.question, "topic", "") else "Other")
        k = (r.attempt.quiz.title, t)
        byt[k][0] += 1; byt[k][1] += int(r.is_correct); byt[k][2].add(r.attempt.user_id)
    rows = sorted(byt.items(), key=lambda kv: (pct(kv[1][1], kv[1][0]) or 0, -kv[1][0]))
    out.append(table(["Quiz", "Topic", "Answers", "People", "Right", ""],
                     [[escape(k[0]), escape(k[1]), v[0], len(v[2]), score_cell(pct(v[1], v[0])),
                       "<span style='color:#b3261e;font-size:12px'>teach again</span>" if (pct(v[1], v[0]) or 0) < 50 and v[0] >= 5 else ""]
                      for k, v in rows],
                     "Weakest first. 'Teach again' = under 50% right with at least 5 answers."))

    # ---- level-wise
    out.append(h2("Level-wise"))
    byl = defaultdict(lambda: [0, 0])
    for r in resp:
        if not r.question_id:
            continue
        for k in (LEVEL_LABEL.get(r.question.difficulty, r.question.difficulty or "—"),) + (
                ("Real-life",) if (r.question.practical or getattr(r.question, "champ_only", False)) else ()):
            byl[k][0] += 1; byl[k][1] += int(r.is_correct)
    out.append(table(["Level", "Answers", "Right"],
                     [[k, v[0], score_cell(pct(v[1], v[0]))] for k, v in
                      sorted(byl.items(), key=lambda kv: ["Easy", "Medium", "Hard", "Real-life"].index(kv[0])
                             if kv[0] in ("Easy", "Medium", "Hard", "Real-life") else 9)]))

    # ---- most missed questions
    out.append(h2("Most-missed questions (3+ answers)"))
    byq2 = defaultdict(lambda: [0, 0, ""])
    for r in resp:
        k = r.question_id or r.question_text_snapshot[:80]
        byq2[k][0] += 1; byq2[k][1] += int(r.is_correct)
        byq2[k][2] = (r.attempt.quiz.title, r.question_text_snapshot)
    miss = sorted([v for v in byq2.values() if v[0] >= 3], key=lambda v: (pct(v[1], v[0]), -v[0]))[:12]
    out.append(table(["Question", "Quiz", "Answers", "Right"],
                     [[escape(v[2][1][:140]), escape(v[2][0]), v[0], score_cell(pct(v[1], v[0]))] for v in miss],
                     "" if miss else "No question had 3 or more answers."))

    # ---- place-wise
    out.append(h2("Place-wise (where the test was taken)"))
    byp = defaultdict(list)
    for a in atts:
        byp[a.place or "District not given"].append(a)
    rows = []
    for p, xs in sorted(byp.items(), key=lambda kv: -len(kv[1])):
        fin = [a for a in xs if a.completed_at and a.kind != "champ"]
        rows.append([escape(p), len({a.user_id for a in xs}), len(xs), len(fin),
                     score_cell(round(sum(a.percentage for a in fin) / len(fin)) if fin else None)])
    out.append(table(["District, State", "People", "Started", "Finished", "Avg"], rows))

    # ---- language / source / hour
    out.append(h2("Language, source and time of day"))
    lang = Counter(LANG_LABEL.get(a.language, a.language) for a in atts)
    src = Counter(SOURCE_LABEL.get(a.source, a.source) for a in atts)
    hours = Counter(a.started_at.astimezone(IST).hour for a in atts)
    peak = max(hours.values(), default=0)
    small = lambda c: "<br>".join(f"{escape(k)}: <b>{v}</b>" for k, v in c.most_common()) or "—"
    hour_txt = "<br>".join(f"{h:02d}:00–{h + 1:02d}:00 &nbsp;{bar(hours[h], peak, 90)}" for h in sorted(hours)) or "—"
    out.append(f"<table style='width:100%'><tr><td style='{TD};width:28%'><b>Language</b><br>{small(lang)}</td>"
               f"<td style='{TD};width:28%'><b>Came from</b><br>{small(src)}</td>"
               f"<td style='{TD}'><b>Hour started (IST)</b><br>{hour_txt}</td></tr></table>")

    # ---- people
    out.append(h2("Every participant"))
    rows = []
    for a in atts[:MAX_PEOPLE_ROWS]:
        u = a.user
        name = (getattr(u, "name", "") or u.get_full_name() or "").strip() or "—"
        if a.kind == "champ":
            res = f"Step {(a.extra or {}).get('step', 0)}/12" + (" (ended)" if (a.extra or {}).get("ended") else "")
        elif a.completed_at:
            res = score_cell(round(a.percentage)) + (" ✓" if a.passed else "")
        else:
            res = "<span style='color:#9a6700'>left unfinished</span>"
        rows.append([a.started_at.astimezone(IST).strftime("%H:%M"), escape(name.title()), escape(a.quiz.title),
                     KIND_LABEL.get(a.kind, a.kind), res, escape(a.place or "—"),
                     escape(a.training.name if a.training_id else (a.training_other_text or "—")),
                     "Yes" if a.certificate_issued_at else ""])
    out.append(table(["Time", "Name", "Quiz", "Type", "Result", "Place", "Training", "Certificate"], rows,
                     f"Showing the first {MAX_PEOPLE_ROWS} of {len(atts)}." if len(atts) > MAX_PEOPLE_ROWS else
                     "Mobile numbers are never included in this report."))

    out.append(f"<p style='margin-top:20px'><a href='{SITE}/quiz-analytics/?from={day.isoformat()}&to={day.isoformat()}'"
               f" style='color:#1f4d36;font-weight:700'>Open this day in Quiz Analytics</a> · "
               f"<a href='{SITE}/quiz-analytics/insights/' style='color:#1f4d36;font-weight:700'>Knowledge Insights</a></p>"
               "<p style='color:#777;font-size:12px'>Automatic report from Sahyog Setu, sent every day at 8:00 AM "
               "for the previous day. Demo and staff test attempts are left out.</p></div>")
    return "".join(out)


def empty_mail(day):
    return (f"<div style='font-family:Arial,sans-serif;color:#17281f'><b>Sahyog Setu · Daily Quiz Report</b><br>"
            f"{day.strftime('%A, %d %B %Y')}<p>Nobody used the quizzes on this day: no quiz, no group show, "
            f"no session and no Today's Question answer.</p>"
            f"<p style='color:#777;font-size:12px'>Automatic report, sent every day at 8:00 AM.</p></div>")


class Command(BaseCommand):
    help = "Email the CEO the full quiz report of the previous day (IST)."

    def add_arguments(self, parser):
        parser.add_argument("--date", help="YYYY-MM-DD (default: yesterday, IST)")
        parser.add_argument("--dry-run", action="store_true", help="write the HTML to /tmp, send nothing")
        parser.add_argument("--to", default=CEO_EMAIL)

    def handle(self, *args, **o):
        day = (dt.date.fromisoformat(o["date"]) if o["date"]
               else dt.datetime.now(IST).date() - dt.timedelta(days=1))
        d = build(day)
        used = d["atts"] or d["shows"] or d["sessions"] or d["daily"]
        html = render(d) if used else empty_mail(day)
        ppl = len(people_of(d["atts"]))
        subject = (f"Sahyog Setu quiz report {day.strftime('%d %b %Y')}: {ppl} people, {len(d['done'])} finished"
                   + (f", {len(d['shows'])} group show(s)" if d["shows"] else "")) if used else \
            f"Sahyog Setu quiz report {day.strftime('%d %b %Y')}: no use"
        self.stdout.write(f"{day}: {subject}")
        if o["dry_run"]:
            path = f"/tmp/sahyog_daily_quiz_report_{day}.html"
            with open(path, "w") as fh:
                fh.write(html)
            self.stdout.write(f"dry run, written to {path}")
            return
        _send(o["to"], subject, html)
        self.stdout.write(f"sent to CEO")

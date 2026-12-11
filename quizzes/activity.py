"""Quiz activity numbers for the ULF MIS dashboard (2026-12-10, user: "sahyog setu quiz dashboard banao mis mein",
picked "Activity dashboard"). Counts only -- no names, mobiles or any personal data leave this server.

GET /quiz-analytics/activity-feed/?from=YYYY-MM-DD&to=YYYY-MM-DD  (header X-Feed-Key = SAHYOG_MIS_FEED_KEY)
Default range: last 30 days (IST). Demo attempts, staff accounts and test names are left out everywhere.
"""
import hmac
import os
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.http import JsonResponse

from .models import GroupQuizShow, QuizAttempt

IST = ZoneInfo("Asia/Kolkata")
KIND = {"main": "Full quiz", "short": "Short round", "champ": "Jaagruk Champion", "pre": "Before-training test"}
LANG = {"en": "English", "hi": "Hindi", "mr": "Marathi", "gu": "Gujarati", "ta": "Tamil", "te": "Telugu", "bn": "Bengali", "or": "Odia"}
SOURCE = {"direct": "Website / link", "qr": "QR code (trainer session)", "whatsapp": "WhatsApp link", "story": "Status image",
          "facebook": "Facebook", "group": "Group show"}
TEST_NAMES = {"test", "testing", "demo"}
BIG_DAY = 15          # a place with this many attempts on one day is listed as an event


def _real(qs):
    return qs.filter(is_demo=False, user__is_staff=False).select_related("user", "quiz")


def _is_test(u):
    n = (u.get_full_name() or "").strip().lower()
    return n in TEST_NAMES


def _day(dt):
    return dt.astimezone(IST).date()


def _split_place(p):
    d, _, s = (p or "").partition(", ")
    return d.strip(), (s or d).strip()


def _block(rows):
    """attempts / people / finished / passed / certificates / pass % / average % for a list of attempts."""
    fin = [a for a in rows if a.completed_at]
    passed = [a for a in fin if a.passed]
    return {
        "attempts": len(rows),
        "people": len({a.user_id for a in rows}),
        "finished": len(fin),
        "passed": len(passed),
        "certificates": sum(1 for a in rows if a.certificate_id),
        "pass_pct": round(len(passed) * 100 / len(fin)) if fin else None,
        "avg_pct": round(sum(a.percentage or 0 for a in fin) / len(fin)) if fin else None,
        "unfinished_pct": round((len(rows) - len(fin)) * 100 / len(rows)) if rows else None,
    }


def activity_summary(dfrom, dto):
    allrows = [a for a in _real(QuizAttempt.all_objects.all()) if not _is_test(a.user)]
    today = datetime.now(IST).date()
    in_range = [a for a in allrows if dfrom <= _day(a.started_at) <= dto]

    def since(days):
        return [a for a in allrows if _day(a.started_at) > today - timedelta(days=days)]

    out = {
        "from": dfrom.isoformat(), "to": dto.isoformat(), "today": today.isoformat(),
        "totals": {"all_time": _block(allrows), "today": _block(since(1)), "last_7": _block(since(7)),
                   "last_30": _block(since(30)), "range": _block(in_range)},
    }
    first_play = {}
    for a in sorted(allrows, key=lambda x: x.started_at):
        first_play.setdefault(a.user_id, _day(a.started_at))
    out["totals"]["range"]["new_people"] = sum(1 for u, d in first_play.items() if dfrom <= d <= dto)

    # day by day inside the range (every day, zeros included, so the chart has no gaps)
    by_day = defaultdict(list)
    for a in in_range:
        by_day[_day(a.started_at)].append(a)
    days, d = [], dfrom
    while d <= dto:
        b = _block(by_day.get(d, []))
        days.append({"date": d.isoformat(), "attempts": b["attempts"], "people": b["people"], "passed": b["passed"]})
        d += timedelta(days=1)
    out["days"] = days

    # last 12 months, all time basis
    months = []
    y, m = today.year, today.month
    for _ in range(12):
        rows = [a for a in allrows if (lambda x: (x.year, x.month))(_day(a.started_at)) == (y, m)]
        b = _block(rows)
        months.append({"month": f"{y}-{m:02d}", "attempts": b["attempts"], "people": b["people"], "passed": b["passed"]})
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    out["months"] = list(reversed(months))

    def group(keyf, label=lambda k: k):
        g = defaultdict(list)
        for a in in_range:
            g[keyf(a)].append(a)
        res = []
        for k, rows in g.items():
            b = _block(rows)
            b["name"] = label(k) or "Not given"
            b["last"] = max(_day(a.started_at) for a in rows).isoformat()
            res.append(b)
        return sorted(res, key=lambda r: (-r["people"], -r["attempts"]))

    out["by_quiz"] = group(lambda a: (a.quiz_id, a.quiz.title), lambda k: k[1])
    ids = {a.quiz.title: a.quiz_id for a in in_range}
    for r in out["by_quiz"]:
        r["id"] = ids.get(r["name"])
    out["by_state"] = group(lambda a: _split_place(a.place)[1] if a.place else "")
    out["by_district"] = group(lambda a: a.place or "")[:40]
    out["by_language"] = group(lambda a: a.language or "en", lambda k: LANG.get(k, k.upper()))
    out["by_kind"] = group(lambda a: a.kind or "main", lambda k: KIND.get(k, k))
    out["by_source"] = group(lambda a: a.source or "direct", lambda k: SOURCE.get(k, k))
    out["by_training"] = [r for r in group(lambda a: a.training.name if a.training_id else "") if r["name"] != "Not given"][:20]

    # hour of day (IST), range
    hours = Counter(a.started_at.astimezone(IST).hour for a in in_range)
    out["hours"] = [{"hour": h, "attempts": hours.get(h, 0)} for h in range(24)]

    # events: a place with BIG_DAY+ attempts on one day (all time, newest first)
    ev = defaultdict(list)
    for a in allrows:
        if a.place:
            ev[(_day(a.started_at), _split_place(a.place)[1])].append(a)
    events = []
    for (d, state), rows in ev.items():
        if len(rows) >= BIG_DAY:
            b = _block(rows)
            top = Counter(_split_place(a.place)[0] for a in rows).most_common(3)
            qz = Counter(a.quiz.title for a in rows).most_common(3)
            events.append({"date": d.isoformat(), "state": state, "districts": [f"{k} ({n})" for k, n in top],
                           "quizzes": [f"{k} ({n})" for k, n in qz], **b})
    out["events"] = sorted(events, key=lambda e: e["date"], reverse=True)[:15]

    out["certificate_downloads"] = sum(int((a.extra or {}).get("dl") or 0) for a in in_range)
    shows = GroupQuizShow.objects.filter(created_at__date__gte=dfrom, created_at__date__lte=dto)
    out["group_shows"] = {"shows": shows.count(), "finished": shows.filter(finished_at__isnull=False).count()}
    out["note"] = "Demo attempts, staff accounts and test names are not counted. Counts only, no personal data."
    out["generated"] = datetime.now(IST).strftime("%d-%m-%Y %H:%M")
    return out


def quiz_detail(qid, dfrom, dto):
    """2026-12-10 (user: "dashboard aisa ho ki quiz ka pura analysis mil jaye"): everything about one quiz."""
    from . import insights
    from .models import Quizzes
    quiz = Quizzes.objects.filter(id=qid).first()
    if not quiz:
        return None
    rows = [a for a in _real(QuizAttempt.all_objects.filter(quiz_id=qid)) if not _is_test(a.user)]
    rng = [a for a in rows if dfrom <= _day(a.started_at) <= dto]
    fin = [a for a in rng if a.completed_at and a.kind != "champ"]
    out = {"id": quiz.id, "title": quiz.title, "slug": quiz.slug, "live": bool(quiz.is_live),
           "questions_in_bank": quiz.questions.count(), "pass_threshold": quiz.pass_threshold,
           "range": _block(rng), "all_time": _block(rows)}
    # day by day
    by_day = defaultdict(list)
    for a in rng:
        by_day[_day(a.started_at)].append(a)
    days, d = [], dfrom
    while d <= dto:
        b = _block(by_day.get(d, []))
        days.append({"date": d.isoformat(), "attempts": b["attempts"], "people": b["people"], "passed": b["passed"]})
        d += timedelta(days=1)
    out["days"] = days

    def group(keyf, label=lambda k: k):
        g = defaultdict(list)
        for a in rng:
            g[keyf(a)].append(a)
        res = []
        for k, rr in g.items():
            b = _block(rr)
            b["name"] = label(k) or "Not given"
            res.append(b)
        return sorted(res, key=lambda r: (-r["people"], -r["attempts"]))
    out["by_state"] = group(lambda a: _split_place(a.place)[1] if a.place else "")
    out["by_district"] = group(lambda a: a.place or "")[:25]
    out["by_language"] = group(lambda a: a.language or "en", lambda k: LANG.get(k, k.upper()))
    out["by_source"] = group(lambda a: a.source or "direct", lambda k: SOURCE.get(k, k))
    out["by_kind"] = group(lambda a: a.kind or "main", lambda k: KIND.get(k, k))
    out["by_training"] = [r for r in group(lambda a: a.training.name if a.training_id else "") if r["name"] != "Not given"]

    # score spread and time taken (finished full/short rounds)
    bands = [("0-39%", 0, 40), ("40-59%", 40, 60), ("60-74%", 60, 75), ("75-89%", 75, 90), ("90-100%", 90, 101)]
    out["score_bands"] = [{"band": n, "people": sum(1 for a in fin if lo <= (a.percentage or 0) < hi)} for n, lo, hi in bands]
    secs = sorted(a.time_taken_seconds for a in fin if a.time_taken_seconds)
    out["time"] = {"median_min": round(secs[len(secs) // 2] / 60, 1) if secs else None,
                   "fastest_min": round(secs[0] / 60, 1) if secs else None, "slowest_min": round(secs[-1] / 60, 1) if secs else None}
    out["trained75"] = sum(1 for a in fin if (a.percentage or 0) >= 75)
    # people who played more than once: did they get better?
    per = defaultdict(list)
    for a in sorted(fin, key=lambda x: x.started_at):
        per[a.user_id].append(a.percentage or 0)
    rep_ = [v for v in per.values() if len(v) > 1]
    out["repeat"] = {"people": len(per), "played_again": len(rep_),
                     "improved": sum(1 for v in rep_ if max(v[1:]) > v[0]),
                     "avg_gain": round(sum(max(v[1:]) - v[0] for v in rep_) / len(rep_)) if rep_ else None}
    out["certificate_downloads"] = sum(int((a.extra or {}).get("dl") or 0) for a in rng)

    # answers: topics, questions, segments (insights engine; full quiz attempts)
    o = insights.overview(quiz_id=qid, date_from=dfrom, date_to=dto)
    out["answers"] = o["answers"]
    out["correct_pct"] = o["pct"]
    out["topics"] = [{"topic": t["topic"], "answers": t["n"], "pct": t["pct"], "skip_pct": t["skip_pct"], "status": t["label"],
                      "action": insights.action_line(t)} for t in o["topics"]]
    qs = []
    for t in o["topics"]:
        for q in t["questions"]:
            qs.append({"topic": t["topic"], "text": q["text"][:220], "answers": q["n"], "pct": q["pct"], "right": q["right"],
                       "top_wrong": q["top_wrong"], "top_wrong_pct": round(q["top_wrong_n"] * 100 / q["n"]) if q["n"] else 0})
    qs.sort(key=lambda q: (q["pct"] if q["pct"] is not None else 101))
    out["questions"] = qs
    out["segments"] = [{"name": n, "rows": [{"label": str(r["label"]), "answers": r["n"], "pct": r["pct"]} for r in rr]}
                       for n, rr in o["segments"] if n != "State"]
    out["training_effect"] = [{"topic": r["topic"], "trained": r["trained"], "direct": r["direct"], "diff": r["diff"]}
                              for r in o["effect"]]
    out["trainings"] = [{"name": x["training"].name, "trainer": x["trainer_label"], "people": x["people"], "pct": x["pct"],
                         "avg": x["base_pct"]} for x in o["trainings"]]
    out["teach_next"] = [t["topic"] for t in o["teach_next"]]
    out["strong"] = [t["topic"] for t in o["strong"]]
    out["thin_topics"] = [t["topic"] for t in o["thin_topics"]]
    out["dropoff"] = insights.dropoff(qid)
    ch = insights.champion_stats(qid)
    out["champion"] = {k: ch[k] for k in ("plays", "players", "won", "avg_step", "safe1_pct", "safe2_pct", "out_questions")}
    # plain-language findings at the top
    f = []
    R = out["range"]
    if R["attempts"]:
        f.append(f"{R['people']} people took this quiz {R['attempts']} times; {R['pass_pct'] or 0}% of finished attempts passed, average score {R['avg_pct'] or 0}%.")
    if out["teach_next"]:
        f.append("Weakest topics: " + ", ".join(out["teach_next"][:4]) + ".")
    if out["strong"]:
        f.append("Best understood: " + ", ".join(out["strong"][:4]) + ".")
    hard = [q for q in qs if q["answers"] >= 5 and q["pct"] is not None and q["pct"] < 50]
    if hard:
        f.append(f"{len(hard)} question(s) were answered right by fewer than half the people (see Hardest questions).")
    if R["unfinished_pct"] and R["unfinished_pct"] >= 20:
        f.append(f"{R['unfinished_pct']}% of attempts were not finished.")
    if out["repeat"]["played_again"]:
        f.append(f"{out['repeat']['played_again']} people played again; {out['repeat']['improved']} of them scored higher the next time.")
    out["findings"] = f
    return out


def activity_feed(request):
    key = os.environ.get("SAHYOG_MIS_FEED_KEY", "")
    if not key or not hmac.compare_digest(request.headers.get("X-Feed-Key", ""), key):
        return JsonResponse({"error": "forbidden"}, status=403)
    today = datetime.now(IST).date()
    try:
        dto = date.fromisoformat(request.GET.get("to") or today.isoformat())
        dfrom = date.fromisoformat(request.GET.get("from") or (dto - timedelta(days=29)).isoformat())
    except ValueError:
        return JsonResponse({"error": "bad date"}, status=400)
    if dfrom > dto:
        dfrom, dto = dto, dfrom
    if (dto - dfrom).days > 400:
        dfrom = dto - timedelta(days=400)
    if request.GET.get("quiz"):
        try:
            d = quiz_detail(int(request.GET["quiz"]), dfrom, dto)
        except ValueError:
            d = None
        if d is None:
            return JsonResponse({"error": "quiz not found"}, status=404)
        d.update({"from": dfrom.isoformat(), "to": dto.isoformat(), "generated": datetime.now(IST).strftime("%d-%m-%Y %H:%M")})
        return JsonResponse(d)
    return JsonResponse(activity_summary(dfrom, dto))

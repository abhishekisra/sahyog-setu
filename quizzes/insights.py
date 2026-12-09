"""Quiz Insights: 360-degree knowledge analysis (user 2026-12-04: "kis topic par knowledge kam hai, kis topic par
dena chahiye, trainer ko kya improve karna -- 360 degree analysis").

One pass over every answer we hold -- individual quiz answers (completed, non-demo, after-training/direct attempts)
and the main-round answers of finished Group Quiz Shows -- grouped by the question's topic (Questions.topic).

Gives, for any filter (quiz, training, trainer, date range):
  * topic table: correct %, level, the most-missed question, the wrong answer most people believe, the teaching point;
  * "teach next" list: weakest topics first, with a plain action line;
  * training effect: same topic, people who came from a training vs people who took the quiz directly;
  * who is behind: correct % by state, gender, age group, language and mode (alone / group);
  * trainer 360: per training -- score, pass rate, completion, strongest and weakest topics against the
    all-participant average, and concrete improvement points.
Read-only. Nothing here writes to the database.
"""
from collections import defaultdict

from django.db.models import Count
from django.utils import timezone

from .models import GroupQuizShow, QuestionResponse, Questions, QuizAttempt, Quizzes, Training

WEAK_BELOW = 60      # correct % below this -> "Teach again"
REVISE_BELOW = 80    # 60-79 -> "Revise briefly"; 80+ -> "Strong"
MIN_ANSWERS = 5      # fewer answers than this -> "Too few answers" (not judged)
GAP_POINTS = 10      # a training is "behind" / "ahead" on a topic when it differs from the average by this much

LEVEL_LABEL = {"weak": "Teach again", "revise": "Revise briefly", "good": "Strong", "few": "Too few answers"}


TRAINED_PCT = 75     # user 2026-12-04: 75%+ score = trained; everyone who took part = awareness


def level_of(n, pct):
    if n < MIN_ANSWERS or pct is None:
        return "few"
    if pct < WEAK_BELOW:
        return "weak"
    if pct < REVISE_BELOW:
        return "revise"
    return "good"


def _pct(ok, n):
    return round(ok * 100 / n) if n else None


def _age_band(age):
    if not age:
        return "Not given"
    if age < 18:
        return "Under 18"
    if age <= 25:
        return "18-25"
    if age <= 35:
        return "26-35"
    if age <= 50:
        return "36-50"
    return "Above 50"


LANG_NAMES = {"en": "English", "hi": "Hindi", "ta": "Tamil", "te": "Telugu", "gu": "Gujarati", "mr": "Marathi",
              "bn": "Bengali", "pa": "Punjabi", "kn": "Kannada", "ml": "Malayalam", "or": "Odia"}


def _events(quiz_id=None, training_id=None, trainer_id=None, date_from=None, date_to=None, attempt_ids=None):
    """Every answer as a small dict. Also returns the attempt rows (for score / pass / completion)."""
    att = QuizAttempt.objects.filter(completed_at__isnull=False, is_demo=False)
    if quiz_id:
        att = att.filter(quiz_id=quiz_id)
    if training_id:
        att = att.filter(training_id=training_id)
    if trainer_id:
        att = att.filter(training__trainer_id=trainer_id)
    if date_from:
        att = att.filter(completed_at__date__gte=date_from)
    if date_to:
        att = att.filter(completed_at__date__lte=date_to)
    if attempt_ids is not None:
        att = att.filter(id__in=list(attempt_ids) or [0])
    attempts = {a["id"]: a for a in att.values(
        "id", "quiz_id", "training_id", "training__trainer_id", "percentage", "passed", "language",
        "user__gender", "user__age", "user__state__state", "training_other_text", "total_questions", "score")}
    ev = []
    if attempts:
        ids = list(attempts)
        for i in range(0, len(ids), 2000):
            for r in QuestionResponse.objects.filter(attempt_id__in=ids[i:i + 2000], question__isnull=False).values(
                    "attempt_id", "question_id", "selected_option", "is_correct"):
                a = attempts[r["attempt_id"]]
                sel = str(r["selected_option"] or "").strip()
                ev.append({
                    "q": r["question_id"], "ok": bool(r["is_correct"]), "skip": (not r["is_correct"]) and not sel,
                    "choice": sel if sel.isdigit() else "", "mode": "Alone",
                    "trained": bool(a["training_id"] or (a["training_other_text"] or "").strip()),
                    "training": a["training_id"], "trainer": a["training__trainer_id"],
                    "state": a["user__state__state"] or "Not given",
                    "gender": (a["user__gender"] or "Not given").title(),
                    "age": _age_band(a["user__age"]),
                    "lang": LANG_NAMES.get(a["language"] or "en", (a["language"] or "en").upper()),
                })
    if attempt_ids is not None:       # a quiz session: individual answers only
        return ev, list(attempts.values()), [], 0
    shows = GroupQuizShow.objects.filter(finished_at__isnull=False)
    if quiz_id:
        shows = shows.filter(quiz_id=quiz_id)
    if training_id:
        shows = shows.filter(training_id=training_id)
    if trainer_id:
        shows = shows.filter(training__trainer_id=trainer_id)
    if date_from:
        shows = shows.filter(finished_at__date__gte=date_from)
    if date_to:
        shows = shows.filter(finished_at__date__lte=date_to)
    show_people = 0
    show_list = list(shows.select_related("training").only("log", "groups", "training", "config"))
    for s in show_list:
        groups = s.groups or []
        show_people += sum(int(g.get("members") or 0) for g in groups if isinstance(g, dict))
        lang = LANG_NAMES.get((s.config or {}).get("lang", "en"), "English")
        for e in (s.log or []):
            if not isinstance(e, dict) or e.get("kind", "main") != "main" or not e.get("q"):
                continue
            g = groups[e["g"]] if isinstance(e.get("g"), int) and e["g"] < len(groups) else {}
            ch = str(e.get("choice") or "")
            ev.append({
                "q": e["q"], "ok": bool(e.get("ok")), "skip": (not e.get("ok")) and not ch,
                "choice": ch if ch.isdigit() else "", "mode": "Group",
                "trained": bool(s.training_id or g.get("trained_on") or g.get("trained_by")),
                "training": s.training_id, "trainer": s.training.trainer_id if s.training_id else None,
                "state": g.get("state_name") or g.get("state") or "Not given", "gender": "Group", "age": "Group",
                "lang": lang,
            })
    return ev, list(attempts.values()), show_list, show_people


def _questions(qids):
    return {q.id: q for q in Questions.objects.filter(id__in=qids).select_related("quiz")}


def _topic_key(q):
    return (q.quiz_id, (q.topic or "").strip() or "Other")


def topic_table(ev, qmap):
    """One row per (quiz, topic), weakest first."""
    per_q = defaultdict(lambda: {"n": 0, "ok": 0, "skip": 0, "wrong": defaultdict(int)})
    for e in ev:
        if e["q"] not in qmap:
            continue
        s = per_q[e["q"]]
        s["n"] += 1
        s["ok"] += e["ok"]
        s["skip"] += e["skip"]
        if not e["ok"] and e["choice"]:
            s["wrong"][e["choice"]] += 1
    topics = {}
    for qid, s in per_q.items():
        q = qmap[qid]
        k = _topic_key(q)
        t = topics.setdefault(k, {"quiz_id": q.quiz_id, "quiz": q.quiz.title, "topic": k[1], "n": 0, "ok": 0,
                                  "skip": 0, "questions": []})
        t["n"] += s["n"]
        t["ok"] += s["ok"]
        t["skip"] += s["skip"]
        opts = dict(q.options_list)
        top = max(s["wrong"].items(), key=lambda kv: kv[1]) if s["wrong"] else None
        t["questions"].append({
            "id": qid, "text": q.question, "n": s["n"], "pct": _pct(s["ok"], s["n"]),
            "right": opts.get(q.correct_option, ""), "explanation": q.explanation or "",
            "top_wrong": opts.get(int(top[0]), "") if top else "", "top_wrong_n": top[1] if top else 0,
        })
    rows = []
    for t in topics.values():
        t["pct"] = _pct(t["ok"], t["n"])
        t["skip_pct"] = _pct(t["skip"], t["n"]) or 0
        t["level"] = level_of(t["n"], t["pct"])
        t["label"] = LEVEL_LABEL[t["level"]]
        judged = [q for q in t["questions"] if q["n"] >= 3] or t["questions"]
        t["worst"] = min(judged, key=lambda q: (q["pct"] if q["pct"] is not None else 101))
        t["questions"].sort(key=lambda q: (q["pct"] if q["pct"] is not None else 101))
        rows.append(t)
    order = {"weak": 0, "revise": 1, "good": 2, "few": 3}
    rows.sort(key=lambda t: (order[t["level"]], t["pct"] if t["pct"] is not None else 101, t["quiz"], t["topic"]))
    return rows


def action_line(t):
    """Plain advice for one topic, from its own numbers."""
    w = t["worst"]
    if t["level"] == "weak":
        s = f"Teach this again. Only {t['pct']}% of answers were right."
    elif t["level"] == "revise":
        s = f"Revise briefly ({t['pct']}% right)."
    else:
        s = f"Well understood ({t['pct']}% right)."
    if w.get("top_wrong") and w["pct"] is not None and w["pct"] < REVISE_BELOW:
        s += f" Many people believe \"{w['top_wrong']}\"; the right answer is \"{w['right']}\"."
    if t["skip_pct"] >= 15:
        s += f" {t['skip_pct']}% left the question unanswered: give more time or explain the words used."
    return s


def segment_table(ev, qmap, key):
    agg = defaultdict(lambda: [0, 0])
    for e in ev:
        if e["q"] in qmap:
            a = agg[e[key]]
            a[0] += 1
            a[1] += e["ok"]
    rows = [{"label": k, "n": n, "pct": _pct(ok, n), "level": level_of(n, _pct(ok, n))} for k, (n, ok) in agg.items()]
    rows.sort(key=lambda r: (-r["n"], r["label"]))
    return rows


def level_segment(ev, qmap):
    """2026-12-09: correct % by question level (Easy / Medium / Hard) plus a Real-life (practical) row."""
    names = {"easy": "Easy", "medium": "Medium", "hard": "Hard"}
    agg = defaultdict(lambda: [0, 0])
    for e in ev:
        q = qmap.get(e["q"])
        if not q:
            continue
        for k in [names.get(q.difficulty, "Medium")] + (["Real-life (practical)"] if q.practical else []):
            agg[k][0] += 1
            agg[k][1] += e["ok"]
    order = ["Easy", "Medium", "Hard", "Real-life (practical)"]
    return [{"label": k, "n": agg[k][0], "pct": _pct(agg[k][1], agg[k][0]), "level": level_of(agg[k][0], _pct(agg[k][1], agg[k][0]))}
            for k in order if agg[k][0]]


def training_effect(ev, qmap):
    """Per topic: correct % of people who came from a training vs people who took the quiz directly."""
    agg = defaultdict(lambda: {"t": [0, 0], "d": [0, 0]})
    for e in ev:
        q = qmap.get(e["q"])
        if not q:
            continue
        a = agg[_topic_key(q)]["t" if e["trained"] else "d"]
        a[0] += 1
        a[1] += e["ok"]
    rows = []
    for (quiz_id, topic), a in agg.items():
        if a["t"][0] < MIN_ANSWERS or a["d"][0] < MIN_ANSWERS:
            continue
        tp, dp = _pct(a["t"][1], a["t"][0]), _pct(a["d"][1], a["d"][0])
        rows.append({"quiz_id": quiz_id, "topic": topic, "trained": tp, "direct": dp, "diff": tp - dp,
                     "n_t": a["t"][0], "n_d": a["d"][0]})
    rows.sort(key=lambda r: r["diff"])
    return rows


def trainer_360(training, base_topics=None):
    """Everything a trainer needs for one training. base_topics = topic rows for ALL participants of the same
    quiz (the comparison line); computed here when not given."""
    ev, attempts, shows, show_people = _events(training_id=training.pk)
    qmap = _questions({e["q"] for e in ev})
    topics = topic_table(ev, qmap)
    if base_topics is None:
        bev, _, _, _ = _events(quiz_id=training.quiz_id)
        base_topics = topic_table(bev, _questions({e["q"] for e in bev}))
    base = {t["topic"]: t["pct"] for t in base_topics if t["quiz_id"] == training.quiz_id}
    for t in topics:
        b = base.get(t["topic"])
        t["avg"] = b
        t["vs"] = (t["pct"] - b) if (t["pct"] is not None and b is not None) else None
        t["action"] = action_line(t)
    judged = [t for t in topics if t["level"] != "few"]
    strong = [t for t in judged if t["level"] == "good" or (t["vs"] is not None and t["vs"] >= GAP_POINTS)]
    behind = [t for t in judged if t["level"] == "weak" or (t["vs"] is not None and t["vs"] <= -GAP_POINTS)]
    strong = [t for t in strong if t not in behind]
    n_ans = len(ev)
    ok = sum(e["ok"] for e in ev)
    skips = sum(e["skip"] for e in ev)
    people = len(attempts) + show_people
    passed = sum(1 for a in attempts if a["passed"])
    avg_score = round(sum(a["percentage"] or 0 for a in attempts) / len(attempts)) if attempts else None
    overall_base = None
    if base_topics:
        bn = sum(t["n"] for t in base_topics if t["quiz_id"] == training.quiz_id)
        bo = sum(t["ok"] for t in base_topics if t["quiz_id"] == training.quiz_id)
        overall_base = _pct(bo, bn)
    pct = _pct(ok, n_ans)
    tips = []
    for t in behind[:3]:
        tips.append(f"Spend more time on \"{t['topic']}\": {t['pct']}% right"
                    + (f" against {t['avg']}% for all participants." if t["avg"] is not None else ".")
                    + (f" Clear up the belief \"{t['worst']['top_wrong']}\"." if t["worst"].get("top_wrong") else ""))
    if n_ans and skips * 100 / n_ans >= 10:
        tips.append(f"{round(skips * 100 / n_ans)}% of questions were left unanswered. Explain difficult words in the "
                    "local language and let people practise one question together before the quiz.")
    if attempts and passed * 100 / len(attempts) < 60:
        tips.append(f"Only {round(passed * 100 / len(attempts))}% passed. End the session with a 5-minute recap of "
                    "the weak topics above, then start the quiz.")
    if pct is not None and overall_base is not None and pct >= overall_base + GAP_POINTS:
        tips.append(f"Your group scored {pct}% against {overall_base}% for all participants: keep the same method.")
    if people < 10:
        tips.append("Fewer than 10 people took part, so treat these numbers as early signs. Ask every participant "
                    "to take the quiz after the session.")
    if not tips and judged:
        tips.append("No clear gap. Keep the same method and use the 'Revise briefly' topics for the recap.")
    return {
        "people": people, "answers": n_ans, "pct": pct, "base_pct": overall_base, "avg_score": avg_score,
        "attempts": len(attempts), "passed": passed, "pass_pct": _pct(passed, len(attempts)),
        "skip_pct": _pct(skips, n_ans) or 0, "groups": sum(len(s.groups or []) for s in shows),
        "topics": topics, "strong": strong[:4], "behind": behind[:4], "tips": tips,
    }


def overview(quiz_id=None, date_from=None, date_to=None):
    """The staff 360 page."""
    ev, attempts, shows, show_people = _events(quiz_id=quiz_id, date_from=date_from, date_to=date_to)
    qmap = _questions({e["q"] for e in ev})
    topics = topic_table(ev, qmap)
    for t in topics:
        t["action"] = action_line(t)
    n = len(ev)
    ok = sum(e["ok"] for e in ev)
    judged = [t for t in topics if t["level"] != "few"]
    # quiz cards
    qc = defaultdict(lambda: {"n": 0, "ok": 0, "topics": 0, "weak": 0, "people": 0, "passed": 0})
    for t in topics:
        c = qc[t["quiz_id"]]
        c["quiz"] = t["quiz"]
        c["n"] += t["n"]
        c["ok"] += t["ok"]
        c["topics"] += 1
        c["weak"] += t["level"] == "weak"
    for a in attempts:
        qc[a["quiz_id"]]["people"] += 1
        qc[a["quiz_id"]]["passed"] += bool(a["passed"])
    for s in shows:
        qc[s.quiz_id]["people"] += sum(int(g.get("members") or 0) for g in (s.groups or []) if isinstance(g, dict))
    quiz_cards = []
    for qid, c in qc.items():
        if not c["n"]:
            continue
        c["quiz_id"] = qid
        c["pct"] = _pct(c["ok"], c["n"])
        c["level"] = level_of(c["n"], c["pct"])
        c["weakest"] = next((t for t in topics if t["quiz_id"] == qid and t["level"] != "few"), None)
        quiz_cards.append(c)
    quiz_cards.sort(key=lambda c: (c["pct"] if c["pct"] is not None else 101))
    # trainings
    trainings = []
    tq = Training.objects.select_related("quiz", "trainer")
    if quiz_id:
        tq = tq.filter(quiz_id=quiz_id)
    for tr in tq:
        r = trainer_360(tr, base_topics=topics if quiz_id else None)
        if r["answers"]:
            t = tr.trainer
            trainings.append({"training": tr, "trainer_label": (getattr(t, "name", "") or t.get_full_name() or t.username).strip(), **r})
    res = {
        "people": len(attempts) + show_people, "attempts": len(attempts), "group_people": show_people,
        "shows": len(shows), "answers": n, "pct": _pct(ok, n),
        "pass_pct": _pct(sum(1 for a in attempts if a["passed"]), len(attempts)),
        # 2026-12-04 counting rule (user): everyone = awareness; 75%+ score = trained
        "aware": len(attempts) + show_people,
        "trained75": sum(1 for a in attempts if (a["percentage"] or 0) >= TRAINED_PCT),
        "topics": topics, "teach_next": [t for t in judged if t["level"] in ("weak", "revise")][:8],
        "strong": [t for t in judged if t["level"] == "good"][:6],
        "weak_count": sum(1 for t in judged if t["level"] == "weak"),
        "topic_count": len(topics),
        "quiz_cards": quiz_cards,
        "effect": training_effect(ev, qmap),
        "segments": [
            ("State", segment_table(ev, qmap, "state")[:12]),
            ("Gender", segment_table(ev, qmap, "gender")),
            ("Age group", segment_table(ev, qmap, "age")),
            ("Quiz language", segment_table(ev, qmap, "lang")),
            ("Played", segment_table(ev, qmap, "mode")),
            ("Question level", level_segment(ev, qmap)),
            ("Came from a training", [dict(r, label="Yes" if r["label"] else "No")
                                      for r in segment_table(ev, qmap, "trained")]),
        ],
        "trainings": trainings,
        "quizzes": list(Quizzes.objects.order_by("title").values("id", "title")),
    }
    res["proposal_points"] = proposal_points(res)
    res["question_checks"] = question_checks(topics)
    res["thin_topics"] = thin_topics(quiz_id)
    res["alerts"] = alerts(res)
    return res


def question_checks(topics):
    """Questions that look confusing (user 2026-12-04): enough answers, low correct %, and one wrong option
    chosen as often as (or more than) the right one. Either the wording misleads or the teaching does."""
    out = []
    for t in topics:
        for q in t["questions"]:
            if q["n"] < 10 or q["pct"] is None or q["pct"] >= 40 or not q.get("top_wrong"):
                continue
            right_n = round(q["pct"] * q["n"] / 100)
            if q["top_wrong_n"] > right_n:
                out.append({"quiz": t["quiz"], "topic": t["topic"], "id": q["id"], "text": q["text"], "n": q["n"],
                            "pct": q["pct"], "top_wrong": q["top_wrong"], "top_wrong_pct": round(q["top_wrong_n"] * 100 / q["n"]),
                            "right": q["right"]})
    out.sort(key=lambda x: x["pct"])
    return out


def thin_topics(quiz_id=None):
    """Topics with fewer than 3 questions in the quiz: their % is not reliable; add questions."""
    from django.db.models import Count as _C
    qs = Questions.objects.all()
    if quiz_id:
        qs = qs.filter(quiz_id=quiz_id)
    rows = qs.values("quiz_id", "quiz__title", "topic").annotate(n=_C("id")).order_by("quiz__title", "topic")
    return [{"quiz": r["quiz__title"], "quiz_id": r["quiz_id"], "topic": r["topic"] or "Other", "questions": r["n"]}
            for r in rows if r["n"] < 3]


def dropoff(quiz_id=None):
    """2026-12-09: who starts a quiz and does not finish it, and where they stop. Real participants only
    (staff left out). 'Left' = still open after its time ran out, or closed by the app because time ran
    out (those rows are hidden from every other report as is_demo with no score)."""
    from datetime import timedelta
    qs = QuizAttempt.all_objects.filter(user__is_staff=False, kind=QuizAttempt.KIND_MAIN)
    if quiz_id:
        qs = qs.filter(quiz_id=quiz_id)
    recent = timezone.now() - timedelta(hours=3)
    rows = list(qs.annotate(n=Count("responses")).values(
        "id", "user_id", "quiz_id", "language", "question_ids", "completed_at", "is_demo", "total_questions",
        "started_at", "n"))
    done = [r for r in rows if r["completed_at"] and not r["is_demo"]]
    left = [r for r in rows if (r["completed_at"] is None and r["started_at"] < recent)
            or (r["completed_at"] and r["is_demo"] and not r["total_questions"])]
    finished_pairs = {(r["user_id"], r["quiz_id"]) for r in done}
    came_back = sum(1 for r in left if (r["user_id"], r["quiz_id"]) in finished_pairs)
    stages = [["Before the first answer", 0], ["After 1 to 3 answers", 0], ["Midway", 0], ["Near the end", 0]]
    for r in left:
        tot = len(r["question_ids"] or []) or 25
        i = 0 if r["n"] == 0 else 1 if r["n"] <= 3 else 2 if r["n"] < tot * 0.8 else 3
        stages[i][1] += 1
    by_lang = defaultdict(lambda: [0, 0])
    for r in done:
        by_lang[r["language"] or "en"][0] += 1
    for r in left:
        by_lang[r["language"] or "en"][1] += 1
    started = len(done) + len(left)
    return {
        "started": started, "finished": len(done), "left": len(left), "came_back": came_back,
        "never_finished": len({(r["user_id"], r["quiz_id"]) for r in left} - finished_pairs),
        "left_pct": _pct(len(left), started),
        "stages": [{"label": a, "n": b} for a, b in stages],
        "by_lang": sorted(({"lang": k, "started": v[0] + v[1], "left_pct": _pct(v[1], v[0] + v[1])}
                           for k, v in by_lang.items() if v[0] + v[1] >= 10), key=lambda x: -x["started"]),
    }


def alerts(o):
    """Things the CEO/CDO should know at once."""
    out = []
    for r in o["effect"]:
        if r["diff"] <= -GAP_POINTS and r["n_t"] >= 20:
            out.append(f"Training effect: people from a training scored {r['trained']}% on \"{r['topic']}\" against "
                       f"{r['direct']}% for people who studied on their own. Check how this topic is taught.")
    for x in o["trainings"]:
        if x["pct"] is not None and x["base_pct"] is not None and x["people"] >= 10 and x["pct"] <= x["base_pct"] - 15:
            out.append(f"{x['training'].name}: {x['pct']}% correct against {x['base_pct']}% for all participants "
                       f"({x['people']} people). Talk to the trainer, {x['trainer_label']}.")
    if o["question_checks"]:
        out.append(f"{len(o['question_checks'])} question(s) may be confusing: more people pick one wrong answer than the right one. "
                   "Review the wording in Edit Quiz.")
    return out


def proposal_points(o):
    """Ready-to-use evidence lines for need assessments and proposals (user 2026-12-04). Plain facts from the
    numbers above, formal English, no claims beyond the data."""
    pts = []
    if not o["answers"]:
        return pts
    states = [r for r in dict(o["segments"]).get("State", []) if r["label"] != "Not given"]
    st = ", ".join(r["label"] for r in states[:3])
    pts.append(f"{o['people']:,} people answered {o['answers']:,} knowledge questions on Sahyog Setu"
               + (f" (mainly {st})" if st else "") + f"; on average {o['pct']}% of answers were correct.")
    if o.get("attempts"):
        pts.append(f"Awareness: {o['aware']:,} people. Trained (scored 75% or more): {o['trained75']:,} "
                   f"({round(o['trained75'] * 100 / o['attempts'])}% of individual participants).")
    for t in o["teach_next"][:4]:
        w = t["worst"]
        line = f"{t['quiz']}: only {t['pct']}% of answers on \"{t['topic']}\" were correct ({t['n']:,} answers)."
        if w.get("top_wrong") and w["pct"] is not None and w["pct"] < REVISE_BELOW:
            line += (f" The most common wrong belief was \"{w['top_wrong']}\" (correct: \"{w['right']}\"), "
                     "which shows a need for focused training on this topic.")
        pts.append(line)
    seg = dict(o["segments"])
    lv = {r["label"]: r for r in seg.get("Question level", [])}
    rl = lv.get("Real-life (practical)")
    if rl and rl["n"] >= 50 and rl["pct"] is not None:
        pts.append(f"On real-life (practical) questions, which test whether people can apply what they learnt, "
                   f"{rl['pct']}% of {rl['n']:,} answers were correct.")
    for name in ("Gender", "Age group", "Quiz language"):
        rows = [r for r in seg.get(name, []) if r["n"] >= 100 and r["pct"] is not None and r["label"] != "Not given"]
        if len(rows) >= 2:
            lo, hi = min(rows, key=lambda r: r["pct"]), max(rows, key=lambda r: r["pct"])
            if hi["pct"] - lo["pct"] >= 5:
                pts.append(f"By {name.lower()}: {lo['label']} participants scored {lo['pct']}% against "
                           f"{hi['pct']}% for {hi['label']}, so outreach should give extra support to {lo['label']} participants.")
    tr = [r for r in seg.get("Came from a training", []) if r["n"] >= 50]
    if len(tr) == 2:
        y = next(r for r in tr if r["label"] == "Yes")
        n = next(r for r in tr if r["label"] == "No")
        if y["pct"] > n["pct"]:
            pts.append(f"Participants who attended a training scored {y['pct']}% against {n['pct']}% for those who "
                       "did not, which supports in-person training alongside the online quiz.")
    return pts


def trainer_scorecard(date_from=None, date_to=None):
    """Monthly trainer scorecard for CEO/CDO (user 2026-12-04). One row per trainer who had participants in the
    period: trainings, sessions, people, % correct against the same quizzes' average, pass %, weak topics."""
    from .models import QuizSession
    if date_from is None:
        t = timezone.localdate()
        date_from = t.replace(day=1)
    ev, attempts, shows, show_people = _events(date_from=date_from, date_to=date_to)
    # quiz-wide average per question (all participants, all time) is the fair comparison line
    base_ev, _, _, _ = _events()
    base = {}
    for e in base_ev:
        b = base.setdefault(e["q"], [0, 0]); b[0] += e["ok"]; b[1] += 1
    from accounts.models import User
    by = {}
    for e in ev:
        if not e["trainer"]:
            continue
        r = by.setdefault(e["trainer"], {"n": 0, "ok": 0, "exp": 0.0, "trainings": set(), "q": {}})
        r["n"] += 1; r["ok"] += e["ok"]; r["trainings"].add(e["training"])
        b = base.get(e["q"])
        r["exp"] += (b[0] / b[1]) if b and b[1] else 0
        qq = r["q"].setdefault(e["q"], [0, 0]); qq[0] += e["ok"]; qq[1] += 1
    people = {}
    for a in attempts:
        if a["training__trainer_id"]:
            p = people.setdefault(a["training__trainer_id"], [0, 0]); p[0] += 1; p[1] += bool(a["passed"])
    for sh in shows:
        if sh.training_id:
            p = people.setdefault(sh.training.trainer_id, [0, 0])
            p[0] += sum(int(g.get("members") or 0) for g in (sh.groups or []) if isinstance(g, dict))
    sess = dict(QuizSession.objects.filter(created_at__date__gte=date_from, **({"created_at__date__lte": date_to} if date_to else {}))
                .values_list("training__trainer_id").annotate(n=Count("id")).values_list("training__trainer_id", "n"))
    qmap = _questions({q for r in by.values() for q in r["q"]})
    users = {u.id: u for u in User.objects.filter(id__in=set(by) | set(sess))}
    rows = []
    for tid in set(by) | set(sess):
        u = users.get(tid)
        if not u:
            continue
        r = by.get(tid, {"n": 0, "ok": 0, "exp": 0, "trainings": set(), "q": {}})
        pct = round(r["ok"] * 100 / r["n"]) if r["n"] else None
        exp = round(r["exp"] * 100 / r["n"]) if r["n"] else None
        tq = {}
        for q, (ok, n) in r["q"].items():
            tp = (getattr(qmap.get(q), "topic", "") or "").strip() or "Other"
            x = tq.setdefault(tp, [0, 0]); x[0] += ok; x[1] += n
        weak = sorted([(t, round(ok * 100 / n)) for t, (ok, n) in tq.items() if n >= MIN_ANSWERS and ok * 100 / n < WEAK_BELOW],
                      key=lambda x: x[1])
        pp = people.get(tid, [0, 0])
        gap = (pct - exp) if pct is not None and exp is not None else None
        rows.append({"trainer": (u.name or u.get_full_name() or u.username).strip(), "org": u.ngo_shg_name or "",
                     "trainings": len([x for x in r["trainings"] if x]), "sessions": sess.get(tid, 0), "people": pp[0],
                     "answers": r["n"], "pct": pct, "expected": exp, "gap": gap,
                     "pass_pct": round(pp[1] * 100 / pp[0]) if pp[0] else None,
                     "weak_topics": [f"{t} ({v}%)" for t, v in weak[:3]],
                     "flag": ("Below the usual result" if gap is not None and gap <= -GAP_POINTS and r["n"] >= 30 else
                              "Better than usual" if gap is not None and gap >= GAP_POINTS and r["n"] >= 30 else "")})
    rows.sort(key=lambda x: (-(x["people"] or 0), x["trainer"]))
    return {"from": str(date_from), "to": str(date_to or timezone.localdate()), "rows": rows}


def champion_stats(quiz_id=None):
    """2026-12-09: Jaagruk Champion -- how many play, how high they climb, and the questions that put most
    players out (a sign of a weak point to teach). Participants only (staff left out). Group shows in
    Champion style are counted separately."""
    from .models import GroupQuizShow
    qs = QuizAttempt.all_objects.filter(kind=QuizAttempt.KIND_CHAMP, user__is_staff=False, completed_at__isnull=False)
    if quiz_id:
        qs = qs.filter(quiz_id=quiz_id)
    rows = list(qs.values("id", "user_id", "quiz_id", "quiz__title", "score", "extra"))
    ended = defaultdict(int)
    steps = [0] * 13
    for r in rows:
        ended[(r["extra"] or {}).get("ended") or "abandoned"] += 1
        steps[min(max(int(r["score"] or 0), 0), 12)] += 1
    played = [r for r in rows if (r["extra"] or {}).get("ended") != "abandoned"]
    by_quiz = defaultdict(lambda: [0, 0])
    for r in played:
        by_quiz[r["quiz__title"]][0] += 1
        by_quiz[r["quiz__title"]][1] += int(r["score"] or 0)
    # questions that ended the game: the wrong answer in a champ attempt that ended "wrong"
    out_ids = [r["id"] for r in rows if (r["extra"] or {}).get("ended") == "wrong"]
    out_q = defaultdict(int)
    for i in range(0, len(out_ids), 2000):
        for qid in QuestionResponse.objects.filter(attempt_id__in=out_ids[i:i + 2000], is_correct=False,
                                                   question__isnull=False).values_list("question_id", flat=True):
            out_q[qid] += 1
    top = sorted(out_q.items(), key=lambda x: -x[1])[:5]
    qmap = {q.id: q for q in Questions.all_objects.filter(id__in=[k for k, _ in top]).select_related("quiz")}
    shows = GroupQuizShow.objects.filter(config__mode="champ", finished_at__isnull=False)
    if quiz_id:
        shows = shows.filter(quiz_id=quiz_id)
    n = len(played)
    return {
        "plays": n, "players": len({r["user_id"] for r in played}),
        "won": ended["won"], "stopped": ended["stop"], "out": ended["wrong"],
        "avg_step": round(sum(int(r["score"] or 0) for r in played) / n, 1) if n else 0,
        "safe1_pct": _pct(sum(1 for r in played if (r["score"] or 0) >= 4), n),
        "safe2_pct": _pct(sum(1 for r in played if (r["score"] or 0) >= 8), n),
        "steps": [{"step": i, "n": steps[i]} for i in range(13)],
        "by_quiz": sorted(({"quiz": k, "plays": v[0], "avg_step": round(v[1] / v[0], 1)} for k, v in by_quiz.items()),
                          key=lambda x: -x["plays"])[:10],
        "out_questions": [{"text": qmap[k].question[:160] if k in qmap else "", "quiz": qmap[k].quiz.title if k in qmap else "",
                           "topic": (qmap[k].topic or "Other") if k in qmap else "", "level": qmap[k].difficulty if k in qmap else "",
                           "players_out": c} for k, c in top if k in qmap],
        "group_shows": shows.count(),
        "group_people": sum(int(g.get("members") or 0) for sh in shows.only("groups") for g in (sh.groups or [])),
    }


def mis_summary():
    """Compact JSON for the ULF MIS (CEO + CDO report). Topic names and counts only, no personal data."""
    o = overview()
    def t(r):
        return {"quiz": r["quiz"], "topic": r["topic"], "answers": r["n"], "pct": r["pct"], "status": r["label"],
                "wrong_belief": r["worst"].get("top_wrong", ""), "right": r["worst"].get("right", ""),
                "action": r.get("action", "")}
    return {
        "people": o["people"], "answers": o["answers"], "pct": o["pct"], "pass_pct": o["pass_pct"],
        "aware": o["aware"], "trained75": o["trained75"],
        "shows": o["shows"], "topic_count": o["topic_count"], "weak_count": o["weak_count"],
        "teach_next": [t(r) for r in o["teach_next"]], "strong": [t(r) for r in o["strong"]],
        "quizzes": [{"quiz": c["quiz"], "people": c["people"], "pct": c["pct"], "status": LEVEL_LABEL[c["level"]],
                     "weakest": c["weakest"]["topic"] if c["weakest"] else ""} for c in o["quiz_cards"]],
        "segments": [{"name": n, "rows": [{"label": str(r["label"]), "answers": r["n"], "pct": r["pct"]} for r in rows]}
                     for n, rows in o["segments"]],
        "trainings": [{"name": x["training"].name, "quiz": x["training"].quiz.title, "people": x["people"],
                       "trainer": x["trainer_label"],
                       "pct": x["pct"], "avg": x["base_pct"], "tips": x["tips"]} for x in o["trainings"]],
        "proposal_points": o["proposal_points"],
        "alerts": o["alerts"],
        "dropoff": dropoff(),
        "champion": champion_stats(),
        "question_checks": o["question_checks"][:10],
        "thin_topics": o["thin_topics"],
        "scorecard": trainer_scorecard(),
        "scorecard_last_month": _last_month_scorecard(),
    }


def _last_month_scorecard():
    t = timezone.localdate().replace(day=1)
    from datetime import timedelta as _td
    end = t - _td(days=1)
    return trainer_scorecard(end.replace(day=1), end)


# ---------------------------------------------------------------- views
import csv
from datetime import date

from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponse
from django.shortcuts import render


def _d(raw):
    try:
        return date.fromisoformat(raw) if raw else None
    except ValueError:
        return None


@staff_member_required(login_url="adminLogin")
def insights_page(request):
    qid = request.GET.get("quiz") or ""
    qid = int(qid) if qid.isdigit() else None
    f, t = _d(request.GET.get("from")), _d(request.GET.get("to"))
    o = overview(quiz_id=qid, date_from=f, date_to=t)
    if request.GET.get("format") == "csv":
        resp = HttpResponse(content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="sahyog-topic-analysis-{date.today().isoformat()}.csv"'
        resp.write("\ufeff")
        w = csv.writer(resp)
        w.writerow(["Quiz", "Topic", "Answers", "Correct %", "Unanswered %", "Status", "Most missed question",
                    "Most chosen wrong answer", "Right answer", "What to do"])
        for r in o["topics"]:
            w.writerow([r["quiz"], r["topic"], r["n"], "" if r["pct"] is None else r["pct"], r["skip_pct"], r["label"],
                        r["worst"]["text"], r["worst"]["top_wrong"], r["worst"]["right"], r["action"]])
        return resp
    return render(request, "custom_admin/quizzes/quiz_insights.html", {
        "o": o, "drop": dropoff(qid), "champ": champion_stats(qid), "f": {"quiz": qid, "from": request.GET.get("from", ""), "to": request.GET.get("to", "")},
        "weak_below": WEAK_BELOW, "revise_below": REVISE_BELOW, "min_answers": MIN_ANSWERS,
        "query": request.GET.urlencode(),
    })


def mis_feed(request):
    """GET for the ULF MIS (CEO + CDO report). Needs the shared key SAHYOG_MIS_FEED_KEY in header X-Feed-Key.
    Topic names, counts and percentages only -- no names, phones or other personal data."""
    import hmac
    import os
    from django.http import JsonResponse
    key = os.environ.get("SAHYOG_MIS_FEED_KEY", "")
    if not key or not hmac.compare_digest(request.headers.get("X-Feed-Key", ""), key):
        return JsonResponse({"error": "forbidden"}, status=403)
    data = mis_summary()
    data["generated"] = date.today().isoformat()
    return JsonResponse(data)

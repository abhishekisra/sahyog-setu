"""Trainer weak-topic report (user 2026-12-01).

For one training: every question of its quiz, how many participants answered it after the training and how
many got it right, the wrong answer most people picked, and the explanation to re-teach from. Lowest
correct % first, so the trainer sees at once which topics need to be taught again.

Counted: completed, non-demo after-training attempts tied to the training (plus the same-quiz attempts whose
typed training name looks like this one -- the same fuzzy rule as the trainer dashboard), and the main-round
answers of any Group Quiz Show run for this training. Pre-training tests are not counted (the default
QuizAttempt manager already hides them). Read-only.
"""
import csv
import difflib

from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib import messages
from django.db.models import Max

from .models import GroupQuizShow, QuestionResponse, Questions, QuizAttempt, Training

FUZZY_CUTOFF = 0.55      # same as trainer_dashboard
WEAK_BELOW = 60          # correct % below this = "Teach again"
MIN_ANSWERS = 3          # fewer answers than this = too few to judge


def _attempt_ids(training):
    ids = list(QuizAttempt.objects.filter(training=training, completed_at__isnull=False, is_demo=False)
               .values_list("id", flat=True))
    name_l = training.name.strip().lower()
    for a in (QuizAttempt.objects.filter(quiz=training.quiz, training__isnull=True, completed_at__isnull=False,
                                         is_demo=False).exclude(training_other_text="")
              .only("id", "training_other_text")):
        typed = a.training_other_text.strip().lower()
        if typed and difflib.SequenceMatcher(None, typed, name_l).ratio() >= FUZZY_CUTOFF:
            ids.append(a.id)
    return ids


def question_report(training):
    """List of dicts, one per question of the training's quiz, weakest first."""
    qs = list(Questions.objects.filter(quiz=training.quiz).order_by("id"))
    stat = {q.id: {"n": 0, "ok": 0, "skip": 0, "wrong": {}} for q in qs}
    ids = _attempt_ids(training)
    people = len(ids)
    for r in QuestionResponse.objects.filter(attempt_id__in=ids, question__isnull=False).values(
            "question_id", "selected_option", "is_correct"):
        s = stat.get(r["question_id"])
        if s is None:
            continue
        s["n"] += 1
        if r["is_correct"]:
            s["ok"] += 1
        elif not str(r["selected_option"] or "").strip():
            s["skip"] += 1
        else:
            k = str(r["selected_option"]).strip()
            s["wrong"][k] = s["wrong"].get(k, 0) + 1
    last = QuizAttempt.objects.filter(id__in=ids).aggregate(m=Max("completed_at"))["m"] if ids else None
    groups = 0
    for show in GroupQuizShow.objects.filter(training=training).only("log", "created_at", "finished_at"):
        groups += 1
        t = show.finished_at or show.created_at
        if t and (last is None or t > last):
            last = t
        for e in (show.log or []):
            if not isinstance(e, dict) or e.get("kind", "main") != "main" or e.get("q") not in stat:
                continue
            s = stat[e["q"]]
            s["n"] += 1
            if e.get("ok"):
                s["ok"] += 1
            elif not e.get("choice"):
                s["skip"] += 1
            else:
                k = str(e["choice"])
                s["wrong"][k] = s["wrong"].get(k, 0) + 1
    rows = []
    for q in qs:
        s = stat[q.id]
        opts = dict(q.options_list)
        pct = round(s["ok"] * 100 / s["n"]) if s["n"] else None
        top = max(s["wrong"].items(), key=lambda kv: kv[1]) if s["wrong"] else None
        if s["n"] < MIN_ANSWERS:
            level = "few"
        elif pct < WEAK_BELOW:
            level = "weak"
        elif pct < 80:
            level = "ok"
        else:
            level = "good"
        rows.append({
            "id": q.id, "text": q.question, "answers": s["n"], "correct": s["ok"], "skipped": s["skip"], "pct": pct,
            "right_answer": opts.get(q.correct_option, ""),
            "top_wrong": opts.get(int(top[0]), "") if top and top[0].isdigit() else "",
            "top_wrong_n": top[1] if top else 0,
            "explanation": q.explanation or "", "level": level,
            "difficulty": q.difficulty, "practical": q.practical,
        })
    order = {"weak": 0, "ok": 1, "good": 2, "few": 3}
    rows.sort(key=lambda r: (order[r["level"]], r["pct"] if r["pct"] is not None else 101, r["id"]))
    # 2026-12-09: correct % by question level (Easy / Medium / Hard / Real-life)
    by_level = []
    for key, label, test in (("easy", "Easy", lambda r: r["difficulty"] == "easy"),
                             ("medium", "Medium", lambda r: r["difficulty"] == "medium"),
                             ("hard", "Hard", lambda r: r["difficulty"] == "hard"),
                             ("practical", "Real-life", lambda r: r["practical"])):
        n = sum(r["answers"] for r in rows if test(r))
        ok = sum(r["correct"] for r in rows if test(r))
        if n:
            by_level.append({"key": key, "label": label, "pct": round(ok * 100 / n), "answers": n})
    return {"rows": rows, "people": people, "groups": groups, "last_activity": last, "by_level": by_level,
            "weak": sum(1 for r in rows if r["level"] == "weak")}


PREP_TOP = 5


def prep_sheet(training, rep=None):
    """2026-12-09: one printable page for the next session -- the 5 questions most often answered wrong
    (enough answers, under 80% right), the right answer, the usual wrong answer, the explanation to teach
    from, and a real-life question from the same topic to discuss in class."""
    rep = rep or question_report(training)
    picked = [r for r in rep["rows"] if r["level"] in ("weak", "ok")][:PREP_TOP]
    qmap = {q.id: q for q in Questions.objects.filter(id__in=[r["id"] for r in picked])}
    used = {r["id"] for r in picked}
    items = []
    for r in picked:
        topic = qmap[r["id"]].topic
        ex = None
        if not r["practical"] and topic:
            ex = (Questions.objects.filter(quiz=training.quiz, topic=topic, practical=True)
                  .exclude(id__in=used).order_by("id").first())
            if ex:
                used.add(ex.id)
        items.append(dict(r, topic=topic, example=ex and {
            "text": ex.question, "right": dict(ex.options_list).get(ex.correct_option, ""),
            "explanation": ex.explanation or ""}))
    return {"training": training, "items": items, "people": rep["people"], "groups": rep["groups"],
            "by_level": rep["by_level"]}


def _allowed(request, training):
    u = request.user
    if not u.is_authenticated:
        return False
    return u.is_staff or u.is_superuser or (getattr(u, "user_type", None) == 3 and training.trainer_id == u.id)


def training_weak_topics(request, pk):
    training = get_object_or_404(Training.objects.select_related("quiz", "trainer"), pk=pk)
    if not _allowed(request, training):
        messages.error(request, "Please log in as the trainer of this training.")
        return redirect("trainer_login")
    rep = question_report(training)
    if request.GET.get("format") == "csv":
        resp = HttpResponse(content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="weak-topics-training-{training.pk}.csv"'
        resp.write("﻿")
        w = csv.writer(resp)
        w.writerow(["Question", "Answers", "Correct", "Correct %", "Skipped", "Most chosen wrong answer",
                    "Times chosen", "Right answer", "Status"])
        label = {"weak": "Teach again", "ok": "Revise briefly", "good": "Well understood", "few": "Too few answers"}
        for r in rep["rows"]:
            w.writerow([r["text"], r["answers"], r["correct"], "" if r["pct"] is None else r["pct"], r["skipped"],
                        r["top_wrong"], r["top_wrong_n"] or "", r["right_answer"], label[r["level"]]])
        return resp
    if request.GET.get("format") == "prep":
        return render(request, "custom_admin/quizzes/trainer_prep_sheet.html", prep_sheet(training, rep))
    from .insights import trainer_360
    return render(request, "custom_admin/quizzes/trainer_weak_topics.html", {
        "training": training, "rep": rep, "weak_below": WEAK_BELOW, "min_answers": MIN_ANSWERS,
        "t360": trainer_360(training),
    })

"""2026-12-09: monthly check for questions whose answer key may be wrong or whose wording confuses people.

A question is flagged when it has at least MIN_ANSWERS real answers (finished, not demo, given after
options were shuffled per person on 2026-11-05) and
  * one wrong option is chosen MORE often than the right answer, or
  * fewer than LOW_PCT % answer it right.
The list is emailed to the CEO with the question, the saved right answer, the most-chosen
wrong answer and a link to edit the quiz. Nothing is changed automatically.

    sahyog-manage check_answer_keys --dry-run
"""
from collections import Counter, defaultdict

from django.core.management.base import BaseCommand
from django.urls import reverse
from django.utils.html import escape

from quizzes.models import Questions, QuestionResponse
from quizzes.views import OPTION_SHUFFLE_FROM
from quizzes.trainer_accounts import CEO_EMAIL, SITE, _btn, _send, _wrap

MIN_ANSWERS = 15
LOW_PCT = 35


def suspects():
    picks = defaultdict(Counter)
    for qid, sel in (QuestionResponse.objects
                     # only answers given after options were shuffled per person (2026-11-05): before that
                     # option 1 sat in the same place for everyone, which skews the counts
                     .filter(attempt__is_demo=False, attempt__completed_at__isnull=False, question__isnull=False,
                             attempt__started_at__gte=OPTION_SHUFFLE_FROM)
                     .values_list("question_id", "selected_option")):
        picks[qid][str(sel or "").strip()] += 1
    out = []
    qs = Questions.objects.filter(id__in=list(picks), quiz__status=True).select_related("quiz")
    for q in qs:
        c = picks[q.id]
        n = sum(c.values())
        if n < MIN_ANSWERS:
            continue
        right = c.get(str(q.correct_option), 0)
        wrong = [(k, v) for k, v in c.items() if k and k != str(q.correct_option)]
        top_k, top_v = max(wrong, key=lambda kv: kv[1]) if wrong else ("", 0)
        pct = round(right * 100 / n)
        reason = None
        if top_v > right:
            reason = "A wrong option is chosen more often than the saved right answer"
        elif pct < LOW_PCT:
            reason = f"Only {pct}% answer it right"
        if reason:
            opts = dict(q.options_list)
            out.append({"q": q, "n": n, "pct": pct, "reason": reason,
                        "right": opts.get(q.correct_option, ""),
                        "top_wrong": opts.get(int(top_k), "") if top_k.isdigit() else "",
                        "top_pct": round(top_v * 100 / n)})
    out.sort(key=lambda r: (r["q"].quiz_id, r["pct"]))
    return out


class Command(BaseCommand):
    help = "Email the CEO questions whose answer key may be wrong or confusing."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **opts):
        rows = suspects()
        self.stdout.write(f"{len(rows)} question(s) to check")
        for r in rows:
            self.stdout.write(f"  quiz {r['q'].quiz_id} q{r['q'].id}: {r['pct']}% right, top wrong {r['top_pct']}% - {r['reason']}")
        if opts["dry_run"] or not rows:
            return
        items = "".join(
            f"<li style='margin-bottom:12px'><b>{escape(r['q'].question)}</b><br>"
            f"<span style='color:#555'>{escape(r['q'].quiz.title)} · {r['n']} answers · {escape(r['reason'])}</span><br>"
            f"Saved right answer: <b>{escape(r['right'])}</b> ({r['pct']}%)"
            + (f"<br>Most chosen wrong answer: <b>{escape(r['top_wrong'])}</b> ({r['top_pct']}%)" if r["top_wrong"] else "")
            + f"<br><a href='{SITE}{reverse('adminEditQuiz', args=[r['q'].quiz_id])}'>Open this quiz to check</a></li>"
            for r in rows)
        _send(CEO_EMAIL, f"Sahyog quiz: {len(rows)} question(s) to check", _wrap(
            "<p>These quiz questions are answered in an unusual way. Please check that the saved right answer is "
            "correct and that the question is clearly worded. Nothing has been changed.</p><ol>" + items + "</ol>"))
        self.stdout.write("emailed")

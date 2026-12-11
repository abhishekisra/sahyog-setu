"""Group Quiz Show (user 2026-12-01: "group se sawal aur group jawab dega, individual nahi";
"group ke naam se certificate banega").

A trainer or admin runs the show from ONE screen (laptop / projector). Groups take turns; each group says its
answer aloud and the host clicks it. If a group answers wrongly, runs out of time or passes, the same question is
offered to the next group for half the points (bonus). Each group has two helps, once per show: 50:50 and Pass.

Rules live on the server: the host screen gets a question WITHOUT its correct option, the server checks the answer
and returns the result, and every turn is kept in GroupQuizShow.log. Certificates are issued in each group's name
with the same certificate design as the individual quiz.
"""
import base64
import random

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.html import escape
from django.views.decorators.http import require_POST

from .models import GroupQuizShow, QuestionResponse, Questions, Quizzes, Training

LADDER = [100, 200, 300, 500, 1000, 2000, 3000, 5000, 7500, 10000]
MAX_GROUPS = 8
POSITION_WORDS = ("First", "Second", "Third", "Fourth", "Fifth", "Sixth", "Seventh", "Eighth")
# 2026-12-04 (user design): every group has a type
GROUP_TYPES = ("SHG", "VO", "CLF", "FPO", "NPO", "Self-created", "Other")
CERT_PREFIX = "SS-GQS-"


# ---------------------------------------------------------------- access
def _is_staffish(user):
    if not user or not getattr(user, "is_authenticated", False):
        return False
    return bool(user.is_staff or user.is_superuser or getattr(user, "user_type", 2) in (1, 3))


def _is_admin(user):
    return bool(getattr(user, "is_authenticated", False) and (user.is_staff or user.is_superuser or getattr(user, "user_type", 2) == 1))


def _owned(request):
    return list(request.session.get("gqs_owned") or [])


def _ip_hash(request):
    import hashlib
    from django.conf import settings as dj
    ip = (request.META.get("HTTP_X_REAL_IP") or request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0]
          or request.META.get("REMOTE_ADDR") or "").strip()
    return hashlib.sha256((dj.SECRET_KEY[:16] + ip).encode()).hexdigest() if ip else ""


def _can_host(user):
    # 2026-12-01 (user chose "Koi bhi logged-in user"): any logged-in participant may run a group show
    return bool(user.is_authenticated)


DAILY_LIMIT = 5   # shows per day for a participant login (trainers/admins unlimited) -- keeps certificate misuse small


def _login_redirect(request):
    return redirect("trainer_login" if getattr(request.user, "user_type", 0) != 1 else "adminLogin")


def _get_show(request, pk):
    show = get_object_or_404(GroupQuizShow.objects.select_related("quiz"), pk=pk)
    u = request.user
    ok = _is_admin(u) or (u.is_authenticated and show.host_id == u.id) or (show.owner_key and show.owner_key in _owned(request))
    if not ok:
        raise Http404
    return show


# ---------------------------------------------------------------- helpers
def _points(round_no):
    return LADDER[min(round_no, len(LADDER)) - 1]


# ---------------------------------------------------------------- Jaagruk Champion mode (2026-12-09)
# config["mode"] == "champ": each group climbs its own Gyan Ank ladder (same points as the single-player game,
# spread over the rounds). A wrong answer (or time up) puts the group out, falling back to its last safe round;
# a group may stop before answering and keep what it has. No bonus/steal. Helps once per group: 50-50,
# Hall's choice (real earlier answers to the question) and Change question. Pass is not used.
CHAMP_HELPS = ("5050", "poll", "swap")


def _is_champ(show):
    return (show.config or {}).get("mode") == "champ"


def champ_ladder(per_group):
    from .champion import LADDER as CL
    if per_group <= 1:
        return [CL[-1]]
    return [CL[round(i * (len(CL) - 1) / (per_group - 1))] for i in range(per_group)]


def champ_safe(per_group):
    """1-based rounds whose points are kept after a later wrong answer."""
    return sorted({r for r in (round(per_group / 3), round(2 * per_group / 3)) if 1 <= r < per_group})


def _round_points(show, round_no):
    if _is_champ(show):
        lad = champ_ladder(show.config["per_group"])
        return lad[min(round_no, len(lad)) - 1]
    return _points(round_no)


def _champ_banked(show, step):
    return champ_ladder(show.config["per_group"])[step - 1] if step else 0


def _champ_safe_points(show, step):
    return max([_champ_banked(show, r) for r in champ_safe(show.config["per_group"]) if r <= step] or [0])


def _ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def ranking(show):
    """[(rank, group index, score)] -- equal scores share a rank."""
    sc = show.scores()
    order = sorted(range(len(sc)), key=lambda i: (-sc[i], i))
    out, prev, rank = [], None, 0
    for pos, i in enumerate(order, 1):
        if sc[i] != prev:
            rank, prev = pos, sc[i]
        out.append((rank, i, sc[i]))
    return out


def group_stats(show, g):
    asked = [e for e in show.log if e.get("g") == g and e.get("kind") == "main"]
    right = [e for e in asked if e.get("ok")]
    bonus = [e for e in show.log if e.get("g") == g and e.get("kind") == "bonus" and e.get("ok")]
    pct = round(len(right) * 100 / len(asked)) if asked else 0
    return {"asked": len(asked), "right": len(right), "bonus": len(bonus), "pct": pct}


def _question_payload(q, lang, hidden=()):
    return {
        "id": q.id,
        "text": q.text_for(lang),
        "options": [{"n": n, "text": t, "hidden": n in hidden} for n, t in q.options_for(lang)],
        "level": q.difficulty,
        "practical": q.practical,
        "image": q.image.url if q.image else "",
        "level_label": _lvl_strings(lang).get("lvl_" + (q.difficulty or "medium"), ""),
        "practical_label": _lvl_strings(lang).get("lvl_practical", "") if q.practical else "",
    }


def _lvl_strings(lang):
    from .views import quiz_ui_strings
    return quiz_ui_strings(lang)


def _state_payload(show):
    st, cfg = show.state, show.config
    n = len(show.groups)
    total = cfg["per_group"] * n
    data = {
        "ok": True,
        "groups": [{"name": g["name"]} for g in show.groups],
        "scores": show.scores(),
        "seconds": cfg["seconds"],
        "turn": st["turn"],
        "total": total,
        "phase": st["phase"],
        "finished": bool(show.finished_at),
        "ladder": [_round_points(show, r) for r in range(1, cfg["per_group"] + 1)],
        "mode": cfg.get("mode", "normal"),
        "lang": cfg.get("lang", "en"),
    }
    if st["phase"] == "done" or show.finished_at:
        data["ranking"] = [{"rank": r, "g": i, "score": s} for r, i, s in ranking(show)]
        return data
    q = Questions.all_objects.get(id=st["order"][st["turn"]])
    data.update({
        "round": st["turn"] // n + 1,
        "group": st["turn"] % n,
        "answering": st.get("bonus_group", st["turn"] % n) if st["phase"] == "bonus" else st["turn"] % n,
        "points": _round_points(show, st["turn"] // n + 1),
        "question": _question_payload(q, cfg.get("lang", "en"), st.get("hidden", [])),
        "lifelines": {k: (k not in st["used"].get(str(st["turn"] % n), []))
                      for k in (CHAMP_HELPS if _is_champ(show) else ("5050", "pass"))},
    })
    if _is_champ(show):
        ch = st["champ"]
        data["champ"] = {"step": ch["step"], "out": ch["out"], "safe": champ_safe(cfg["per_group"]),
                         "banked": [_champ_banked(show, x) for x in ch["step"]]}
        data["poll"] = st.get("poll")
    if st["phase"] == "bonus":
        data["first_choice"] = st.get("first_choice")
    if st["phase"] == "reveal":
        data["reveal"] = st["reveal"]
        data["explanation"] = q.explanation_for(cfg.get("lang", "en"))
    return data


# ---------------------------------------------------------------- pages
def show_home(request):
    # 2026-12-01 (user): no login needed -- the group details are taken here and the show starts
    from .views import available_languages_for
    quizzes = list(Quizzes.objects.filter(status=True, group_enabled=True).order_by("title"))
    langs = {q.id: available_languages_for(q)[0] for q in quizzes}
    trainings = Training.objects.filter(trainer=request.user).select_related("quiz") if getattr(request.user, "user_type", 0) == 3 else []
    mine = GroupQuizShow.objects.select_related("quiz")
    if not _is_admin(request.user):
        from django.db.models import Q as _Q
        cond = _Q(owner_key__in=[k for k in _owned(request) if k] or ["-"])
        if request.user.is_authenticated:
            cond |= _Q(host=request.user)
        mine = mine.filter(cond)
    from states.models import District, States
    geo = {"states": [{"id": x.id, "name": x.state} for x in States.objects.order_by("state")],
           "districts": [{"id": d.id, "s": d.state_id, "name": d.name} for d in District.objects.order_by("name")]}
    error = ""
    if request.method == "POST":
        try:
            show = _create(request)
            return redirect("group_show_host", pk=show.pk)
        except ValueError as e:
            error = str(e)
    return render(request, "custom_admin/quizzes/group_show_home.html", {
        "quizzes": quizzes, "langs": langs, "trainings": trainings, "shows": mine[:30], "error": error,
        "form": request.POST if request.method == "POST" else {"quiz": request.GET.get("quiz", "")},
        "is_staffish": _is_staffish(request.user),
        "geo": geo,
        "back_rows": [dict(zip(("name", "members", "state", "district", "village", "trained_on", "trained_by", "type", "custom"), t))
                      for t in zip(*(request.POST.getlist(k) for k in ("g_name", "g_members", "g_state", "g_district",
                                                                        "g_village", "g_trained_on", "g_trained_by",
                                                                        "g_type", "g_custom")))]
        if request.method == "POST" else [],
    })


def _create(request):
    p = request.POST
    iph = _ip_hash(request)
    if not _is_staffish(request.user):
        since = timezone.now() - timezone.timedelta(days=1)
        recent = GroupQuizShow.objects.filter(created_at__gte=since)
        recent = recent.filter(host=request.user) if request.user.is_authenticated else recent.filter(host__isnull=True, ip_hash=iph)
        if recent.count() >= DAILY_LIMIT:
            raise ValueError(f"You can start up to {DAILY_LIMIT} group shows in a day. Please try again tomorrow.")
    try:
        quiz = Quizzes.objects.get(id=int(p.get("quiz") or 0), status=True, group_enabled=True)
    except (Quizzes.DoesNotExist, ValueError):
        raise ValueError("Please choose a quiz.")
    # 2026-12-01 (user): every group's details -- name, how many participants, where from, when and from whom
    # the training was taken. Used for the analysis page and the public training summary.
    from datetime import date as _date
    from states.models import District, States
    rows, seen = [], set()
    for i, name in enumerate(p.getlist("g_name")):
        name = " ".join(str(name or "").split())[:80]
        if not name:
            continue
        if name.lower() in seen:
            raise ValueError(f"The group name '{name}' is entered twice.")
        seen.add(name.lower())
        def val(key, n=120):
            lst = p.getlist(key)
            return " ".join(str(lst[i] if i < len(lst) else "").split())[:n]
        try:
            members = int(val("g_members", 5))
        except ValueError:
            members = 0
        if not 1 <= members <= 200:
            raise ValueError(f"Enter how many participants are in '{name}' (1 to 200).")
        st = States.objects.filter(id=val("g_state", 10) or 0).first() if val("g_state", 10).isdigit() else None
        if not st:
            raise ValueError(f"Choose the state of '{name}'.")
        di = District.objects.filter(id=val("g_district", 10) or 0, state=st).first() if val("g_district", 10).isdigit() else None
        if not di:
            raise ValueError(f"Choose the district of '{name}'.")
        try:
            trained_on = _date.fromisoformat(val("g_trained_on", 10))
        except ValueError:
            raise ValueError(f"Enter the training date of '{name}'.")
        if trained_on > timezone.localdate() or trained_on.year < 2015:
            raise ValueError(f"The training date of '{name}' is not valid.")
        gtype = val("g_type", 20)
        if gtype not in GROUP_TYPES:
            gtype = "Other"
        rows.append({"name": name, "type": gtype, "members": members, "village": val("g_village"), "district": di.name,
                     "district_id": di.id, "state": st.state, "state_id": st.id,
                     "trained_on": trained_on.isoformat(), "trained_by": val("g_trained_by")})
    if not 2 <= len(rows) <= MAX_GROUPS:
        raise ValueError(f"Add between 2 and {MAX_GROUPS} groups.")
    names = [r["name"] for r in rows]
    try:
        per_group = max(1, min(int(p.get("per_group") or 5), len(LADDER)))
        seconds = max(10, min(int(p.get("seconds") or 30), 120))
    except ValueError:
        raise ValueError("Questions per group and seconds must be numbers.")
    bank = list(Questions.objects.filter(quiz=quiz).values_list("id", "difficulty", "practical"))
    if p.get("mode") == "champ":
        # Champion style also uses Champion's own real-life questions (champ_only)
        bank += list(Questions.all_objects.filter(quiz=quiz, champ_only=True).values_list("id", "difficulty", "practical"))
        # 2026-12-10 (user): Champion = all real-life; direct questions only when there are not enough
        real = [b for b in bank if b[2]]
        if len(real) >= per_group * len(names):
            bank = real
    if len(bank) < len(names):
        raise ValueError("This quiz does not have enough questions for that many groups.")
    per_group = min(per_group, len(bank) // len(names))
    # 2026-12-09: same easy/medium/hard + real-life mix as the single-player quiz, and the rounds get
    # harder as the points go up: round 1 easiest, last round hardest. All groups in one round get the
    # same level, so it stays fair.
    from .views import mixed_question_sample
    level_of = {b[0]: {"easy": 0, "medium": 1, "hard": 2}.get(b[1], 1) for b in bank}
    ids = mixed_question_sample(bank, per_group * len(names))
    ids.sort(key=lambda i: (level_of[i], random.random()))
    rounds = [ids[r * len(names):(r + 1) * len(names)] for r in range(per_group)]
    for r in rounds:
        random.shuffle(r)
    ids = [i for r in rounds for i in r]
    mode = "champ" if p.get("mode") == "champ" else "normal"
    extra_state = {}
    if mode == "champ":
        taken = set(ids)
        reserve = {}
        for lvl in ("easy", "medium", "hard"):
            pool = [b[0] for b in bank if b[1] == lvl and b[0] not in taken]
            random.shuffle(pool)
            reserve[lvl] = pool[:len(names)]
            taken |= set(reserve[lvl])
        extra_state = {"champ": {"step": [0] * len(names), "out": [None] * len(names)}, "reserve": reserve, "poll": None}
    from .views import available_languages_for
    lang = p.get("lang") or "en"
    if lang != "en" and lang not in available_languages_for(quiz)[1]:
        lang = "en"
    training = None
    if p.get("training") and request.user.is_authenticated:
        training = Training.objects.filter(id=p.get("training"), trainer=request.user, quiz=quiz).first()
    import secrets
    key = secrets.token_hex(16)
    owned = _owned(request)[-30:] + [key]
    request.session["gqs_owned"] = owned
    request.session.modified = True
    return GroupQuizShow.objects.create(
        quiz=quiz, host=request.user if request.user.is_authenticated else None, training=training,
        owner_key=key, ip_hash=iph,
        title=" ".join((p.get("title") or "").split())[:200], place=" ".join((p.get("place") or "").split())[:200],
        groups=rows,
        config={"per_group": per_group, "seconds": seconds, "lang": lang, "mode": mode},
        state={"order": ids[: per_group * len(names)], "turn": 0, "phase": "ask", "used": {}, "hidden": [], **extra_state},
    )


def show_host(request, pk):
    show = _get_show(request, pk)
    if show.finished_at:
        return redirect("group_show_result", pk=show.pk)
    return render(request, "custom_admin/quizzes/group_show_host.html", {"show": show})


def show_state(request, pk):
    return JsonResponse(_state_payload(_get_show(request, pk)))


@require_POST
def show_act(request, pk):
    import json
    try:
        body = json.loads(request.body or b"{}")
    except ValueError:
        body = {}
    action = str(body.get("action") or "")
    with transaction.atomic():
        show = _get_show(request, pk)
        show = GroupQuizShow.objects.select_for_update().get(pk=show.pk)
        if show.finished_at:
            return JsonResponse(_state_payload(show))
        if _is_champ(show):
            return _champ_act(show, action, body)
        st, n = show.state, len(show.groups)
        g = st["turn"] % n
        q = Questions.all_objects.get(id=st["order"][st["turn"]]) if st["phase"] != "done" else None
        pts = _points(st["turn"] // n + 1)
        now = timezone.now().isoformat(timespec="seconds")

        def next_group():
            return (g + 1) % n

        if action == "5050" and st["phase"] == "ask" and "5050" not in st["used"].get(str(g), []):
            wrong = [k for k in (1, 2, 3, 4) if k != q.correct_option]
            st["hidden"] = random.sample(wrong, 2)
            st["used"].setdefault(str(g), []).append("5050")
        elif action in ("answer", "timeout", "pass") and st["phase"] in ("ask", "bonus"):
            if action == "pass" and (st["phase"] != "ask" or "pass" in st["used"].get(str(g), [])):
                return JsonResponse({"ok": False, "error": "Pass is not available."}, status=400)
            choice = None
            if action == "answer":
                try:
                    choice = int(body.get("choice"))
                except (TypeError, ValueError):
                    return JsonResponse({"ok": False, "error": "Choose an answer."}, status=400)
                if choice not in (1, 2, 3, 4) or choice in st.get("hidden", []):
                    return JsonResponse({"ok": False, "error": "Choose an answer."}, status=400)
            ok = choice == q.correct_option
            if st["phase"] == "ask":
                if action == "pass":
                    st["used"].setdefault(str(g), []).append("pass")
                show.log.append({"g": g, "q": q.id, "round": st["turn"] // n + 1, "choice": choice, "ok": ok,
                                 "points": pts if ok else 0, "kind": "main", "life": action if action == "pass" else None,
                                 "at": now})
                if ok or n < 2:
                    st.update(phase="reveal", reveal={"correct": q.correct_option, "choice": choice, "ok": ok, "by": g,
                                                      "points": pts if ok else 0})
                else:
                    st.update(phase="bonus", bonus_group=next_group(), first_choice=choice)
            else:  # bonus
                bg = st.get("bonus_group", next_group())
                if action == "pass":
                    action = "timeout"
                bp = pts // 2
                show.log.append({"g": bg, "q": q.id, "round": st["turn"] // n + 1, "choice": choice, "ok": ok,
                                 "points": bp if ok else 0, "kind": "bonus", "life": None, "at": now})
                st.update(phase="reveal", reveal={"correct": q.correct_option, "choice": choice, "ok": ok, "by": bg,
                                                  "points": bp if ok else 0, "bonus": True,
                                                  "first_choice": st.get("first_choice")})
        elif action == "skip_bonus" and st["phase"] == "bonus":
            st.update(phase="reveal", reveal={"correct": q.correct_option, "choice": None, "ok": False, "by": None,
                                              "points": 0, "first_choice": st.get("first_choice")})
        elif action == "next" and st["phase"] == "reveal":
            st["turn"] += 1
            for k in ("reveal", "bonus_group", "first_choice"):
                st.pop(k, None)
            st["hidden"] = []
            if st["turn"] >= len(st["order"]):
                st["phase"] = "done"
                show.finished_at = timezone.now()
            else:
                st["phase"] = "ask"
        elif action == "finish":
            st["phase"] = "done"
            show.finished_at = timezone.now()
        else:
            return JsonResponse({"ok": False, "error": "That step is not available now."}, status=400)
        show.state = st
        show.save(update_fields=["state", "log", "finished_at"])
    return JsonResponse(_state_payload(show))


def _champ_act(show, action, body):
    """Jaagruk Champion mode for a group show (called inside the select_for_update transaction)."""
    st, n, cfg = show.state, len(show.groups), show.config
    ch = st["champ"]
    g = st["turn"] % n
    q = Questions.all_objects.get(id=st["order"][st["turn"]]) if st["phase"] != "done" else None
    used = st["used"].setdefault(str(g), [])
    now = timezone.now().isoformat(timespec="seconds")
    extra = {}

    def advance():
        st["turn"] += 1
        while st["turn"] < len(st["order"]) and ch["out"][st["turn"] % n]:
            st["turn"] += 1
        for k in ("reveal",):
            st.pop(k, None)
        st.update(hidden=[], poll=None)
        if st["turn"] >= len(st["order"]) or all(ch["out"]):
            st["phase"] = "done"
            show.finished_at = timezone.now()
        else:
            st["phase"] = "ask"

    if action == "5050" and st["phase"] == "ask" and "5050" not in used:
        wrong = [k for k in (1, 2, 3, 4) if k != q.correct_option]
        st["hidden"] = random.sample(wrong, 2)
        used.append("5050")
    elif action == "poll" and st["phase"] == "ask" and "poll" not in used:
        from django.db.models import Count
        from .champion import POLL_MIN
        rows = (QuestionResponse.objects.filter(question_id=q.id).exclude(selected_option="")
                .values("selected_option").annotate(c=Count("id")))
        counts = {int(r["selected_option"]): r["c"] for r in rows if str(r["selected_option"]).isdigit()}
        source = "earlier"
        # 2026-12-09: the host may type how many hands went up for A-D in the hall; that wins over earlier answers
        hands = body.get("hands")
        if isinstance(hands, list) and len(hands) == 4:
            try:
                hc = [max(0, min(int(x or 0), 1000)) for x in hands]
            except (TypeError, ValueError):
                return JsonResponse({"ok": False, "error": "Enter numbers only."}, status=400)
            if sum(hc):
                counts, source = {k: hc[k - 1] for k in (1, 2, 3, 4) if k not in st.get("hidden", [])}, "hall"
        total = sum(counts.values())
        if source == "earlier" and total < POLL_MIN:
            extra["poll_few"] = True                           # help not used up
        else:
            st["poll"] = {"pct": {str(k): round(counts.get(k, 0) * 100 / total) for k in (1, 2, 3, 4)}, "n": total,
                          "source": source}
            used.append("poll")
    elif action == "swap" and st["phase"] == "ask" and "swap" not in used:
        res = st.get("reserve", {})
        lvl = q.difficulty if res.get(q.difficulty) else next((k for k, v in res.items() if v), None)
        if not lvl:
            return JsonResponse({"ok": False, "error": "No spare question is left."}, status=400)
        order = list(st["order"])
        order[st["turn"]] = res[lvl].pop()
        st["order"] = order
        st.update(hidden=[], poll=None)
        used.append("swap")
    elif action == "stop" and st["phase"] == "ask" and ch["step"][g] > 0:
        ch["out"][g] = "stop"
        show.log.append({"g": g, "q": q.id, "round": st["turn"] // n + 1, "choice": None, "ok": False, "points": 0,
                         "kind": "champ_stop", "life": None, "at": now})
        st.update(phase="reveal", reveal={"correct": q.correct_option, "choice": None, "ok": False, "by": g,
                                          "points": _champ_banked(show, ch["step"][g]), "stopped": True})
    elif action in ("answer", "timeout") and st["phase"] == "ask":
        choice = None
        if action == "answer":
            try:
                choice = int(body.get("choice"))
            except (TypeError, ValueError):
                return JsonResponse({"ok": False, "error": "Choose an answer."}, status=400)
            if choice not in (1, 2, 3, 4) or choice in st.get("hidden", []):
                return JsonResponse({"ok": False, "error": "Choose an answer."}, status=400)
        ok = choice == q.correct_option
        step = ch["step"][g]
        if ok:
            gain = _champ_banked(show, step + 1) - _champ_banked(show, step)
            ch["step"][g] = step + 1
            if ch["step"][g] >= cfg["per_group"]:
                ch["out"][g] = "won"
            show.log.append({"g": g, "q": q.id, "round": st["turn"] // n + 1, "choice": choice, "ok": True,
                             "points": gain, "kind": "main", "life": None, "at": now})
            st.update(phase="reveal", reveal={"correct": q.correct_option, "choice": choice, "ok": True, "by": g,
                                              "points": _champ_banked(show, step + 1), "won": ch["out"][g] == "won"})
        else:
            ch["out"][g] = "wrong"
            show.log.append({"g": g, "q": q.id, "round": st["turn"] // n + 1, "choice": choice, "ok": False,
                             "points": 0, "kind": "main", "life": None, "at": now})
            keep = _champ_safe_points(show, step)
            drop = keep - _champ_banked(show, step)
            if drop:
                show.log.append({"g": g, "q": q.id, "round": st["turn"] // n + 1, "choice": None, "ok": False,
                                 "points": drop, "kind": "champ_drop", "life": None, "at": now})
            st.update(phase="reveal", reveal={"correct": q.correct_option, "choice": choice, "ok": False, "by": g,
                                              "points": keep, "out": True})
    elif action == "next" and st["phase"] == "reveal":
        advance()
    elif action == "finish":
        st["phase"] = "done"
        show.finished_at = timezone.now()
    else:
        return JsonResponse({"ok": False, "error": "That step is not available now."}, status=400)
    st["champ"] = ch
    show.state = st
    show.save(update_fields=["state", "log", "finished_at"])
    return JsonResponse({**_state_payload(show), **extra})


def show_result(request, pk):
    show = _get_show(request, pk)
    rows = []
    for rank, i, score in ranking(show):
        gi = show.groups[i]
        rows.append({"rank": rank, "rank_text": _ordinal(rank), "g": i, "name": gi["name"], "score": score,
                     "members": gi.get("members"), "place": ", ".join(x for x in (gi.get("village"), gi.get("district"), gi.get("state")) if x),
                     "trained_on": gi.get("trained_on"), "trained_by": gi.get("trained_by"),
                     **group_stats(show, i), "cert_id": cert_id(show, i)})
    # 2026-12-11 (virality idea 3): data for the client-drawn "winners picture" (group names + points only)
    pic = {"title": show.title or show.quiz.title, "quiz": show.quiz.title, "place": show.place or "",
           "date": show.finished_at.strftime("%d %b %Y") if show.finished_at else "", "n": len(show.groups),
           "top": [{"rank": r["rank"], "name": __import__("quizzes.cert_v2", fromlist=["proper_name"]).proper_name(r["name"]), "score": r["score"]} for r in rows[:3] if r["score"] > 0],
           "url": "sahyogsetu.in/quiz/" + show.quiz.slug + "/"}
    return render(request, "custom_admin/quizzes/group_show_result.html", {"show": show, "rows": rows, "pic": pic})


# ---------------------------------------------------------------- certificates
def cert_id(show, g):
    return f"{CERT_PREFIX}{show.pk:04d}-{g + 1}"


def parse_cert_id(cid):
    """'SS-GQS-0007-2' -> (show, group index) or (None, None)."""
    if not str(cid or "").startswith(CERT_PREFIX):
        return None, None
    try:
        sid, g = cid[len(CERT_PREFIX):].split("-")
        show = GroupQuizShow.objects.select_related("quiz").get(pk=int(sid), finished_at__isnull=False)
        g = int(g) - 1
        if not 0 <= g < len(show.groups):
            return None, None
        return show, g
    except (ValueError, GroupQuizShow.DoesNotExist):
        return None, None


def _position(rank, n_groups):
    if rank == 1:
        return "Winner", "DISTINCTION"
    if rank <= 3:
        return f"{_ordinal(rank)} Place", "MERIT"
    return "Participant", "PASS"


def certificate_context_group(show, g):
    from .cert_v2 import ULF_EMBLEM, ULF_WIDE, VERIFY_BASE, _file_data_uri, _qr_data_uri, _role, path_data_uri, proper_name
    quiz = show.quiz
    rank = next(r for r, i, s in ranking(show) if i == g)
    position, grade = _position(rank, len(show.groups))
    cid = cert_id(show, g)
    gi = show.groups[g]
    # 2026-12-04 (user design): the place on each certificate is that group's own village, district and state
    parts = []
    for x in (gi.get("village"), gi.get("district"), gi.get("state")):   # "Lakshadweep, Lakshadweep" -> once
        if x and x.strip().lower() not in [y.lower() for y in parts]:
            parts.append(x.strip())
    own = ", ".join(parts)
    where = f" at {escape(own or show.place)}" if (own or show.place) else ""
    # 2026-12-04 (user's certificate design): position in words, "conducted through the Sahyog Setu platform"
    word = POSITION_WORDS[rank - 1] if rank <= len(POSITION_WORDS) else _ordinal(rank)
    if rank == 1:
        tail = "in recognition of securing <b>First Position as the Winning Team</b>."
    elif rank <= 3:
        tail = f"in recognition of securing <b>{word} Position</b>."
    else:
        tail = "in recognition of the team's participation."
    title = quiz.title[:-5] if quiz.title.lower().endswith(" quiz") else quiz.title
    body = (f"has participated as a team in the <b>{escape(title)} Group Quiz Show</b>, conducted through the Sahyog Setu "
            f"platform{where}, and is hereby awarded this certificate {tail}")
    from .sessions import trainer_sign_for
    tsig = trainer_sign_for(show.training.trainer if show.training_id else show.host)
    return {**tsig,
        "c_name": proper_name(show.groups[g]["name"]),
        "c_quiz": quiz.title,
        "c_group": True,
        "c_group_body": body,
        "c_points": show.scores()[g],
        "c_position": "First (Winner)" if rank == 1 else word,
        "c_rank": rank,
        "c_score": group_stats(show, g)["pct"],
        "c_grade": grade,
        "c_date": (show.finished_at or timezone.now()).strftime("%d %b %Y"),
        "c_id": cid,
        "c_verify_text": "sahyogsetu.in/certificate/verify/" + cid,
        "c_qr": _qr_data_uri(VERIFY_BASE + cid + "/"),
        "c_logo_left": path_data_uri(ULF_EMBLEM),
        "c_ulf_wide": path_data_uri(ULF_WIDE),
        "c_logo_right": _file_data_uri(quiz.logo_2),
        "c_sig1": _file_data_uri(quiz.authority1_sign_image),
        "c_sig2": _file_data_uri(quiz.authority2_sign_image),
        "c_auth1_name": quiz.authority1_name or "Authorized Signatory",
        "c_auth1_role": _role(quiz.authority1_designation),
        "c_auth2_name": quiz.authority2_name or "Authorized Signatory",
        "c_auth2_role": _role(quiz.authority2_designation),
    }


def _group_jpeg(show, g, scale=2.6, quality=90):
    from .cert_v2 import _cached, _shoot
    html = render_to_string("custom_admin/quizzes/_cert_standalone.html", certificate_context_group(show, g))
    return _cached(f"gqs{show.pk}-{g}", f"cert{scale}q{quality}", html, "jpg",
                   lambda: _shoot(html, ".cert", {"width": 1200, "height": 850}, scale, quality))


def show_certificate(request, pk, g, fmt):
    # 2026-12-11 (CEO): registration required before any download -- playing stays no-login,
    # the host logs in / registers to download (session data, incl. the show key, survives login)
    if not request.user.is_authenticated:
        from urllib.parse import quote
        return redirect(f"/accounts/login/?why=download&next={quote(f'/quiz/group/{int(pk)}/result/')}")
    show = _get_show(request, pk)
    g = int(g) - 1
    if not show.finished_at or not 0 <= g < len(show.groups):
        raise Http404
    jpeg = _group_jpeg(show, g)
    safe = "".join(c if c.isalnum() else "_" for c in show.groups[g]["name"])[:40] or "group"
    if fmt == "pdf":
        from io import BytesIO
        from PIL import Image
        from .cert_v2 import _cached

        def build():
            img = Image.open(BytesIO(jpeg)).convert("RGB")
            buf = BytesIO()
            img.save(buf, format="PDF", resolution=img.width / (297 / 25.4), title=f"Certificate {cert_id(show, g)}")
            return buf.getvalue()
        data, ctype, ext = _cached(f"gqs{show.pk}-{g}", "pdf", jpeg, "pdf", build), "application/pdf", "pdf"
    else:
        data, ctype, ext = jpeg, "image/jpeg", "jpg"
    resp = HttpResponse(data, content_type=ctype)
    resp["Content-Disposition"] = f'attachment; filename="Certificate_{safe}.{ext}"'
    resp["Cache-Control"] = "no-store"
    return resp


# ---------------------------------------------------------------- analysis (2026-12-01, user: "sara data analysis ho")
def _group_rows(shows):
    """One row per group of every finished show."""
    out = []
    for show in shows:
        rk = {i: r for r, i, s in ranking(show)}
        sc = show.scores()
        host_trainer = _is_staffish(show.host)
        done = (show.finished_at or show.created_at).date()
        for i, g in enumerate(show.groups or []):
            st = group_stats(show, i)
            gap = None
            if g.get("trained_on"):
                try:
                    from datetime import date as _d
                    gap = (done - _d.fromisoformat(g["trained_on"])).days
                except ValueError:
                    gap = None
            out.append({
                "show": show.pk, "date": done, "topic": show.quiz.title, "quiz_id": show.quiz_id,
                "group": g.get("name", ""), "type": g.get("type", ""), "members": int(g.get("members") or 0), "village": g.get("village", ""),
                "district": g.get("district", ""), "state": g.get("state", ""), "trained_on": g.get("trained_on", ""),
                "trained_by": g.get("trained_by", ""), "gap": gap, "points": sc[i], "asked": st["asked"],
                "right": st["right"], "pct": st["pct"], "rank": rk.get(i), "groups_in_show": len(show.groups),
                "host_type": "Trainer" if host_trainer else "Participant", "cert": cert_id(show, i),
            })
    return out


def _summarise(rows, key):
    agg = {}
    for r in rows:
        k = key(r) or "Not given"
        a = agg.setdefault(k, {"label": k, "shows": set(), "groups": 0, "members": 0, "asked": 0, "right": 0})
        a["shows"].add(r["show"]); a["groups"] += 1; a["members"] += r["members"]
        a["asked"] += r["asked"]; a["right"] += r["right"]
    res = []
    for a in agg.values():
        a["shows"] = len(a["shows"])
        a["pct"] = round(a["right"] * 100 / a["asked"]) if a["asked"] else 0
        res.append(a)
    return sorted(res, key=lambda a: (-a["members"], a["label"]))


def finished_shows(user=None, only_trainer_hosted=False):
    qs = GroupQuizShow.objects.filter(finished_at__isnull=False).select_related("quiz", "host").order_by("-finished_at")
    if user is not None and not (user.is_staff or user.is_superuser or getattr(user, "user_type", 2) == 1):
        qs = qs.filter(host=user)
    shows = list(qs)
    if only_trainer_hosted:
        shows = [s for s in shows if _is_staffish(s.host)]
    return shows


@login_required
def show_analysis(request):
    import csv
    from datetime import date as _d
    shows = finished_shows(request.user)
    rows = _group_rows(shows)
    f = {k: (request.GET.get(k) or "").strip() for k in ("from", "to", "quiz", "state", "host")}
    def keep(r):
        if f["from"] and str(r["date"]) < f["from"]:
            return False
        if f["to"] and str(r["date"]) > f["to"]:
            return False
        if f["quiz"] and str(r["quiz_id"]) != f["quiz"]:
            return False
        if f["state"] and r["state"] != f["state"]:
            return False
        if f["host"] and r["host_type"] != f["host"]:
            return False
        return True
    rows = [r for r in rows if keep(r)]
    if request.GET.get("export") == "csv":
        resp = HttpResponse(content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="group_quiz_groups_{_d.today().isoformat()}.csv"'
        resp.write("﻿")
        w = csv.writer(resp)
        w.writerow(["Date", "Topic", "Group", "Group type", "Participants", "Village", "District", "State", "Training date",
                    "Training given by", "Days after training", "Points", "Correct", "Asked", "Score %", "Position",
                    "Groups in show", "Hosted by", "Certificate No."])
        for r in rows:
            w.writerow([r["date"], r["topic"], r["group"], r["type"], r["members"], r["village"], r["district"], r["state"],
                        r["trained_on"], r["trained_by"], "" if r["gap"] is None else r["gap"], r["points"], r["right"],
                        r["asked"], r["pct"], r["rank"], r["groups_in_show"], r["host_type"], r["cert"]])
        return resp
    asked = sum(r["asked"] for r in rows)
    gaps = [r["gap"] for r in rows if r["gap"] is not None]
    kpi = {
        "shows": len({r["show"] for r in rows}), "groups": len(rows), "members": sum(r["members"] for r in rows),
        "states": len({r["state"] for r in rows if r["state"]}), "districts": len({(r["state"], r["district"]) for r in rows if r["district"]}),
        "pct": round(sum(r["right"] for r in rows) * 100 / asked) if asked else 0,
        "gap": round(sum(gaps) / len(gaps)) if gaps else None,
    }
    def bucket(r):
        g = r["gap"]
        if g is None:
            return "Not given"
        return "Same week (0–7 days)" if g <= 7 else "Within a month (8–30 days)" if g <= 30 else "1–3 months" if g <= 90 else "More than 3 months"
    by_gap = _summarise(rows, bucket)
    order = ["Same week (0–7 days)", "Within a month (8–30 days)", "1–3 months", "More than 3 months", "Not given"]
    by_gap.sort(key=lambda a: order.index(a["label"]) if a["label"] in order else 9)
    by_month = sorted(_summarise(rows, lambda r: r["date"].strftime("%Y-%m")), key=lambda a: a["label"])
    all_rows = _group_rows(shows)
    return render(request, "custom_admin/quizzes/group_show_analysis.html", {
        "kpi": kpi, "f": f, "rows": rows[:500],
        "by_topic": _summarise(rows, lambda r: r["topic"]),
        "by_state": _summarise(rows, lambda r: r["state"]),
        "by_district": _summarise(rows, lambda r: f'{r["district"]}, {r["state"]}' if r["district"] else ""),
        "by_trainer": _summarise(rows, lambda r: r["trained_by"]),
        "by_gap": by_gap, "by_month": by_month,
        "quizzes": sorted({(r["quiz_id"], r["topic"]) for r in all_rows}, key=lambda x: x[1]),
        "states": sorted({r["state"] for r in all_rows if r["state"]}),
        "is_staffish": _is_staffish(request.user), "query": request.GET.urlencode(),
    })


# ---------------------------------------------------------------- public summary (2026-12-01, user: "training ki
# information community capacity building mein dikhe"). Read by the ULF website. Only shows run by a trainer or
# admin (a participant-run show is not an official training record), no group or person names.
def public_summary(request):
    import re as _re
    shows = finished_shows(None, only_trainer_hosted=True)
    sessions, groups_total, people_total, places = [], 0, 0, set()
    for show in shows:
        gs = [g for g in show.groups or [] if g.get("members")]
        if not gs:
            continue
        asked = right = 0
        for i in range(len(show.groups)):
            st = group_stats(show, i)
            asked += st["asked"]; right += st["right"]
        dists = sorted({f'{g.get("district")}, {g.get("state")}' for g in gs if g.get("district")})
        trained = sorted({g.get("trained_on") for g in gs if g.get("trained_on")})
        people = sum(int(g.get("members") or 0) for g in gs)
        topic = _re.sub(r"\s*\bquiz\b\s*", " ", show.quiz.title, flags=_re.I).strip()
        sessions.append({"date": (show.finished_at).date().isoformat(), "training": topic,
                         "places": dists, "states": sorted({g.get("state") for g in gs if g.get("state")}),
                         "groups": len(gs), "participants": people,
                         "score": round(right * 100 / asked) if asked else None,
                         "trained_from": trained[0] if trained else None, "trained_to": trained[-1] if trained else None})
        groups_total += len(gs); people_total += people; places.update(dists)
    return JsonResponse({"ok": True, "sessions": sessions[:50],
                         "totals": {"sessions": len(sessions), "groups": groups_total, "participants": people_total,
                                    "districts": len(places)}},
                        json_dumps_params={"ensure_ascii": False})


def fo_feed(request):
    """2026-12-01 (user: group shows -> upliftdata.cloud): finished Group Quiz Shows for the Field Ops app, so a
    field team member can attach the show held in a training session to that session's report. Server-to-server
    only: needs the shared key (SAHYOG_FO_FEED_KEY, header X-Feed-Key). Group names and counts only -- no member
    names, mobiles or IP data. ?id=<show> for one show, or ?date=YYYY-MM-DD[&days=n] for shows around a date."""
    import datetime as _dt
    import hmac
    import os
    key = os.environ.get("SAHYOG_FO_FEED_KEY", "")
    if not key or not hmac.compare_digest(request.headers.get("X-Feed-Key", ""), key):
        raise Http404
    qs = GroupQuizShow.objects.filter(finished_at__isnull=False).select_related("quiz", "training", "host")
    if request.GET.get("id"):
        try:
            qs = qs.filter(pk=int(request.GET["id"]))
        except ValueError:
            raise Http404
    else:
        try:
            day = _dt.date.fromisoformat(request.GET.get("date") or "")
        except ValueError:
            day = timezone.localdate()
        try:
            days = max(0, min(int(request.GET.get("days") or 3), 15))
        except ValueError:
            days = 3
        qs = qs.filter(finished_at__date__gte=day - _dt.timedelta(days=days),
                       finished_at__date__lte=day + _dt.timedelta(days=days))
    out = []
    for show in qs.order_by("-finished_at")[:40]:
        groups, asked_all, right_all = [], 0, 0
        scores = show.scores()
        for i, g in enumerate(show.groups or []):
            st = group_stats(show, i)
            asked_all += st["asked"]; right_all += st["right"]
            groups.append({"name": str(g.get("name") or f"Group {i + 1}")[:80], "members": int(g.get("members") or 0),
                           "village": str(g.get("village") or "")[:120], "district": str(g.get("district") or "")[:80],
                           "state": str(g.get("state") or "")[:80], "trainedOn": g.get("trained_on") or "",
                           "trainedBy": str(g.get("trained_by") or "")[:120], "points": scores[i] if i < len(scores) else 0,
                           "correctPct": st["pct"]})
        # 2026-12-09: correct % by question level (Easy / Medium / Hard / Real-life) for the session report
        main = [e for e in (show.log or []) if isinstance(e, dict) and e.get("kind", "main") == "main" and e.get("q")]
        qinfo = dict((i, (d, p)) for i, d, p in Questions.all_objects.filter(id__in={e["q"] for e in main})
                     .values_list("id", "difficulty", "practical"))
        by_level = []
        for key, label in (("easy", "Easy"), ("medium", "Medium"), ("hard", "Hard"), ("practical", "Real-life")):
            hit = [e for e in main if e["q"] in qinfo and (qinfo[e["q"]][1] if key == "practical" else qinfo[e["q"]][0] == key)]
            if hit:
                by_level.append({"label": label, "asked": len(hit), "pct": round(sum(1 for e in hit if e.get("ok")) * 100 / len(hit))})
        out.append({"id": show.pk, "byLevel": by_level, "finishedAt": timezone.localtime(show.finished_at).strftime("%Y-%m-%d %H:%M"),
                    "date": timezone.localtime(show.finished_at).date().isoformat(),
                    "quiz": show.quiz.title, "title": show.title or "", "place": show.place or "",
                    "training": show.training.name if show.training_id else "",
                    "groups": groups, "participants": sum(g["members"] for g in groups),
                    "correctPct": round(right_all * 100 / asked_all) if asked_all else None})
    return JsonResponse({"ok": True, "shows": out}, json_dumps_params={"ensure_ascii": False})


def reach_districts(request):
    """2026-12-10 (user: Uplift website map of everyone connected with us): Sahyog Setu people per district --
    registered participants (profile district) + people in trainer-hosted group quiz shows (each group's
    district). Counts only. Privacy (same rule as ULF MIS, PRIV_MIN_CELL 5): a count under 5 is sent as
    'few', never as a number."""
    from django.contrib.auth import get_user_model
    from django.db.models import Count
    from django.utils import timezone as _tz
    # 2026-12-10 (user: "quiz ke saare district jitne bhi state se user sab count"): every person once --
    # the profile district, else the place ("District, State") of their latest quiz (guests included);
    # demo attempts, staff and test names left out (same rule as the MIS Quiz Activity feed)
    from .activity import _real, _is_test, _split_place
    from .models import QuizAttempt
    where = {}
    for a in _real(QuizAttempt.all_objects.exclude(place__isnull=True).exclude(place="")).order_by("-started_at"):
        if a.user_id not in where and not _is_test(a.user):
            d, st = _split_place(a.place)
            if d:
                where[a.user_id] = (d, st)
    for u in (get_user_model().objects.filter(is_staff=False, is_superuser=False, district__isnull=False)
              .select_related("district", "state")):
        if not _is_test(u):
            where[u.id] = (u.district.name, u.state.state if u.state_id else "")
    cnt = {}
    for k in where.values():
        cnt.setdefault(k, [0, 0])[0] += 1
    for show in finished_shows(None, only_trainer_hosted=True):
        for g in show.groups or []:
            if g.get("district") and g.get("members"):
                k = (g["district"], g.get("state") or "")
                cnt.setdefault(k, [0, 0])[1] += int(g.get("members") or 0)
    few = lambda n: n if n >= 5 else ("few" if n else 0)
    rows = [{"d": d, "s": s, "users": few(u), "groups": few(gp)} for (d, s), (u, gp) in sorted(cnt.items())]
    # totals only (no place): every person counts in the website's "People Connected", also where a district has under 5
    resp = JsonResponse({"ok": True, "districts": rows, "total_users": len(where),
                         "total_groups": sum(gp for _u, gp in cnt.values()),
                         "states": sorted({st for (_d, st) in cnt if st}), "updated_at": _tz.now().isoformat(timespec="minutes")},
                        json_dumps_params={"ensure_ascii": False})
    resp["Cache-Control"] = "public, max-age=600"
    return resp

"""Turns src_<quiz>.py (correct option written first) into <quiz>.json with the correct answer at a
rotating position, so the right answer is not always the same number. Same order for every language."""
import importlib.util, json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
# 2026-12-11: Bengali + Odia for the Champion-only questions live in bnor_src.json (same order, correct option first)
BNOR = json.load(open(os.path.join(here, "bnor_src.json"), encoding="utf-8"))
for f in sorted(os.listdir(here)):
    if not (f.startswith("src_") and f.endswith(".py")):
        continue
    spec = importlib.util.spec_from_file_location(f[:-3], os.path.join(here, f)); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    out = []
    for i, r in enumerate(m.Q):
        pos = (i * 3 + m.QUIZ) % 4                      # where the correct option goes (0-3)
        order = [1, 2, 3]; order.insert(pos, 0)          # indices into the written list
        row = {"lvl": r["lvl"], "topic": r.get("topic", ""), "ans": pos + 1}
        extra = BNOR.get(str(m.QUIZ), [])
        if i < len(extra):
            r = dict(r, **{k: tuple(v) for k, v in extra[i].items()})
        for lang in ("en", "hi", "mr", "gu", "ta", "te", "bn", "or"):
            if lang not in r:
                continue
            q, o, e = r[lang]
            assert len(o) == 4, (f, i, lang)
            row[lang] = {"q": q, "o": [o[k] for k in order], "e": e}
        out.append(row)
    json.dump(out, open(os.path.join(here, f"{m.QUIZ}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f, len(out), "->", f"{m.QUIZ}.json", {k: sum(1 for x in out if x["lvl"] == k) for k in ("easy", "medium", "hard")})

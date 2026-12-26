"""Check selected v11 results in a saved report. Python 3.8+, standard library.

    python verification/verify.py --root <hex>  # also pin the five published files
    python verification/verify.py               # local consistency only

Check file hashes and membership, compare saved grades and charge sweeps,
then match selected numbers and wording in both formats. No engine run,
verification of provenance, or interpretation of the surrounding prose.
"""
import argparse
import hashlib
import html
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOP = HERE.parent
EV = HERE / "evidence"
EPS = 0.01          # rde/config.py utility_eps
SEL_DIV = 4.0       # rde/engine.py _SELECTION_DIV
OVERFIT_GAP = 0.05  # rde/engine.py, declared bench-vs-holdout gap
CHARGES = {"0.0", "0.25", "0.5", "1.0"}
FLAGS = {"beats", "matches", "below"}
EVIDENCE = {"frozen_bar_regrade.txt", "v11_citable_run_claims.json", "scrubbed_run_20260702_claims.json"}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def sel_factor(n):
    return 1.0 + math.log2(max(n, 2)) / SEL_DIV


def region(m, n=None):
    """Engine._classify_vs_ms uses the selection penalty. _classify_vs (artifact) uses EPS alone."""
    if m > EPS * (sel_factor(n) if n is not None else 1.0):
        return "beats"
    return "matches" if m >= -EPS else "below"


def integrity():
    problems, listed = [], set()
    expected = {"report.md", "index.html"} | {"verification/evidence/" + f for f in EVIDENCE}
    man = HERE / "MANIFEST.sha256"
    if not man.exists():
        return ["MANIFEST.sha256 missing"], None
    for number, line in enumerate(man.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        digest, _, rel = line.partition("  ")
        if not re.fullmatch("[0-9a-f]{64}", digest) or rel not in expected or rel in listed:
            problems.append(f"invalid, unexpected or duplicate manifest entry at line {number}")
            continue
        listed.add(rel)
        p = TOP / rel
        if not p.is_file():
            problems.append(f"listed file missing: {rel}")
        elif sha(p) != digest:
            problems.append(f"hash mismatch: {rel}")
    for rel in sorted(expected - listed):
        problems.append(f"missing manifest entry: {rel}")
    for p in EV.rglob("*"):
        rel = p.relative_to(TOP).as_posix()
        if p.is_file() and rel not in listed:
            problems.append(f"unlisted evidence file: {rel}")
    return problems, sha(man)


def frozen_bar():
    """evidence/frozen_bar_regrade.txt: the re-grade of the 10 prior v9/v10 winners (Table 3, row 1)"""
    probs = []
    lines = (EV / "frozen_bar_regrade.txt").read_text(encoding="utf-8").splitlines()
    h = re.search(r"n_graded=(\d+), selection_factor=([\d.]+); eps_beats=([\d.]+)", lines[0])
    n = int(h.group(1))
    if f"{sel_factor(n):.3f}" != h.group(2) or f"{EPS * sel_factor(n):.4f}" != h.group(3):
        probs.append(f"frozen bar header: selection penalty for n={n} recomputes to {sel_factor(n):.3f}")
    fronts = {k: [float(q) for q, _ in re.findall(r"\(([\d.]+), (\d+)\)", l)]
              for k, l in (("static", lines[1]), ("adaptive", lines[2]))}
    rows, i = {}, 3
    while i < len(lines):
        m = re.match(r"(\w+)\s+\S+\s+c\d+\s+([\d.]+)\s+(\w+)\s+([+-][\d.]+)\s+(\w+)\s+([+-][\d.]+)\s+(True|False)\s+"
                     r"(True|False)", lines[i])
        if m:
            name, wcr, sflag, smar, aflag, amar, robust, fragile = m.groups()
            points = re.findall(r"([\d.]+): '(\w+)'", lines[i + 1])
            sweep = dict(points)
            if name in rows:
                probs.append(f"frozen bar: duplicate row {name}")
            if (len(points) != len(CHARGES) or set(sweep) != CHARGES or
                    not set(sweep.values()) <= FLAGS or sweep.get("0.25") != aflag):
                probs.append(f"{name}: incomplete or inconsistent frozen-bar charge sweep")
            rows[name] = dict(adaptive=aflag, margin=float(amar), robust=robust == "True", fragile=fragile == "True")
            for tier, flag, mar in (("static", sflag, smar), ("adaptive", aflag, amar)):
                if region(float(mar), n) != flag:
                    probs.append(f"{name} {tier}: margin {mar} recomputes to {region(float(mar), n)}, file says {flag}")
                comp = float(wcr) - float(mar)
                if not any(abs(comp - q) <= 0.0006 for q in fronts[tier]):
                    probs.append(f"{name} {tier}: wCR - margin = {comp:.4f} is not a point of the printed front")
            if (all(v == "beats" for v in sweep.values()) and len(sweep) == 4) != rows[name]["robust"]:
                probs.append(f"{name}: robust column disagrees with its charge sweep {sweep}")
            i += 2
        else:
            i += 1
    if len(rows) != n:
        probs.append(f"frozen bar: header says n_graded={n}, found {len(rows)} rows")
    beats = sum(r["adaptive"] == "beats" for r in rows.values())
    robust = sum(r["robust"] for r in rows.values())
    frag = sorted(k for k, r in rows.items() if r["fragile"])
    s = re.search(r"SUMMARY: (\d+)/(\d+) beats_adaptive_human.*?; (\d+)/(\d+) robust_beats.*fragile: \[(.*)\]", lines[-1]
                  if lines[-1].strip() else lines[-2])
    if not s or tuple(map(int, s.groups()[:4])) != (beats, n, robust, n) or \
            sorted(re.findall(r"'(\w+)'", s.group(5))) != frag:
        probs.append("frozen bar SUMMARY line disagrees with its own rows")
    return probs, dict(beats=beats, robust=robust, n=n, rows=rows)


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def grade_summary(c):
    """Both saved runs use the same per-operation grades and charge sweep."""
    ops = c["op_utility_adaptive"]
    n = c["n_graded"]
    if type(n) is not int or n < 1 or len(ops) != n:
        raise ValueError("n_graded disagrees with per-op grades")
    if round(sel_factor(n), 4) != c["selection_factor"]:
        raise ValueError("selection_factor does not recompute")
    flags = {flag + "_human" for flag in FLAGS}
    winners = set()
    for tier in ("static", "adaptive"):
        grades, totals = c["op_utility_" + tier], c["utility_" + tier]
        if set(grades) != set(ops) or not set(grades.values()) <= flags or set(totals) != flags:
            raise ValueError(f"incomplete or invalid {tier} grades")
        for k in sorted(flags):
            if type(totals[k]) is not int or sum(v == k for v in grades.values()) != totals[k]:
                raise ValueError(f"utility_{tier}.{k} disagrees with the per-op flags")
        winners.update(nm for nm, grade in grades.items() if grade == "beats_human")
    if set(c["sensitivity"]) != set(ops):
        raise ValueError("charge sweeps must cover exactly the graded ops")
    robust = []
    for nm, sweep in c["sensitivity"].items():
        if (set(sweep) != CHARGES or not set(sweep.values()) <= flags or
                sweep["0.25"] != ops[nm]):
            raise ValueError(f"{nm}: incomplete or inconsistent charge sweep")
        if all(v == "beats_human" for v in sweep.values()):
            robust.append(nm)
    if not isinstance(c["robust_beats"], list) or sorted(robust) != sorted(c["robust_beats"]):
        raise ValueError("robust_beats disagrees with the charge sweeps")
    return winners


def v11_run(bar_rows):
    """Cross-check the cited benchmark, hold-out loss and ranking of recorded distances."""
    probs = []
    c = json.loads((EV / "v11_citable_run_claims.json").read_text(encoding="utf-8"))
    winners = grade_summary(c)
    seed = c["holdout"].get("seed")
    if type(seed) is not int or not 0 <= seed < 2**32:
        probs.append("v11 run: missing or invalid hold-out seed")
    hold = c["holdout"]["margins"]
    if len(winners) != 2 or set(hold) != winners:
        probs.append(f"v11 run: expected hold-out margins for {sorted(winners)}")
    for nm, h in hold.items():
        bench, margin = h["bench_margin"], h["holdout_margin"]
        if not finite(bench) or not finite(margin):
            probs.append(f"{nm}: invalid margin")
            continue
        if h["comparator"] != "wtlfu2" or margin >= 0:
            probs.append(f"{nm}: expected a hold-out loss to W-TinyLFU (wtlfu2)")
        if h["overfit"] is not True or bench - margin <= OVERFIT_GAP:
            probs.append(f"{nm}: expected overfit flag and gap above {OVERFIT_GAP}")
        if nm not in bar_rows or bar_rows[nm]["adaptive"] != "beats" or bar_rows[nm]["margin"] != bench:
            probs.append(f"{nm}: benchmark win disagrees with the frozen-bar re-grade")
    distances = {nm: row["distance"] for nm, row in c["behavioral_distance"].items()}
    if set(distances) != set(c["op_utility_adaptive"]) or any(
            not finite(d) or d < 0 for d in distances.values()):
        probs.append("v11 run: incomplete or invalid behavioural distances")
    else:
        ranked = sorted(distances, key=distances.get, reverse=True)
        if set(ranked[:2]) != winners or (len(ranked) > 2 and distances[ranked[1]] == distances[ranked[2]]):
            probs.append("v11 run: winners must have the two largest distances, without a tie for third")
    return probs, dict(n=c["n_graded"], beats=c["utility_adaptive"]["beats_human"],
                       robust=len(c["robust_beats"]), hold=hold)


def scrubbed_run():
    """The July pilot graded a single operation, with no hold-out winners."""
    c = json.loads((EV / "scrubbed_run_20260702_claims.json").read_text(encoding="utf-8"))
    if grade_summary(c) or set(c["op_utility_adaptive"]) != {"clock_approx"}:
        raise ValueError("scrubbed run: expected clock_approx alone and no wins")
    g = c["recommended_grade"]
    for tier in ("adaptive", "static"):
        margin = g[tier + "_margin"]
        if (not finite(margin) or region(margin) + "_human" != g[tier] or
                g[tier] != c["op_utility_" + tier]["clock_approx"]):
            raise ValueError(f"scrubbed run: inconsistent {tier} grade or margin")
    return dict(n=c["n_graded"], margin=g["adaptive_margin"])


def essay_text(p):
    t = p.read_text(encoding="utf-8")
    if p.suffix == ".html":
        t = re.sub(r"<[^>]+>", " ", t)
        t = html.unescape(t)
    t = t.replace("−", "-").replace("‑", "-").replace("*", "")
    return re.sub(r"\s+", " ", t)


WORDS = {"zero": 0, "one": 1, "two": 2, "ten": 10, "fourteen": 14}


def replay(bar, run, scrub):
    probs, checked = [], 0
    want = {
        "Table 3, prior winners, beats at declared charge": (r"10 prior v9/v10 winners \| ?(\d+) of (\d+)|"
                                                             r"10 prior v9/v10 winners (\d+) of (\d+)",
                                                             (bar["beats"], bar["n"])),
        "Table 3, prior winners, robust": (r"10 prior v9/v10 winners \|? ?\d+ of \d+ \|? ?(\d+) of (\d+)",
                                           (bar["robust"], bar["n"])),
        "Table 3, citable run, beats at declared charge": (r"(\d+) ops in the citable v11 run \|? ?(\d+) of (\d+)",
                                                           (run["n"], run["beats"], run["n"])),
        "Table 3, citable run, robust": (r"ops in the citable v11 run \|? ?\d+ of \d+ \|? ?(\d+) of (\d+)",
                                         (run["robust"], run["n"])),
        "abstract, zero of ten survived": (r"(\w+) of (\w+) prior winners survived", (bar["robust"], bar["n"])),
        "scrubbed run, adaptive margin": (r"below the best human policy \((-[\d.]+) on the adaptive tier\)",
                                          (round(scrub["margin"], 3),)),
        "scrubbed run, ops graded": (r"n_graded=(\d+)", (scrub["n"],)),
    }
    for nm, h in run["hold"].items():
        want[f"hold-out, {nm}"] = (re.escape(nm) + r" bench ([+-][\d.]+) -?\S* hold-out ([+-][\d.]+)",
                                   (round(h["bench_margin"], 3), round(h["holdout_margin"], 3)))
    for f in ("report.md", "index.html"):
        text = essay_text(TOP / f)
        for label, (pat, expect) in want.items():
            m = re.search(pat, text)
            if not m:
                probs.append(f"{f}: could not find '{label}' in the essay")
                continue
            got = tuple(g for g in m.groups() if g is not None)
            got = tuple(WORDS[g.lower()] if g.lower() in WORDS else (float(g) if "." in g else int(g)) for g in got)
            checked += 1
            if got != tuple(expect):
                probs.append(f"{f}: {label}: essay says {got}, evidence says {tuple(expect)}")
        checked += 1
        # One literal passage check per format. The ranking itself is checked
        # from recorded numbers in v11_run. Prose needs an independent reader.
        phrase = "flagged those same two ops as the most behaviorally distant from any reference"
        if text.count(phrase) != 1 or "overfit: true" not in text:
            probs.append(f"{f}: expected distance or overfit wording is missing or changed")
    return probs, checked


def main():
    global TOP, HERE, EV
    parser = argparse.ArgumentParser(description="Check the v11 essay and its evidence.", allow_abbrev=False)
    parser.add_argument("--root", type=str.lower, help="require this manifest SHA-256")
    parser.add_argument("--tree", type=Path, help="check another copy with this verifier")
    args = parser.parse_args()
    want = args.root
    if want is not None and not re.fullmatch("[0-9a-f]{64}", want):
        parser.error("--root requires a 64-character hexadecimal SHA-256")
    if args.tree:
        TOP = args.tree.resolve()
        HERE, EV = TOP / "verification", TOP / "verification" / "evidence"
    try:
        ip, root = integrity()
    except (OSError, UnicodeError) as e:
        ip, root = [f"manifest or input unreadable: {e}"], None
    try:
        bp, bar = frozen_bar()
        rp, run = v11_run(bar["rows"])
        scrub = scrubbed_run()
        cp = bp + rp
        ep, n = replay(bar, run, scrub) if not cp else ([], 0)
    except Exception as e:  # a malformed evidence file is a failure, not a crash
        cp, ep, n = [f"evidence unreadable: {type(e).__name__}: {e}"], [], 0
    for name, probs, extra in (("INTEGRITY", ip, ""), ("RECOMPUTE", cp, ""),
                               ("REPLAY", ep, f" ({n} selected checks across Markdown and HTML)")):
        if name == "REPLAY" and not n:
            print("REPLAY: SKIPPED (recomputation failed)")
            continue
        print(f"{name}: {'PASS' if not probs else 'FAIL'}{extra}")
        for p in probs:
            print(f"  - {p}")
    print(f"ROOT: {root}")
    if want:
        print(f"ROOT CHECK: {'PASS' if want == root else 'FAIL'} (supplied root {want})")
    ok = not (ip or cp or ep) and (want is None or want == root)
    note = "" if not ok else (" (root matches the supplied root)" if want else " (root not checked: pass --root <published hex>)")
    print("VERDICT:", ("VERIFIED" if ok else "NOT VERIFIED") + note)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

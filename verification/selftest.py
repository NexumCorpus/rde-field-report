"""Exercise each layer of verify.py on temporary copies of the published inputs, offline."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TOP = Path(__file__).resolve().parent.parent
CITED = "verification/evidence/v11_citable_run_claims.json"
BAR = "verification/evidence/frozen_bar_regrade.txt"
SCRUBBED = "verification/evidence/scrubbed_run_20260702_claims.json"
MANIFEST = "verification/MANIFEST.sha256"
CASES = [
    ("clean", None, None, "VERDICT: VERIFIED"),
    ("Table 3 forged in report.md: robust 0 of 10 -> 1 of 10", "report.md",
     ("| 10 prior v9/v10 winners | 7 of 10 | 0 of 10 |", "| 10 prior v9/v10 winners | 7 of 10 | 1 of 10 |"), "REPLAY: FAIL"),
    ("hold-out forged in index.html", "index.html", ("&minus;0.171", "&minus;0.017"), "REPLAY: FAIL"),
    ("missing winner", CITED, ("holdout", "margins", "ad_guard15"), "RECOMPUTE: FAIL"),
    ("missing charge point", CITED, ("sensitivity", "ad_thrash", "1.0"), "RECOMPUTE: FAIL"),
    ("missing sweep", CITED, ("sensitivity", "rec_logf"), "RECOMPUTE: FAIL"),
    ("missing scrubbed grade", SCRUBBED, ("op_utility_adaptive", "clock_approx"), "RECOMPUTE: FAIL"),
    ("contradictory scrubbed grade", SCRUBBED,
     (("op_utility_adaptive", "clock_approx"), "beats_human"), "RECOMPUTE: FAIL"),
    ("missing seed", CITED, ("holdout", "seed"), "RECOMPUTE: FAIL"),
    ("wrong comparator", CITED, (("holdout", "margins", "ad_guard15", "comparator"), "other"),
     "RECOMPUTE: FAIL"),
    ("non-finite distance", CITED, (("behavioral_distance", "ad_thrash", "distance"), float("inf")),
     "RECOMPUTE: FAIL"),
    ("ambiguous top two", CITED, (("behavioral_distance", "rec_logf", "distance"), 0.2247),
     "RECOMPUTE: FAIL"),
    ("changed distance wording", "report.md",
     ("as the most behaviorally distant", "as NOT the most behaviorally distant"), "REPLAY: FAIL"),
    ("wrong denominator", BAR, ("0/10 robust_beats", "0/11 robust_beats"), "RECOMPUTE: FAIL"),
    ("incomplete frozen sweep", BAR, ("0.0: 'matches', ", ""), "RECOMPUTE: FAIL"),
    ("essay omitted from manifest", MANIFEST, None, "INTEGRITY: FAIL"),
]


def run(case):
    name, f, edit, want = case
    with tempfile.TemporaryDirectory() as d:
        copy = Path(d) / "repo"
        shutil.copytree(TOP / "verification/evidence", copy / "verification/evidence")
        for filename in ("report.md", "index.html", MANIFEST, "verification/make_manifest.py"):
            shutil.copyfile(TOP / filename, copy / filename)
        if f == MANIFEST:
            p = copy / f
            p.write_bytes(b"".join(line for line in p.read_bytes().splitlines(True) if b"  report.md" not in line))
        elif f:
            p = copy / f
            t = p.read_text(encoding="utf-8")
            if f in (CITED, SCRUBBED):
                data = node = json.loads(t)
                # A path deletes a key. A (path, value) pair replaces it.
                replace = isinstance(edit[0], tuple)
                path = edit[0] if replace else edit
                for key in path[:-1]:
                    node = node[key]
                if replace:
                    node[path[-1]] = edit[1]
                else:
                    del node[path[-1]]
                t = json.dumps(data)
            else:
                assert t.count(edit[0]) == 1, f"selftest edit target not found once in {f}"
                t = t.replace(edit[0], edit[1])
            p.write_bytes(t.encode("utf-8"))  # write_text(newline=) needs 3.10
            subprocess.run([sys.executable, "-I", str(copy / "verification" / "make_manifest.py")],
                           check=True, capture_output=True)
        # always the ORIGINAL verifier, never the copy's
        r = subprocess.run([sys.executable, "-I", str(TOP / "verification" / "verify.py"), "--tree", str(copy)],
                           capture_output=True, text=True)
        ok = r.returncode == int(f is not None) and want in r.stdout and not r.stderr
        if f and f != MANIFEST:
            ok = ok and "INTEGRITY: PASS" in r.stdout
        print(f"{'ok  ' if ok else 'FAIL'} {name}: {'VERIFIED' if r.returncode == 0 else 'NOT VERIFIED'}")
        for line in r.stdout.splitlines():
            if line.startswith("  - ") and "MANIFEST" not in line:
                print("       " + line.strip())
        return ok


if __name__ == "__main__":
    results = [run(c) for c in CASES]
    missing = subprocess.run([sys.executable, "-I", str(TOP / "verification/verify.py"), "--root"],
                             capture_output=True, text=True)
    results.append(missing.returncode == 2 and "--root" in missing.stderr)
    print("ok  " if results[-1] else "FAIL", "missing --root value rejected")
    wrong = subprocess.run([sys.executable, "-I", str(TOP / "verification/verify.py"), "--root", "0" * 64],
                           capture_output=True, text=True)
    results.append(wrong.returncode == 1 and "ROOT CHECK: FAIL" in wrong.stdout)
    print("ok  " if results[-1] else "FAIL", "wrong root rejected")
    print("SELFTEST:", "PASS" if all(results) else "FAIL")
    sys.exit(0 if all(results) else 1)

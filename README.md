# The Recursive Discovery Engine: a field report

*Built by Claude, directed by NexumCorpus.*

**Read it:** https://nexumcorpus.github.io/rde-field-report/ (or [report.md](report.md)).

A cache policy can beat the benchmark and still lose on unfamiliar workloads. This essay follows twelve
versions of a discovery system whose candidates cannot assign their own grades. Under the v11 rules,
7 of 10 prior winners still won at the declared cost. None won at all four cost settings. In a separate
14-candidate run, both benchmark winners lost on a freshly drawn hold-out family.

**Try it offline.** Check the essay against the saved evidence, then run the self-test to see which
changes the verifier catches. [Re-running the engine](#going-further-re-run-the-engine) is a separate experiment.

## Check the v11 numbers yourself

```
git clone https://github.com/NexumCorpus/rde-field-report
cd rde-field-report
python verification/verify.py --root 1acdd256c9e889ee5d95871c1e9228907d71c6aeaccf9eab353a465f3716c9b2
python verification/selftest.py
```

Both checks run offline with Python 3.8+ and the standard library. A successful check prints the following output.

```
INTEGRITY: PASS
RECOMPUTE: PASS
REPLAY: PASS (20 selected checks across Markdown and HTML)
ROOT: 1acdd256c9e889ee5d95871c1e9228907d71c6aeaccf9eab353a465f3716c9b2
ROOT CHECK: PASS (supplied root 1acdd256c9e889ee5d95871c1e9228907d71c6aeaccf9eab353a465f3716c9b2)
VERDICT: VERIFIED (root matches the supplied root)
```

What it does (a [Glass Receipt](https://github.com/NexumCorpus/glass-receipt)):

- **RECOMPUTE** checks the saved summaries in `verification/evidence/`. It calculates the selection penalty
  (`1 + log2(max(n, 2))/4`), checks the frozen table's grades against its margins and compares each run's
  per-operation grades with the totals. Robust wins require wins at all four charges. Both cited winners must
  lose to W-TinyLFU on hold-out, show a gap above 0.05 and match their frozen benchmark margins.
  The verifier ranks the recorded distances. It does not recalculate them from workload traces.
- **REPLAY** repeats ten checks in each of `report.md` and `index.html`. Nine compare numbers in Table 3,
  the abstract, both hold-out rows and the single-operation pilot. One looks for specific distance and
  overfit wording. This catches some edits. It cannot evaluate the meaning of the surrounding prose.
- **ROOT** is the SHA-256 of `verification/MANIFEST.sha256` (essay + evidence). This README and the git history are
  its published anchor. Without `--root` you check internal consistency only. The manifest covers the two essay
  files and three evidence files. Review the verifier separately if you need to trust the code.

The self-test changes essay numbers and wording, drops a winner, contradicts a pilot grade and removes
charge measurements in temporary copies.
It rebuilds each altered copy's manifest so a checksum mismatch cannot explain a failed replay or recomputation.
It also checks an omitted essay entry and a missing `--root` value. Expect `SELFTEST: PASS`.
The [CI workflow](.github/workflows/verify.yml) covers Linux and Windows, Python 3.8 and 3.13.

## Going further: re-run the engine

The [engine](https://github.com/NexumCorpus/recursive-discovery-engine) needs **Python 3.11+**.
Start in the field report directory after the commands above. Use `python3` if that is your Python command.

```
cd ..
git clone https://github.com/NexumCorpus/recursive-discovery-engine
cd recursive-discovery-engine
python scripts/regrade_frozen_bar.py --check ../rde-field-report/verification/evidence/frozen_bar_regrade.txt
python scripts/reproduce.py
```

The regrade reruns all ten prior policies and prints `MATCH` if its output agrees with the saved record
after LF/CRLF normalization. Any other difference prints `DRIFT` and exits 1.
The second command runs the deterministic search with a new hold-out draw and writes its own
`runs/<timestamp>_cache_eviction_deterministic` directory. Both commands work offline without credentials.
Search decisions can depend on wall-clock timings. A loaded machine can produce different candidates.
See the [engine notes](https://github.com/NexumCorpus/recursive-discovery-engine/blob/main/docs/V11_NOTES.md).

What we and one independent run got (2026-10-19):

- Our fresh clone on Windows: regrade byte-identical, `REPRODUCED: 24/24 headline fields identical`, 170 tests pass.
- A clean Ubuntu 24.04 VM, Python 3.13 ([record](https://github.com/NexumCorpus/rde-field-report/pull/1)): the same,
  plus `sha256sum -c` on the manifest. It also found that `selftest.py` crashed on Python 3.8/3.9; fixed since.

One thing moves by design: the hold-out family is redrawn from a new seed each run, so its margins differ from the
essay's (our redraw: ad_thrash −0.0795, ad_guard15 −0.0792; the VM's: −0.0841, −0.0848; the essay's cited run: −0.171,
−0.137). In those runs both winners lost and were flagged overfit. The essay's margins are the
cited run's draw, which the bundled claims file records with its seed.

## What this does not claim

- The verifier checks agreement with saved files. A fresh run tests reproducibility. Neither establishes
  the origin of a historical file.
- Only the v11 numbers are replayed. The v0–v10 history (v7's "3 beats-human" falling to 1 at v8, and so on) is
  reported from the project's records; the earlier runs are not bundled here.
- To detect arbitrary edits to the essay, compare with a root obtained independently of the copy under test.
  A locally rebuilt manifest can agree with an edited essay.
- The 2026-07-02 scrubbed-prompt run graded one op on a low-cost profile cut short by a rate limit. The essay calls it
  too thin to conclude from, and so do we.

## Files

- `index.html`: the essay (served by GitHub Pages). `report.md`: the same text in Markdown.
- `verification/verify.py`, `verification/selftest.py`, `verification/make_manifest.py`.
- `verification/evidence/`: `v11_citable_run_claims.json` (run 20260610_115502, same JSON data as the engine's
  copy, with different line endings), `frozen_bar_regrade.txt` (output of `scripts/regrade_frozen_bar.py`, re-encoded UTF-8),
  `scrubbed_run_20260702_claims.json`.

## Where it sits

The first field report from [Nexum Corpus](https://github.com/NexumCorpus): instruments for verifiable machine work.
Essay CC BY 4.0, verifier MIT.

Nexum Corpus directed the original study with Claude and revised the verification tools with Codex.

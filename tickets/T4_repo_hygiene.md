# T4 — Repo hygiene and archive documentation
**Priority: P2**

## Context
Code was reorganised on 2026-08-25 into `research/`, `specs/`, `tickets/`, `archive/`.
The archive currently has no README, so a future reader cannot tell whether a file is
"rejected because it does not work" or "rejected because it was superseded".

## What to build
1. **`archive/README.md`** listing every archived file with (a) one line on what it tested,
   (b) the verdict, (c) a pointer to the `journal.md` entry with the numbers.
   Source of truth: `research/FINDINGS.md` §4.
2. **`archive/rejected_hypotheses/README.md`** — make explicit that these are retained ONLY for
   reproducibility of the findings and must never be imported by live code.
3. **CLAUDE.md §0PRE** — verify it matches `research/FINDINGS.md`. It currently references
   `momentum_monthly.py` but predates the funding-carry finding; add E1 with its blocker status.
4. **Dead-config sweep** — `config.py` still contains constants for disproven intraday strategies
   (ORB ranges, VWAP-revert params, options-selling thresholds). Mark each clearly as belonging
   to a deprecated strategy, or remove. Do NOT remove anything imported by live code —
   check first with a repo-wide grep.

## Acceptance criteria
- [ ] Both archive READMEs exist and cover every archived file
- [ ] `python -c "import momentum_monthly, morning_run, config"` still succeeds
- [ ] All live modules still import (there are 19; see the check in `research/FINDINGS.md`)
- [ ] No live module imports from `archive/`
- [ ] CLAUDE.md §0PRE lists BOTH edges with accurate status

## Do NOT
- Do not delete anything from `archive/`. It is the reproducibility record.

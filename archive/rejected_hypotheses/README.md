# Rejected hypotheses — REPRODUCIBILITY RECORD ONLY

Every file here tests something that **does not work**. They are kept so the numbers in
`research/FINDINGS.md` can be re-derived rather than taken on trust.

**Rules:**
1. **Never import from here in live code.** Nothing in the working tree does, and a check for
   that is part of ticket T4's acceptance criteria.
2. **Do not "fix" these to make them pass.** A negative result is the result. Tuning until
   something passes is exactly how this project produced a fake 71% win rate.
3. If you revisit a hypothesis, do it with **new data or a new mechanism**, not new parameters.

See `../README.md` for the verdict on each file, and `research/FINDINGS.md` §4 for the numbers.

# Constitution

**Status:** proposed. It takes effect when the project owner confirms it.

These rules apply to changes to Charter itself. A person has to agree before one is changed.

1. **Say only what was seen.** A check that did not run is never reported as passed, and a gap is never written up as a guarantee.
2. **Work cannot loosen its own checks.** A change that alters both code and the tests judging it needs a person to review the test changes first.
3. **Ask when intent is missing.** Do not fill it in.
4. **Keep permissions separate.** One permission never implies another, and release is off by default.
5. **Charter decides, people act.** Its commands do not start agents, open pull requests, publish or release.
6. **Keep it public-safe.** Examples and tests use made-up data only.

Rules 1 to 4 are partly backed by the tests in `.spec/spec.json`. Rules 5 and 6 have no complete automated check and depend on review.

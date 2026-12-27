# Record: shared contracts and work in stages

Made in stages, and judged by the version of Charter that was already public, commit `80f3a51`.

| Stage | Commit | Result |
| --- | --- | --- |
| Raise the spec by 2 guarantees | `9ed9cc3` | [Recorded](records/4-ratchet.json), with no exceptions |
| Do the work | `1dffc99` | [Accepted](records/4-receipt-accepted.json), 31 of 31 |

Use on a real project showed both needs. The search for leaked source refused database tables that the project published on purpose, because its source held the same text. Work with several stages needed its dependencies tracked by hand.

An earlier local version of these two commits was also accepted. Removing its guards one at a time showed that two did nothing and three had no test. The two were deleted, the three were given tests, and the commits were redone before anything was published.

## What was not shown

- **Independence.** The same agent wrote the spec, tests and code, under one account. The receipt is unsigned and came from local mode.
- **Use on a real graph.** The tests use a made-up repository with four stages, one merge and generated keys.
- **That a declared contract holds no logic.** Charter limits it to table and index definitions. Whether a rule inside one belongs to the data is for a person to judge.

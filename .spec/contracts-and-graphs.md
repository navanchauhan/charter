# Record: shared contracts and work in stages

Made in stages, and judged by the version of Charter that was already public, commit `80f3a51`.

| Stage | Commit | Result |
| --- | --- | --- |
| Raise the spec by 2 guarantees | `9ed9cc3` | [Recorded](records/4-ratchet.json), with no exceptions |
| Do the work | `1dffc99` | [Accepted](records/4-receipt-accepted.json), 31 of 31 |

Use on a real project showed both needs. The search for leaked source refused database tables that the project published on purpose, because its source held the same text. Work with several stages needed its dependencies tracked by hand.

An earlier local version of these two commits was also accepted. Removing its guards one at a time showed that two did nothing and three had no test. The two were deleted, the three were given tests, and the commits were redone before anything was published.

## Second change: signing needs isolation

A trial on a real project, and a test made for it, found two faults before this branch was merged. A schema that turns foreign keys on could not be declared. Worse, work judged in local mode could read the key that signed its own receipt.

| Stage | Commit | Result |
| --- | --- | --- |
| Raise the spec by 1 guarantee | `0e4b7fc` | [Recorded](records/5-ratchet.json), with five exceptions |
| Do the work | `78572c5` | [Accepted](records/5-receipt-accepted.json), 32 of 32 |

Commit `80f3a51` judged this too. The exceptions were approved by a delegate of the owner. Existing tests had signed in local mode, which is now refused, so they sign in the sandbox instead. One description and its tests were extended for the foreign keys line. No test was removed.

Removing or weakening guards one at a time was noticed by the tests in 46 of 47 cases. In the other, one of two checks on settings was loosened and the second still refused everything that it should.

## What was not shown

- **Independence.** The same agent wrote the spec, tests and code, under one account. The receipts are unsigned and came from local mode.
- **Use on a real graph.** The tests use a made-up repository with four stages, one merge and generated keys.
- **That a declared contract holds no logic.** Charter limits it to table and index definitions. Whether a rule inside one belongs to the data is for a person to judge.
- **That a key is out of reach.** Charter refuses to use one in local mode. It cannot tell whether someone or something else can read it.

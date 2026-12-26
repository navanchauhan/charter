# Contract, v0

Every document is a JSON object whose `charter` field names its format.
Missing, unknown and duplicate fields are errors.
A digest is `sha256:` followed by the SHA-256 of the file's exact bytes, so `shasum -a 256 order.json` can confirm it.

v0 may change without notice.

## Spec: `charter/spec/v0`

Written by a person, or with their agreement.

| Field | Meaning |
| --- | --- |
| `id` | Short name for the work |
| `intent` | What should be true, and for whom |
| `behaviors` | List of `id`, `observable` (what an outsider would see) and `check` (the id of the check that shows it) |
| `checks` | List of `id`, `argv`, `files` (every file that does the judging) and `timeout_s` |
| `open_questions` | Questions only a person can answer |

An empty intent, observable or check, or any open question, stops the work. `lint` and `order` print the questions and exit with 3.

`argv` runs without a shell, from the root of the tree.
Exit code 0 means passed, 77 means skipped, and anything else means failed.

## Order: `charter/order/v0`

Written by `charter order`. It contains the whole `spec`, plus:

| Field | Meaning |
| --- | --- |
| `permissions` | `edit` paths, `run` check ids, and `release` (`off` or `explicit`) |
| `base` | Mode and digest of every file in the starting tree |
| `baseline` | Result of each check on the starting tree |

An order is refused when:

- a check has no permission to run
- the edit scope includes a file that does the judging
- a check gives no pass or fail on the starting tree
- every check already passes there

## Claim: `charter/claim/v0`

Written by whoever did the work: the `order` digest, a `result` of `done` or `no_change`, and `changed_paths`.
The claim is compared with the files. It is never used as evidence that the work is right.

## Receipt: `charter/receipt/v0`

Written by `charter check`. It records the order digest, the claim's result, digests of both trees, the changed files, any violations and one status per check.

| Check status | Meaning |
| --- | --- |
| `passed`, `failed` | It ran and gave a result |
| `skipped` | It did not run, or it said that it skipped |
| `unavailable` | It could not be started |
| `timed_out` | It gave no result in time |

| Verdict | Meaning | Exit code |
| --- | --- | --- |
| `accepted` | No violations, and every check passed | 0 |
| `rejected` | A violation, or a failed check | 1 |
| `incomplete` | Nothing failed, but at least one check gave no result | 4 |
| `no_change` | The claim said nothing changed, and nothing did | 5 |

These are violations:

- a changed file outside the edit scope, including any check file
- a claim for another order
- a claim of `done` with no change, or of `no_change` with one
- claimed paths that differ from the real ones

Checks do not run once a violation is found. They are recorded as skipped.

No receipt is written if the order digest or base tree does not match (exit code 1), or if a document is malformed (exit code 2).

`.git` and `__pycache__` are not compared, and are not copied to where checks run. A receipt lists any found in the candidate under `ignored`.
Symlinks and special files are not supported.

Receipts leave out check output, because it can contain private data. Output from checks that did not pass goes to stderr.

## Authorization: `charter/authorization/v0`

Written by a person after reading a receipt.

```json
{
  "charter": "charter/authorization/v0",
  "action": "release",
  "receipt": "sha256:...",
  "authorized_by": "name of the person"
}
```

## Gate

`charter gate review` needs an accepted receipt for the order.
`charter gate release` also needs `release` set to `explicit` in the order, and an authorization naming that exact receipt.
Both exit with 0 if permitted and 1 if not.

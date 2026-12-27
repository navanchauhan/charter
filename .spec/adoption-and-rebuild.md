# Record: adoption and rebuilding

The first change to Charter made in stages and under orders. The spec was raised first, in its own commit, and the work followed.
The orders and receipts came from the previous version of Charter, commit `5da4362`, so the new code did not judge itself. The ratchet records came from the new version.

| Stage | Commit | Result |
| --- | --- | --- |
| Raise the spec by 14 guarantees | `e58ef63` | [Recorded](records/1-ratchet.json), with 3 exceptions |
| Do the work | `ba7c026` | [Rejected](records/1-receipt-rejected.json): one check failed |
| Fix it | `3c3e7e8` | [Accepted](records/1-receipt-accepted.json), 26 of 26 |
| Raise the spec by 1 guarantee | `97ebc97` | [Recorded](records/2-ratchet.json), with no exceptions |
| Do the work | `b0029bb` | [Accepted](records/2-receipt-accepted.json), 27 of 27 |

Receipts hold no dates, so the same commands on the same commits should give the same files.

## What the process caught

- Socket fixtures failed when the temporary folder had a long path. The author's own test runs had passed. The rejection above is that failure.
- A tool that the sandbox could not read was reported as failing work. That led to the second stage.
- An early draft allowed fixtures to use local TCP. A test showed that other machines could reach such a fixture, so it was left out.

## Exceptions

The first stage touched three existing guarantees. The owner has not reviewed these yet.

- `check:permissions` lost two tests. They expected an unsigned release to be permitted, which is now refused. Stricter versions are in `trusted-release`.
- `tests/test_charter.py` changed because `gate` now requires `--candidate`, and receipts describe isolation differently. This breaks existing uses of `gate`.
- `.spec/verify.py` changed so that it can run tests from several files.

## What was not shown

- **Independence.** One agent wrote the spec, tests, code and this record, and ran everything under one account. These receipts are unsigned and came from local mode. They are a rehearsal, not a trusted result.
- **That every new check first failed for the right reason.** Most failed at the start because the commands did not exist yet. Each guard was also taken out in turn, in 48 throwaway copies, and the tests caught every case. `portable-requirements` passed from the start, because the templates arrived with the spec.
- **Use on a real project.** Only made-up projects were used here.

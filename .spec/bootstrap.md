# Bootstrap record

This is a written record, not a Charter receipt. No receipt exists for v0, and none has been made up.

## Why there is an exception

v0 was written first, at commit `c92934c`. Its intent and spec were written afterwards, from the README, the contract and the code.
Charter cannot approve that after the fact: it refuses to issue an order when every check already passes.
Trying it with this spec gives exactly that refusal.

## What was shown

- Every guarantee in `spec.json` holds on the v0 source, which this change does not touch.
- The tests can fail. `tests/test_spec.py` removes the edit-scope guard from a copy of Charter and issues a real order to repair it:

| Work submitted | Result |
| --- | --- |
| The guard put back | Accepted |
| Code that exits early and reports success | Rejected: the check failed |
| The tests emptied instead | Rejected: a check file changed, so the checks did not run |

## What was not shown

- **Independence.** The same agent wrote the code, the tests, this spec and this record, and ran them on one machine. The three cases above show how Charter behaves. They are not an independent review.
- **That the spec is what the owner wants.** It describes what v0 does. The owner still has to confirm the intent and constitution.
- **That each guarantee once failed.** Only the edit-scope guarantee goes through a full order here, on a copy broken on purpose.

## What this change altered in the tests

- They now run Charter as a separate program. Before, they loaded it into their own process, where code that exits early could have made them pass.
- Six tests were added for statements in the contract that had none.

## When the exception ends

It covers v0 only, up to commit `5da4362`. From there, a change in behavior starts with a spec change and a failing check.

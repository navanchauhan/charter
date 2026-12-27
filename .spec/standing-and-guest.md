# Record: standing requirements and the separate guest

Made in stages, and judged by the version of Charter that was already public, commit `aac3de3`.

| Stage | Commit | Result |
| --- | --- | --- |
| Raise the spec by 2 guarantees | `a9b674c` | [Recorded](records/3-ratchet.json), with no exceptions |
| Do the work | `70d7ac2` | [Accepted](records/3-receipt-accepted.json), 29 of 29 |

A first attempt was rejected and its commits were redone before anything was published. It had put a guide in `templates/`, which broke the existing `portable-requirements` guarantee. The guide moved. The guarantee did not change.

Testing also found that the guest first left its root folder writable by the program being judged. That is fixed, and is now part of the probe before each use.

## What was not shown

- **Independence.** The same agent wrote the spec, tests and code, under one account. The receipt is unsigned and came from local mode.
- **That the standing requirements are complete, or are the right ones.** The lint only searches for likely project details. The owner has not confirmed the text.
- **The guest on any other machine or kernel.** It ran on one Apple silicon Mac, with one kernel that was already installed.

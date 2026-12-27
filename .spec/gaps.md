# Gaps

v0 does **not** guarantee any of these. No check covers them, and nothing should be described as if one did.
An item moves to `spec.json` only once a check for it has failed and then passed.

## Wanted

| Gap | Today | What would close it |
| --- | --- | --- |
| Separate trust boundary | Charter runs wherever it is started. It cannot tell whether the agent can also write the order, digest or receipts. | Checks run by an account or machine that the agent cannot write to |
| Signed receipts and authorizations | They are plain JSON. Anyone who can write the file can forge one, and `authorized_by` is unverified text. | Signatures checked by the gate, from known keys |
| Contained checks | Checks can use the network and read any file the user can. | An operating-system sandbox, container or virtual machine |
| Sending orders to agents | A person hands over the order and collects the claim. | A design for dispatch that keeps the permissions separate |
| Automated checks on each change | Tests run only when someone runs them. | CI that contributors cannot loosen in the same change |

## Limits of the current checks

- Passing tests show that the tested cases work, not that every case does.
- Nothing tests that Charter has no external effects. That comes from reading the code.
- Tests have been run on macOS only. Linux is expected to work. Windows is not supported.
- `verify.py` turns a skipped test into exit code 77. Charter cannot do that for other people's test runners.

# Gaps

v0 does **not** guarantee any of these. No check covers them, and nothing should be described as if one did.
An item moves to `spec.json` only once a check for it has failed and then passed.

## Wanted

| Gap | Today | What would close it |
| --- | --- | --- |
| Separate trust boundary | Charter runs wherever it is started. It cannot tell whether the agent can also reach the signing key, order digest or signers file. | Checks run by an account or machine that the agent cannot write to |
| Sandbox on Linux | Sandbox mode is refused there, so release is never permitted. | A Linux sandbox that passes the same probe |
| Limits on checks | In sandbox mode only time is limited, not CPU, memory or disk. Code that starts its own session can outlive its check, still inside the sandbox. | Using `vm` mode, once it is trusted |
| Hiding checks from the work they judge | In local and sandbox mode, a program runs next to the checks and could read them. In `vm` mode it cannot, if the check starts it with `$CHARTER_RUN`. | Making that the only way to start a program |
| Trusting `vm` mode | It is demonstrated, but not accepted for release. The guest has no software of its own, QEMU is not confined, and it has run on one machine. | A guest image with common tools, a confined QEMU, and use on other machines |
| Local TCP fixtures | Refused in sandbox mode. A listener on every interface could be reached from other machines, and the sandbox cannot filter that. Unix sockets work, and TCP works in `vm` mode. | Nothing more is planned for the sandbox |
| Pinned toolchains | The path of an `--allow-read` folder is recorded, but not its content. System tools are not pinned either. | Digests for toolchain folders |
| Checking a whole chain of ratchets | Each order can require the ratchet stage before it. `charter graph` checks the receipts of a whole graph, but not its commits or ratchet records. | A command that follows the commits from stage to stage |
| Shared contracts with settings | A schema file that starts with `PRAGMA foreign_keys = ON` cannot be declared, though this is common. | A decision on whether to allow that one setting |
| Growing an oracle between stages of a graph | Every stage must use the same oracle as the stages it needs. | Pinning each oracle file, so that additions can be told from changes |
| Symlinks and submodules | Trees that contain them are refused. | Rules for following them safely |
| Sending orders to agents | A person hands over the order and collects the claim. | A design for dispatch that keeps the permissions separate |
| Automated checks on each change | Tests run only when someone runs them. | CI that contributors cannot loosen in the same change |

## Limits of the current checks

- Passing tests show that the tested cases work, not that every case does.
- Nothing tests that Charter has no external effects. That comes from reading the code.
- Tests have been run on macOS only, on Python 3.11 and 3.15. Linux is expected to work. Windows is not supported.
- The lint for standing requirements finds likely project details by pattern. It misses names at the start of a sentence, and cannot judge meaning.
- The sandbox probe tries six actions. Passing it does not prove that nothing else gets through.
- The rebuild example is small, and has a text interface only. Rebuilding a graphical program has not been tried.
- The search for leaked source finds copied text only.
- Shared contracts cover SQLite table and index definitions only. SQLite allows almost any words as a column's type, so a person still has to read what is declared.
- `verify.py` turns a skipped test into exit code 77. Charter cannot do that for other people's test runners.

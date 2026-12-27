# Adopting an existing project

The project keeps its own files, words and test commands. Charter needs one extra document: a spec that points to them.
Nothing here starts an agent, opens a pull request or deploys.

`TREE` is a folder, or `REPOSITORY@COMMIT` with the full commit id. Use commits for anything that matters.
Keep every document and key outside the project's working folder.

## 1. See what is there

```sh
charter discover TREE --id my-project --draft spec.json
```

This prints an inventory and writes a draft spec. It guesses from file names and runs nothing.
Files under `unsupported` (symlinks, submodules) have to be dealt with first: `adopt`, `order` and `check` refuse trees that contain them.

## 2. Answer the questions

`charter lint spec.json` prints what is still missing. For each behavior the project already promises, add:

- `observable`: what an outsider would see
- a check whose `argv` is the project's existing command
- `files`: every file that decides the result, including the intent or spec document that it enforces

Take the promise from the project's intent, not from its code. If they disagree, that is a question for a person.

The [templates](templates.md) are a starting point for what to ask. They hold no project details; the answers go in the project's own copy.

### If a command does not fit

A check is any command that runs from the root of the tree and exits with 0 for passed, 77 for skipped, or another code for failed. A small wrapper script is enough to adapt a test runner. The wrapper should:

- exit with 77 if any test was skipped
- exit with a failure if no tests ran
- write only to `$TMPDIR` or `$HOME`, because the project's files are read-only in the sandbox
- connect to fixtures through Unix sockets in `$TMPDIR`, because local TCP is not supported in the sandbox. If a fixture needs TCP, see [vm mode](trusted-verifier.md)

### If the project has to be built

Describe the build once, and let the checks use what it produces:

```json
{"charter": "charter/build/v0", "argv": ["sh", "build.sh"], "timeout_s": 600}
```

The build writes to `$CHARTER_OUT`, and checks find the result in `{build}`. Pass the file with `--build`.
It has no network. Give it a read-only package cache or toolchain with `--allow-read FOLDER`.

Sandboxed builds and checks see only the folders on `PATH` that they may read: system folders, common tool folders and anything you allow. A tool installed under the home folder counts as unavailable until its own folder is allowed.

### If the checks should live elsewhere

Keep them in their own folder or repository and pass it with `--oracle TREE`. Checks refer to it as `{oracle}`:

```json
{"id": "answers", "argv": ["python3", "{oracle}/judge.py", "{build}/server"], "files": [], "timeout_s": 60}
```

This suits checks that run a finished program or call its API. The work can never contain or change them.

## 3. Record what holds today

```sh
charter adopt spec.json --tree TREE --run CHECK --isolation sandbox --key verifier-key --out adoption.json
```

| Verdict | Meaning | Exit code |
| --- | --- | --- |
| `holds` | Every check passed | 0 |
| `does_not_hold` | A check failed | 1 |
| `incomplete` | Nothing failed, but a check gave no result or had no permission to run | 4 |

This record is not a receipt and accepts no work. A promise with no check belongs in the project's list of gaps.

## 4. Raise the bar one step at a time

Each step has two stages, in separate commits:

1. **Raise the spec.** Add a behavior and a check that fails. Change nothing else.
2. **Do the work.** Change only what the order allows.

Existing checks stay in the same spec, so the order also protects what already holds.

```sh
charter ratchet old-spec.json spec.json --from REPOSITORY@BEFORE --to REPOSITORY@BASE --scope 'tests/**' --out ratchet.json
charter order spec.json --base REPOSITORY@BASE --after ratchet.json --edit 'src/**' --run CHECK --isolation sandbox --out order.json
charter check order.json --digest DIGEST --base REPOSITORY@BASE --candidate REPOSITORY@COMMIT \
  --claim claim.json --isolation sandbox --key verifier-key --receipt receipt.json
charter gate review order.json receipt.json --digest DIGEST --candidate REPOSITORY@COMMIT --signers signers
```

To replay existing history, repeat both stages for each step, starting each one at the commit where the last was accepted.
If an old commit mixes spec and work, the first stage is refused. Split it, or record that step as a gap. Do not loosen the spec to make it pass.

`charter replay` takes the same arguments as `check`, and requires the recorded receipt to come out again.

## When a result can be trusted

A signed receipt from sandbox mode shows that whoever holds the key ran these checks on this commit, and that the work could not interfere while they ran.
It does not show who could reach the key. For that, all of these must be true:

- The agent works under another account or on another machine.
- It cannot read the signing key, or write to the order, its digest, the receipts or the signers file.
- `charter probe` succeeds where the checks run.
- The key that signs receipts does not also sign release authorizations.

Until then, call it a rehearsal and not a trusted pilot. [trusted-verifier.md](trusted-verifier.md) describes a setup that would meet all four.

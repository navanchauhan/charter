# Contract, v0

Every document is a JSON object whose `charter` field names its format.
Missing, unknown and duplicate fields are errors. Two fields may be left out: `graph` in an order, and `shared_contracts` in a rebuilding plan.
A digest is `sha256:` followed by the SHA-256 of the file's exact bytes, so `shasum -a 256 order.json` can confirm it.

v0 may change without notice.

## Spec: `charter/spec/v0`

Written by a person, or with their agreement.

| Field | Meaning |
| --- | --- |
| `id` | Short name for the work |
| `intent` | What should be true, and for whom |
| `behaviors` | List of `id`, `observable` (what an outsider would see) and `check` (the id of the check that shows it) |
| `checks` | List of `id`, `argv`, `files` (every file that does the judging; may be empty if the check uses an oracle) and `timeout_s` |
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
| `base_commit` | Commit it was read from, or empty for a folder |
| `baseline` | Result of each check on the starting tree |
| `oracle` | Commit and digest of the [oracle](#oracle), or empty |
| `build` | The whole [build step](#build-step-charterbuildv0), or empty |
| `ratchet` | Digest of the [ratchet record](#ratchet-charterratchetv0) it follows, or empty |
| `graph` | Only for a [stage of a graph](graph.md): the stage, and the evidence it builds on |

An order is refused when:

- a check has no permission to run
- the edit scope includes a file that does the judging
- a check gives no pass or fail on the starting tree
- every check already passes there

## Claim: `charter/claim/v0`

Written by whoever did the work: the `order` digest, a `result` of `done` or `no_change`, and `changed_paths`.
The claim is compared with the files. It is never used as evidence that the work is right.

## Receipt: `charter/receipt/v0`

Written by `charter check`. It records the order digest, the claim's digest and result, the commits and digests of both trees, the changed files, any violations, one status per check, the oracle, the build result and the isolation used.
It holds no dates, so judging the same inputs again gives the same bytes. `charter replay` requires that.

| Check status | Meaning |
| --- | --- |
| `passed`, `failed` | It ran and gave a result |
| `skipped` | It did not run, or it said that it skipped |
| `unavailable` | It could not be started, or exited with 126 or 127, the shell's codes for that |
| `timed_out` | It gave no result in time |

| Verdict | Meaning | Exit code |
| --- | --- | --- |
| `accepted` | No violations, and every check passed | 0 |
| `rejected` | A violation, a failed build or a failed check | 1 |
| `incomplete` | Nothing failed, but at least one check gave no result | 4 |
| `no_change` | The claim said nothing changed, and nothing did | 5 |

These are violations:

- a changed file outside the edit scope, including any check file
- a claim for another order
- a claim of `done` with no change, or of `no_change` with one
- claimed paths that differ from the real ones
- for a stage of a graph, a commit that does not have the base commit in its history

Checks do not run once a violation is found. They are recorded as skipped.

No receipt is written if the order digest, base tree, base commit or oracle does not match (exit code 1), or if a document is malformed (exit code 2).

`.git` and `__pycache__` are not compared, and are not copied to where checks run. A receipt lists any found in the candidate under `ignored`.
Symlinks, submodules and special files are not supported.

Receipts leave out check output, because it can contain private data. Output from checks that did not pass goes to stderr.

## Trees and commits

A tree is a folder, or `REPOSITORY@COMMIT` with the full commit id. A commit is read straight from the repository's objects, so uncommitted files, replacement objects and user settings have no effect.

## Isolation

| Mode | What it does |
| --- | --- |
| `local` (default) | A fresh copy for each check and a reduced environment. Nothing is enforced, so this is for unsigned rehearsals. |
| `sandbox` | The operating system also makes the copy read-only, blocks the network, and hides files outside system and tool folders. Only `HOME` and `TMPDIR` are writable, and fixtures may use Unix sockets inside them. |
| `vm` | Each check runs in a new virtual machine with no network except its own local TCP. Builds use the sandbox. See [trusted-verifier.md](trusted-verifier.md). |

Before using the sandbox, Charter tries forbidden actions with and without it, and refuses to continue unless they work without it and fail with it. `charter probe` shows the result.
Local TCP is not supported in sandbox mode, not even between a check and its own fixture. The sandbox cannot stop a program that listens on every interface from being reached by other machines. Use a Unix socket in `$TMPDIR`. A fixture that needs TCP needs `vm` mode.

Sandbox mode needs macOS. `--allow-read` adds a folder that checks may read, and is recorded in the receipt.

## Oracle

An oracle is a tree of checks kept outside the project, given with `--oracle TREE`. In a check's `argv`, `{oracle}` stands for its folder.
The order pins its content. `check` refuses a different one, and needs `--oracle` again because the order holds only the digest.
The work cannot include or edit an oracle. While it runs, it could still read one.

## Build step: `charter/build/v0`

```json
{"charter": "charter/build/v0", "argv": ["sh", "build.sh"], "timeout_s": 600}
```

Given to `order` or `adopt` with `--build`. It runs once per tree, in its own copy of the project, with the same isolation as the checks. Whatever it writes to `$CHARTER_OUT` becomes a read-only folder that checks refer to as `{build}`. Everything else it writes is thrown away.

The receipt records the digest of those files as `artifact`. If the build fails, the checks are `unavailable` and the work is rejected. At the start of an order, a failed build means that the baseline is unknown, so no order is issued.

Builds are offline in sandbox mode. Dependencies must be in the project, or in a cache folder given with `--allow-read`. That folder is read-only, and its path is recorded but its content is not. Paths that expose the home folder or the signing key are refused.
`charter replay` needs a build that gives the same bytes each time.

## Ratchet: `charter/ratchet/v0`

Written by `charter ratchet OLD NEW --from TREE --to TREE --scope PATH`. It records a stage that changes only the spec and checks. It is refused if:

- anything outside `--scope` changed
- it adds no behavior
- an existing intent, behavior, check, check file or oracle file was changed or removed

A person can allow one of those last changes with `--exception NAME=REASON`, using the name from the refusal. The record keeps the reason.
If the old spec uses an oracle, also give `--from-oracle` and `--to-oracle`.

`charter order --after RECORD` requires the order to start from exactly the tree, spec and oracle that the stage ended with.

## Signatures

`check`, `adopt` and `ratchet` accept `--key`, and write a signature next to the document, with `.sig` added to its name. Signatures are made and verified by OpenSSH's `ssh-keygen -Y`, with the document's format as the namespace: `charter-receipt-v0`, `charter-adoption-v0`, `charter-ratchet-v0` or `charter-authorization-v0`.

`--signers` takes an OpenSSH allowed-signers file. List each key once, and limit it to what it may sign:

```text
verifier namespaces="charter-receipt-v0,charter-adoption-v0" ssh-ed25519 AAAA...
owner namespaces="charter-authorization-v0" ssh-ed25519 AAAA...
```

### Signing needs isolation

`check` and `adopt` refuse `--key` in local mode, before anything runs. There, the work being judged could read the key and sign whatever it liked.
A signed receipt from local mode opens no gate that is given `--signers`, and counts for no stage of a [graph](graph.md), even if someone signs it by hand.

This changed after the first versions of v0. If you used `--key` without `--isolation`:

- Add `--isolation sandbox` or `--isolation vm`, or leave out `--key` for a rehearsal.
- Judge the work again if you need a signed receipt. An older one from local mode is refused.
- Replace a key that was used in local mode if you do not trust everything that was judged with it.
- Where no isolation is available, such as on Linux, nothing can be signed. Judge the work on a machine that has it.

Charter only controls the key that it is given. An unsigned local run can still read a key that is left where this user can read it, and sandbox mode does not stop anything outside the sandbox from doing so. Keep the key under another account or on another machine.

## Authorization: `charter/authorization/v0`

Written by `charter authorize`, run by a person after reading a receipt. It is always signed.

```json
{
  "charter": "charter/authorization/v0",
  "action": "release",
  "receipt": "sha256:...",
  "authorized_by": "name of the signer"
}
```

## Gate

`charter gate review` needs an accepted receipt for the order and for the exact `--candidate` given. With `--signers`, the receipt must also be signed by a listed key, and come from sandbox or `vm` mode.

`charter gate release` also needs all of these:

- `release` set to `explicit` in the order
- `--signers`, and a receipt signed by a listed key
- a receipt from sandbox mode, for exact commits, and the same for every stage underneath it in a graph
- an authorization for that receipt, signed by the person it names, who is not the receipt's signer

For a stage of a graph, both also need `--graph`, `--graph-digest`, `--evidence` and `--signers`, and check again everything the stage depends on.

Both exit with 0 if permitted, 1 if not, and 2 if a document is malformed.

## Other documents

`charter/adoption/v0` is described in [adoption.md](adoption.md), `charter/reconstruction/v0` in [rebuild.md](rebuild.md), and `charter/graph/v0` in [graph.md](graph.md).
`charter/inventory/v0` and `charter/package/v0` are output only.

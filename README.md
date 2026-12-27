# Charter

Charter turns a request into a work order that an agent can carry out and someone else can check.

1. A person states an intent, and what an outsider would observe once it holds.
2. Checks show that it does not hold yet.
3. An **order** pins the spec, the checks, the starting files and the permissions.
4. An agent does the work and makes a **claim** about it.
5. Charter compares the result with the order, runs the checks in fresh copies, and writes a **receipt**.

The agent cannot loosen its own checks: a change to them, or to anything else outside the edit scope, is rejected.
If the intent is incomplete, Charter prints the question that needs an answer.
A check that did not run is reported that way, and the work is not accepted.

This is an early v0. It does not start agents, open pull requests or release anything.

## Try it

You need Python 3.11 or later, [uv](https://docs.astral.sh/uv/), and macOS or Linux.
The example is a made-up program that turns page titles into URL segments.
From a clone of this repository:

```sh
charter() { uv run --quiet charter "$@"; }
example=examples/slugify
demo=$(mktemp -d)

# Is the spec complete?
charter lint $example/spec.json

# Pin the order. Only slugify.py may change. Keep the digest away from the agent's workspace.
digest=$(charter order $example/spec.json --base $example/base \
  --edit slugify.py --run lowercase --run separators --out "$demo/order.json")

# Stand in for the agent: change a copy, then claim the work is done.
cp -R $example/base "$demo/work"
cp $example/solution/slugify.py "$demo/work/slugify.py"
cat > "$demo/claim.json" <<EOF
{"charter": "charter/claim/v0", "order": "$digest", "result": "done", "changed_paths": ["slugify.py"]}
EOF

# Judge it, then ask whether it may go to review.
charter check "$demo/order.json" --digest "$digest" --base $example/base \
  --candidate "$demo/work" --claim "$demo/claim.json" --receipt "$demo/receipt.json"
charter gate review "$demo/order.json" "$demo/receipt.json" --digest "$digest"
```

The check prints `accepted` and the receipt's digest. The gate prints `review permitted`.
To see a rejection, edit `$demo/work/checks/observe.py` and run the check again with a new receipt path.

## Permissions

| Permission | Granted by | Default |
| --- | --- | --- |
| Edit | `--edit PATH`, for each path or `DIR/**` | None |
| Run | `--run CHECK`, for each check | None |
| Review | An accepted receipt | Allowed once accepted |
| Release | `--release explicit` on the order, **and** a later authorization naming the exact receipt | Off |

`charter gate` only answers whether a step is permitted. It never performs the step.

## What it does not protect against

- **Hostile code.** Checks run in a temporary copy with a reduced environment, not in a sandbox. They can still use the network and read your files. Use a container or virtual machine for code you do not trust.
- **Weak checks.** Charter proves that the pinned checks passed, not that they were good ones. A check should run the program from outside, as the example does. Code imported into the check's own process can make it pass.
- **Forged documents.** Receipts and authorizations are not signed, and `authorized_by` is not verified. The digest, base tree, receipts and authorizations must be kept where the agent cannot write.
- **Skips inside a test runner.** Charter only sees an exit code. A runner that skips tests and exits with 0 counts as passed, so make it exit with 77 instead.

The document formats, verdicts and exit codes are in [docs/contract.md](docs/contract.md).

## Charter's own spec

Charter describes itself in its own format:

- [.humans/product.md](.humans/product.md) says what it is for. The [constitution](.humans/constitution.md) and [rulings](.humans/rulings.md) sit beside it.
- [.spec/spec.json](.spec/spec.json) lists what v0 guarantees, and names the tests behind each guarantee.
- [.spec/gaps.md](.spec/gaps.md) lists what it does not guarantee.
- [.spec/bootstrap.md](.spec/bootstrap.md) explains why v0 came before its spec, and what that leaves unproven.

```sh
# One line for each guarantee
uv run python .spec/verify.py

# Every test, including those for the spec itself
uv run python -m unittest discover -s tests
```

## License

No license has been chosen. The source is public to read, but no permission to reuse it is granted yet.

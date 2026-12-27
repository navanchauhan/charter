# Work in stages

A graph splits work into stages that depend on each other. A stage gets an order only once everything it needs is accepted, signed and part of the starting commit.
Charter does not start the stages. A person or another tool runs them, and uses the files described here.

> **Signed does not mean independently verified.** `accepted` means that a listed key signed a receipt from isolated checks. Anything that can reach that key can sign receipts for every stage. Charter refuses to use a key in local mode, but it cannot tell who else can read the key, and sandbox mode does not make the verifier independent.

## Graph: `charter/graph/v0`

Written by a person, or with their agreement.

```json
{
  "charter": "charter/graph/v0",
  "id": "storefront",
  "nodes": [
    {"id": "schema", "needs": [], "spec": "sha256:...", "edit": ["db/**"]},
    {"id": "api", "needs": ["schema"], "spec": "sha256:...", "edit": ["server/**"]},
    {"id": "pages", "needs": ["api"], "spec": "", "edit": ["web/**"]}
  ]
}
```

| Field | Meaning |
| --- | --- |
| `id` | Name of the stage: `a-z`, `0-9` and `-` |
| `needs` | Stages that must be accepted first |
| `spec` | Digest of the spec's content, as `charter lint` prints it, or empty if undecided |
| `edit` | The exact edit scope that its order must have |

A stage's spec must keep every behavior and check of the stages it needs, unchanged, and add its own.
Later stages can be decided or changed without affecting earlier ones. Changing a stage means that it, and every stage that needs it, has to be done again.

## Evidence

Evidence is one folder, with a subfolder for each finished stage:

```text
evidence/
  schema/
    order.json          charter/order/v0
    receipt.json        charter/receipt/v0
    receipt.json.sig    signature by a key in the signers file
```

These are the files that `order` and `check --key` write, unchanged. Any tool that produces them can take part. No other state is kept.

## See what can start

```sh
charter graph graph.json --digest GRAPH_DIGEST --evidence evidence --signers signers
```

| State | Meaning |
| --- | --- |
| `accepted` | The evidence is signed, comes from sandbox or `vm` mode, was accepted, and matches the graph |
| `ready` | Everything it needs is accepted |
| `blocked` | Something it needs is not accepted; `reason` says what |
| `undecided` | It has no spec yet |
| `refused` | There is evidence, but it does not hold; `reason` says why |

The result is JSON. For an accepted stage it also gives the digests of its order and receipt, its commit, and the isolation its checks ran in. The exit code is 1 if any stage is refused.

## Do a stage

Start from a commit that contains the accepted work of every stage it needs. If there are several, merge them first.

```sh
charter order api.json --base REPOSITORY@BASE --edit 'server/**' --run CHECK --isolation sandbox \
  --graph graph.json --graph-digest GRAPH_DIGEST --node api --evidence evidence --signers signers --out order.json
charter check order.json --digest DIGEST --base REPOSITORY@BASE --candidate REPOSITORY@COMMIT \
  --claim claim.json --isolation sandbox --key verifier-key --receipt receipt.json
charter gate review order.json receipt.json --digest DIGEST --candidate REPOSITORY@COMMIT \
  --graph graph.json --graph-digest GRAPH_DIGEST --evidence evidence --signers signers
```

No order is issued if:

- a stage it needs has no evidence, or evidence that is unsigned, altered, rejected, from local mode or for another stage
- the spec or edit scope is not the one in the graph
- the starting commit does not have the accepted commit of each needed stage in its history
- a needed stage's behavior, check, check file, oracle or build changed
- a needed stage's checks no longer pass on the starting commit, for example because a merge undid its work

The order pins the evidence it was built on. The gate reads the evidence again, and refuses if any of it is missing or has been replaced. A release also needs every stage underneath to have been checked in sandbox mode.

## What this does not show

- **Who is trusted.** All stages can be signed by one key, and one leaked key undoes the whole graph. The signature covers the order's digest, but orders themselves are not signed. Keep that key, the graph's digest and the signers file away from whoever does the work, as described in [adoption.md](adoption.md#when-a-result-can-be-trusted).
- **That a merge is good.** Only the checks say what must survive it. A merge can still lose something that no check covers.
- **That `charter graph` looked at the repository.** It reads the evidence only. Commit history is checked when an order is issued and when work is checked.

# Rebuilding a project without its source

The aim is that someone who has never seen the source can rebuild a project, in any language, from its intent and spec.
`charter export` prepares two folders:

| Folder | Holds | For |
| --- | --- | --- |
| Package | The files listed as `given`, and `reconstruction.json` | Whoever rebuilds it |
| Judge | The files listed as `given` and `withheld` | Whoever checks the result |

Neither holds the source.

```sh
charter export plan.json spec.json --tree TREE --package package --judge judge
```

## Plan: `charter/reconstruction/v0`

| Field | Meaning |
| --- | --- |
| `given` | Paths the rebuilder may see: intent, behavior, examples |
| `withheld` | Paths only the judge may see: checks and their expected results |
| `reference` | Paths of the current source, used only to look for leaks |
| `interface` | `api`, `data`, `ui` and `errors`, as seen from outside |
| `visual_evidence` | List of `file` (which must be given) and what it `shows` |
| `compatibility`, `migrations`, `non_goals` | What to preserve, carry over and leave out |
| `open_decisions` | What the rebuilder may decide |

Paths are exact, or end in `/**`. An empty list is an unanswered question. If the answer is nothing, say so: `"None: it stores no data."`

The export is refused if:

- a question is unanswered
- a path is in two lists
- a check needs a file that is not exported, or uses neither a withheld file nor an oracle
- an exported file is a copy of a source file, or shares a passage of three or more lines with one, unless it is part of a [shared contract](#shared-contracts)

Files that match no list are left out. Files that are not text are named, because a person has to look at them.

## Shared contracts

Some projects publish the tables of their database and also have the same text in their source. The rebuilder needs those tables, so the overlap is legitimate. Declare it in the plan:

```json
"shared_contracts": [
  {
    "file": "fixtures/schema.sql",
    "digest": "sha256:...",
    "format": "sqlite-ddl",
    "reason": "Existing data files use these tables."
  }
]
```

The field may be left out. Only `CREATE TABLE` and `CREATE INDEX` statements that SQLite accepts qualify, along with the exact line `PRAGMA foreign_keys = ON;`. `sqlite-ddl` is the only format. The export is refused if:

- the file is not in `given`, or its bytes do not match `digest`
- it holds anything else, such as a query, trigger, view, inserted row, transaction or any other setting, or the same setting written differently
- quoted text in it spans lines

Only the definitions themselves may then also appear in the source. Comments in the file are not covered, so a comment copied along with the tables is still refused: take it out of one of the two. Any other passage of source, in any exported file, is refused as before.

Declaring a contract is a decision for whoever owns the project. Charter prints each one, and lists it in `reconstruction.json`, so that a reviewer sees it. Definitions can carry rules, such as a `CHECK`. Read them, and ask whether they belong to the data or to the program.

## Judging a rebuild

The rebuilder supplies an executable at `program/run`, and anything else it needs under `program/`.
The checks run that program and look only at what comes out.

1. Issue an order with the judge folder as the base and `--edit 'program/**'`. Every check fails, because there is no program yet.
2. Copy the judge folder, add the rebuilt `program/`, and check it against that order.
3. Do the same with the original. If it fails, the checks or the spec are wrong.

[examples/lending](../examples/lending) is a made-up program that was rebuilt this way in Perl and JavaScript.

## What this does not show

- **That the spec is complete.** Checks cover the cases someone thought of. When rebuilders have to guess, fix the spec.
- **That nothing leaked.** The search finds copied text. It does not find source that was reworded, encoded or drawn in a picture.
- **That a rebuild does not cheat while it is judged.** It runs next to the withheld checks and could read them, except in [vm mode](trusted-verifier.md) with the checks in an oracle. Read its source before accepting it.

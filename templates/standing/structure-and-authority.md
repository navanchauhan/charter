# Standing requirement: structure and authority

Applies to every project that adopts it. It sets no budgets, limits, structure or owners. Each project supplies those below.

## Objective

Keep the project easy to change by giving each responsibility, fact and decision a clear home.

## Trigger

Start work under this requirement when:

- A change needs edits in places that should not know about each other.
- The same fact or rule is kept in more than a single place.
- Nobody can say which part, or which person, decides something.

## Portable invariants

- Each fact and rule has a single owner. Everything else asks the owner or is derived from it.
- Dependencies follow the direction the project has chosen, and exceptions are written down.
- A part is used through what it promises, not through its internals.
- Moving code does not change what people observe.
- Authority to decide is given by a person, and is never assumed from access.

## Allowed work

Only within the permissions granted for the task:

- Move, merge, split or rename parts inside the granted scope.
- Remove copies once everything uses the owner.
- Add checks that hold a boundary in place.

## Acceptance evidence

- Observable behavior is the same before and after, shown by checks that did not change.
- Each boundary in scope has a check that fails when it is crossed.

## Negative evidence

Shown in a disposable copy:

- A deliberate crossing of the boundary is caught.
- A change to the owner of a fact reaches every place that uses it, with no stale copy left.

## Escalation

Stop and ask a person when:

- The right owner is unclear, or more than a single person claims it.
- The work would change what people observe or rely on.
- A boundary can only be kept by weakening a check.

## Receipt

Besides what every receipt holds, record:

- Which boundaries were checked, and which were not.
- What moved, and the evidence that behavior stayed the same.

## Adoption inputs

An unset input is a question for a person. Do not guess it, and do not take it from what the project does today.

| Input | Value |
| --- | --- |
| Parts of the project and what each is responsible for | Unset |
| Owner of each important fact or rule | Unset |
| Allowed directions of dependency | Unset |
| Accepted exceptions, and who accepted them | Unset |
| Who may change the structure | Unset |
| Who settles a dispute about ownership | Unset |

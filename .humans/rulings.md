# Rulings

## Decided by the project owner

- **Charter has its own public repository.**
- **Release is off by default.** Accepted work may go to review and no further.
- **There is no license until the owner chooses one.** Public source is not permission to reuse it.
- **Charter follows its own method.** It keeps its intent and spec in this repository.
- **Next goals:** adopt existing projects, then make projects rebuildable in any language from intent and spec alone.
- **Standing requirements hold no project details.** Those go in each project's own answers.

## Proposed, waiting for the owner

- **One-time bootstrap exception.** v0 was written before its spec. The spec describes what v0 already does, so the usual order of work did not apply. [../.spec/bootstrap.md](../.spec/bootstrap.md) records what was and was not shown. Later changes in behavior start with a failing check.

## Open questions

- Who keeps the order digest, starting files, receipts and authorizations, and where, so that the agent cannot write to them?
- Whose keys may sign receipts, and whose may authorize a release?
- Which license, if any?

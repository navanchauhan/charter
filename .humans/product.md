# Product intent

**Status:** draft, written from the v0 README and contract, then extended with the goals the owner set for adoption and rebuilding. The project owner has not confirmed it yet.

## Who it is for

People who hand work to an agent and are answerable for the result.

## What should be true for them

- They can say what they want in terms of what an outsider would observe.
- When something only they can decide is missing, they are asked a specific question. Nobody guesses.
- They can tell whether the result is what they asked for without relying on the agent's word.
- The agent cannot make its own work easier to pass.
- When something was not checked, they are told.
- They can bring in a project that already exists without rewriting its documents or tests.
- A project's intent and spec are enough to rebuild it in any language, without its source.
- Letting an agent edit does not also let it run, release or approve anything.

## What it is not

Charter is not an agent, a sandbox, a test framework or a release tool.

## Where the rest lives

- [constitution.md](constitution.md): what every change to Charter must respect
- [rulings.md](rulings.md): decisions made so far, and the ones still open
- [../.spec/spec.json](../.spec/spec.json): what v0 guarantees, and the tests behind each guarantee
- [../.spec/gaps.md](../.spec/gaps.md): what v0 does not guarantee

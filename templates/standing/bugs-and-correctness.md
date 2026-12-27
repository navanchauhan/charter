# Standing requirement: bugs and correctness

Applies to every project that adopts it. It sets no budgets, limits, structure or owners. Each project supplies those below.

## Objective

Make the project do what its intent says, and keep each fixed bug from coming back.

## Trigger

Start work under this requirement when:

- Someone observes behavior that differs from the intent or spec.
- A check fails, or passes only some of the time.
- A result cannot be explained.

## Portable invariants

- A bug is described by what was expected, what happened and how to see it again.
- The cause is found before the fix is chosen.
- A fix comes with a check that fails without it and passes with it.
- A failing check is never deleted, loosened or retried until it passes in order to finish.
- Wrong results are reported as wrong. They are not hidden behind a default.

## Allowed work

Only within the permissions granted for the task:

- Reproduce the problem and add a check for it.
- Fix the cause inside the granted scope.
- Fix the same mistake elsewhere when it is in scope, and list it when it is not.

## Acceptance evidence

- The new check was seen to fail on the old work and pass on the new work.
- Every check that passed before still passes.

## Negative evidence

Shown in a disposable copy:

- Undoing the fix makes the new check fail again.
- A nearby case that was already right is still right.

## Escalation

Stop and ask a person when:

- The intent does not say which behavior is right.
- The problem cannot be reproduced.
- People may already rely on the wrong behavior.
- Stored data may already be wrong because of the bug.

## Receipt

Besides what every receipt holds, record:

- The cause, and how it was confirmed.
- The failing and passing results, and any related cases left open.

## Adoption inputs

An unset input is a question for a person. Do not guess it, and do not take it from what the project does today.

| Input | Value |
| --- | --- |
| Where problems are reported | Unset |
| What makes a problem urgent here | Unset |
| Behavior that is most costly to get wrong | Unset |
| Known unreliable checks | Unset |
| Who decides when the intent is unclear | Unset |
| Who decides what happens to data that is already wrong | Unset |

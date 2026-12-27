# Standing requirement: performance and resource bounds

Applies to every project that adopts it. It sets no budgets, limits, structure or owners. Each project supplies those below.

## Objective

Keep the project fast enough for the people using it, within limits on what it may consume.

## Trigger

Start work under this requirement when:

- Someone notices that the project is slow or costly.
- A measurement crosses a budget that the project has set.
- A change adds work that grows with the amount of input.

## Portable invariants

- Budgets come from what people need, and a person sets them.
- A claim about speed or cost rests on a measurement that others can repeat.
- Anything that can grow has a limit, and reaching it is handled openly.
- A faster result is still the right result.
- A missing budget is reported as missing. It is never invented.

## Allowed work

Only within the permissions granted for the task:

- Measure, and record how the measurement was made.
- Change the work inside the granted scope to meet a budget that is set.
- Add limits where growth has none, using values that a person has set.

## Acceptance evidence

- Measurements before and after were made the same way, and their spread is reported.
- Correctness checks still pass.
- Each budget in scope is met, or the miss is reported.

## Negative evidence

Shown in a disposable copy:

- A deliberately slow or wasteful version is caught by the check.
- Input beyond the limit is refused or handled as described, and does not exhaust the machine.

## Escalation

Stop and ask a person when:

- No budget is set for what is being measured.
- Meeting a budget would change behavior, accuracy or cost elsewhere.
- Measurements disagree or cannot be repeated.

## Receipt

Besides what every receipt holds, record:

- What was measured, on what kind of machine and with what input.
- The budget it was compared with, and who set it.

## Adoption inputs

An unset input is a question for a person. Do not guess it, and do not take it from what the project does today.

| Input | Value |
| --- | --- |
| Actions whose speed matters to people | Unset |
| Budget for each of those actions | Unset |
| Budget for memory, storage, network and money | Unset |
| Largest input that must be handled | Unset |
| Machine and input used for measuring | Unset |
| Acceptable spread between measurements | Unset |
| Who sets and changes budgets | Unset |

# Standing requirement: reliability and recovery

Applies to every project that adopts it. It sets no budgets, limits, structure or owners. Each project supplies those below.

## Objective

Keep the project useful when something fails, and make sure that people can get their work and data back.

## Trigger

Start work under this requirement when:

- A change touches stored data, outside services, retries or background work.
- An interruption, lost data or partial result was seen.
- A recovery step has never been tried.

## Portable invariants

- A failure is visible, and says what was and was not done.
- An interrupted action can be repeated without doing harm.
- Finished work is not lost when a later step fails.
- Waiting and retrying always end.
- A backup counts only after something was restored from it.
- A change to stored data has a tested way back, or a person has accepted that there is none.

## Allowed work

Only within the permissions granted for the task:

- Handle failures and add limits inside the granted scope.
- Rehearse failure and recovery with made-up data in a disposable copy.
- Write down recovery steps and correct ones that do not work.

## Acceptance evidence

- Each failure in scope was caused on purpose, and the project behaved as described.
- Data was restored in a disposable copy and compared with the original.

## Negative evidence

Shown in a disposable copy:

- Stopping the work at an awkward moment leaves no half-finished result that looks complete.
- A damaged or missing backup is reported, and is not treated as a success.

## Escalation

Stop and ask a person when:

- Recovery would touch real data or a running service.
- Data has been lost, or may have been.
- The acceptable loss or interruption was never decided.
- There is no way back from the change.

## Receipt

Besides what every receipt holds, record:

- Which failures were caused, and what happened.
- What was restored and how it was compared.
- Which failures were not tried.

## Adoption inputs

An unset input is a question for a person. Do not guess it, and do not take it from what the project does today.

| Input | Value |
| --- | --- |
| What must keep working, and for whom | Unset |
| Acceptable interruption | Unset |
| Acceptable loss of data | Unset |
| Services the project depends on | Unset |
| Limits for waiting and retrying | Unset |
| Where backups are, and who can restore them | Unset |
| Who leads when something goes wrong | Unset |

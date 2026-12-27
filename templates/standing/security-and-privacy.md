# Standing requirement: security and privacy

Applies to every project that adopts it. It sets no budgets, limits, structure or owners. Each project supplies those below.

## Objective

Protect people, their data and their access, including from the work and the tools that change the project.

## Trigger

Start work under this requirement when:

- A change touches access, secrets, personal data or untrusted input.
- A new dependency or outside service is proposed.
- Something was exposed, or may have been.

## Portable invariants

- Access is denied unless it was granted, and each grant is as narrow as the task allows.
- Input from outside is untrusted until it has been checked.
- Secrets and personal data stay out of source, logs, examples, checks and receipts.
- Only data that is needed is collected, and it is kept only as long as it is needed.
- Work and checks use made-up data and cannot reach real accounts.
- A protection is claimed only where it is enforced and has been tested.

## Allowed work

Only within the permissions granted for the task:

- Narrow access, check input and remove exposed data from the project's own files.
- Add checks that try what should be refused.
- Prepare, but not carry out, the replacement of an exposed secret.

## Acceptance evidence

- Allowed use still works.
- Each refusal in scope is shown by an attempt that was refused.

## Negative evidence

Shown in a disposable copy:

- The same attempt succeeds when the protection is taken away in a disposable copy.
- A made-up secret placed in the input does not appear in any output, log or receipt.

## Escalation

Stop and ask a person when:

- A real secret or real personal data is found. Stop, do not copy it, and tell the person responsible.
- The work would widen access or send data somewhere new.
- A weakness affects people now.
- Law or a promise to people may apply.

## Receipt

Besides what every receipt holds, record:

- Which attempts were refused, and under what isolation.
- What was not tested. The receipt never includes the sensitive data itself.

## Adoption inputs

An unset input is a question for a person. Do not guess it, and do not take it from what the project does today.

| Input | Value |
| --- | --- |
| Data the project handles, and how sensitive it is | Unset |
| Who may access what | Unset |
| Where secrets are kept | Unset |
| Outside services that are allowed | Unset |
| How long each kind of data is kept | Unset |
| Laws and promises that apply | Unset |
| Who must be told about an exposure, and how soon | Unset |

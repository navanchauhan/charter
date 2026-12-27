# Standing requirement: evidence

Applies to every project that adopts it. A project adds its own details only under the adoption fields.

## Requirements

- Every promised behavior has a check that has been seen to fail without it and pass with it.
- Whoever does the work cannot change the checks, their inputs or their results.
- Checks observe the product from outside wherever that is possible.
- A check that was skipped, unavailable or cut short is reported that way. It never counts as passed.
- A result names the exact work, order and inputs that it covers, and counts for nothing else.
- Isolation is claimed only where it is enforced and has been shown to work.

## Adoption fields

Fill these in for each project. Leave a field blank to say that nobody has decided yet, so it gets asked.

| Field | Answer |
| --- | --- |
| Existing checks, and what each one shows | |
| Behaviors with no check | |
| Commands that run the checks | |
| Tools the checks need | |
| Checks that cannot run in isolation, and why | |
| Who holds the orders, results and signing keys | |

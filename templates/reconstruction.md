# Standing requirement: reconstruction

Applies to every project that adopts it. A project adds its own details only under the adoption fields.

## Requirements

- Someone who has never seen the source can rebuild the product from its intent, its spec and the examples they are given.
- The spec does not depend on a language, framework or internal structure.
- Interfaces, data, appearance and errors are described as they are seen from outside, with visual evidence where appearance matters.
- The source and the withheld checks are never part of what a rebuilder receives.
- The same withheld checks judge the original and every rebuild.
- When a rebuilder has to guess, the spec is what gets fixed.

## Adoption fields

Fill these in for each project. Leave a field blank to say that nobody has decided yet, so it gets asked.

| Field | Answer |
| --- | --- |
| What other programs or people can call | |
| Data read, written or kept | |
| What a person sees, and the evidence for it | |
| Errors, and how they are reported | |
| Compatibility to preserve | |
| Migrations to support | |
| Things a rebuild should leave out | |
| Decisions left to the rebuilder | |

# Templates

Charter has two sets. Both are blank: a project copies what it needs and fills in its own answers.

| Set | Question it answers | When it is used |
| --- | --- | --- |
| [standing/](../templates/standing) | What must stay true about the project's quality, whatever is being built? | Again and again, whenever its trigger occurs |
| The files in [templates](../templates) itself | How is work agreed, checked and handed over? | Once when a project adopts Charter, then whenever that agreement changes |

The standing requirements:

- [Structure and authority](../templates/standing/structure-and-authority.md)
- [Bugs and correctness](../templates/standing/bugs-and-correctness.md)
- [Security and privacy](../templates/standing/security-and-privacy.md)
- [Reliability and recovery](../templates/standing/reliability-and-recovery.md)
- [Performance and resource bounds](../templates/standing/performance-and-resource-bounds.md)

The working agreement:

- [Intent](../templates/intent.md): what the project is for. A standing requirement never replaces it.
- [Change](../templates/change.md): how a spec, promise or stored data may change. A standing requirement says when work is needed; this says how it proceeds.
- [Evidence](../templates/evidence.md), [permissions](../templates/permissions.md) and [reconstruction](../templates/reconstruction.md)

A standing requirement does not authorize work. Each task still needs an order, with its own scope.

## Checking that a template stays general

```sh
charter portable templates/standing/*.md --standing --deny private-names.txt
```

This looks for numbers, including common number words, and for paths, links, addresses, code, identifiers and names in the middle of a sentence. With `--standing` it also requires every section, and every adoption input to be unset.
`--deny` takes a file with one word or phrase per line. Use it for names that only you know, and keep that file private.

It is a search for likely mistakes. It cannot tell whether a requirement is complete, sensible or truly general, so a person still has to read it.

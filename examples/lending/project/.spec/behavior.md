# Lending log: observable behavior

The program reads a log from standard input, prints what is currently out, and exits.
It keeps nothing between runs.

## Log format

The log is UTF-8 text with one event per line. Lines may end in LF or CRLF, and the last line may have no line ending.

| Line | Meaning |
| --- | --- |
| `out,ITEM,PERSON` | PERSON takes ITEM |
| `in,ITEM` | ITEM comes back |
| Only spaces or tabs, or nothing | Ignored |
| First character other than a space or tab is `#` | Ignored |

Spaces and tabs around each field are dropped. Those inside a name are kept.
Names are compared exactly, so `Drill` and `drill` are different items.
A name cannot be empty and cannot contain a comma.
`out` and `in` are lowercase.

Older logs separate fields with `;`. A line that has a `;` and no comma is read that way.
On a line that has a comma, `;` is an ordinary character.

## Text output

With no arguments, the program prints one line for each item that is out: the item, padded with spaces to the length of the longest item that is out, then two spaces, then the person.
Lengths count Unicode code points.
Lines are in order of the item's Unicode code points, so `Zip` comes before `apple`.

If nothing is out, it prints `Nothing is out.`

Every line printed ends in LF.

## JSON output

With the single argument `--json`, it prints a JSON array followed by LF. Each entry is an object with exactly two members, `item` and `person`, both strings. The order is the same as for text. If nothing is out, the array is empty.
Spacing inside the JSON, and whether characters are escaped, do not matter.

## Errors

On an error, nothing is printed to standard output, one line is printed to standard error, and the exit code is 2. Otherwise the exit code is 0 and standard error is empty.

| Situation | Line on standard error |
| --- | --- |
| An item is taken while it is already out | `line N: ITEM is already out` |
| An item comes back while it is not out | `line N: ITEM is not out` |
| Any other line that does not fit the log format | `line N: cannot read` |
| Any other arguments | `usage: run [--json]` |

N counts every line from 1, including ignored ones. Only the first error is reported.
Arguments are checked before the log is read.

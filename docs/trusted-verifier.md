# Towards a trusted verifier

A receipt can be trusted only if the work being judged, and the agent that did it, could not influence the result.
Part of this works today. The rest is a proposal, and needs an account or machine that the agent cannot reach.

## Proposed design

| Role | Holds | Never has |
| --- | --- | --- |
| Agent | A copy of the project and the order | The oracle, any key, a way to change orders or receipts |
| Builder | The candidate commit and read-only tools | The oracle, any key, a network |
| Runner | The built program and the oracle, in a new virtual machine for each check | Any key, a network beyond its own local TCP |
| Signer | The receipt key and the order digest | Anything from the candidate that it would run |
| Owner | The authorization key | A part in producing or checking the work |

1. The agent submits a commit. The verifier fetches it, so the agent never writes to the verifier.
2. The builder turns it into a program, named by the digest of its content.
3. The runner starts a new virtual machine with that program and the pinned oracle. Inside, the check and the program run as different users.
4. The signer checks the order, commit, oracle and program digests, then signs the receipt.
5. The owner authorizes a release, if there is to be one, on their own machine.

The builder, runner and signer belong to an account that the agent cannot use, or to another machine. The authorization key belongs on neither.

## What works today

`--isolation vm` covers the builder and runner on an Apple silicon Mac:

- Builds run offline in the operating system's sandbox, without the oracle.
- Each check gets a new QEMU virtual machine with no network card, disk or shared folder. Local TCP works inside it, and nothing outside can reach it.
- A program started with `$CHARTER_RUN` runs as a user that cannot read the oracle, see the check's processes, change any project or build file, or write to the result channel.
- A probe confirms this before each use. A guest that behaves differently is refused.
- A result without the one-time token given to that virtual machine is ignored, and the check is then `unavailable`.

It needs QEMU, and a guest folder with two files:

| File | What it is |
| --- | --- |
| `kernel` | A Linux kernel for 64-bit Arm, with its serial console and boot image support built in. Charter does not supply or download one. The kernel from an Android emulator system image has worked. |
| `init` | Charter's own guest program, built from [guest/](../guest) |

```sh
cd guest
CGO_ENABLED=0 GOOS=linux GOARCH=arm64 go build -trimpath -buildvcs=false -ldflags '-s -w' -o /path/to/guest-folder/init .
```

```sh
charter check order.json ... --isolation vm --guest guest-folder --oracle ORACLE
```

A check starts the program like this, so that the same check also works without a guest:

```python
command = [program, *arguments]
if "CHARTER_RUN" in os.environ:
    command.insert(0, os.environ["CHARTER_RUN"])
```

## What does not work yet

- **Everything still runs under one account.** The signing key is on the same machine and account as the builder and runner, and perhaps the agent. This is the main blocker, and code cannot fix it.
- **The guest holds no other software.** Checks and programs must be self-contained Linux programs, such as static Go binaries. There is no shell, Python or shared library.
- **A check has to use `$CHARTER_RUN`.** If it starts the program directly, the program runs as the check's user and can read the oracle.
- **QEMU is not itself confined.** A flaw in it could expose the host account.
- **One machine type.** It has been run on one Apple silicon Mac only.

For these reasons a receipt from `vm` mode can support a review, but `charter gate release` does not accept it.

## Other options that were looked at

- **The macOS sandbox alone.** It cannot limit a TCP listener to the same machine, and a check and its program share one set of permissions.
- **A container engine.** It would work, but needs its own service running. Its containers also share one kernel, which separates them less than a virtual machine does.

## The next decision

Where the verifier runs. Any of these would do, from least to most separate:

1. Another user account on the same machine, which the agent's account cannot act as.
2. A separate machine that fetches commits and publishes receipts.
3. A separate machine, with the signing key in hardware.

An administrator has to set up each of them. Charter does not do it.

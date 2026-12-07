---
status: superseded (2026-12-07, by the owner: O4)
date: 2026-12-06
deciders: owner (KrishnaPG); judged by bh decide
---

# 0002 Where a builder runs, so its self-check is the measurer's run

## Context and Problem Statement

A builder must check its own work while writing (QBC §0 P7: "the author self-checks while writing"), with the command the measurer and main's entry check run (`bh check`, `harness/lib/bhorch.py:2250`). Today it cannot.

- The builder runs as the operator's own account, in a `git clone --shared` of the operator's checkout (`harness/lib/bhbuilder.py:63`; QBC §0 R2), so its git objects stay in the operator's `.git`.
- Its Bash runs only through Claude Code's sandbox (`harness/lib/bhpacket.py:642`, "Bash is never pre-approved"). The sandbox writes only the clone (`bhbuilder.py:91-100`) and, with `blockReadsOutsideWorkingDirectories` (`bhbuilder.py:110`), reads nothing outside it but the plugin.
- The host probe checks plain bubblewrap (`bhbuilder.py:116-130`, `probe_host` `:140`), not the sandbox Claude Code actually starts.
- The measurer instead installs the project's toolchain into its checkout openly, then seals the test run with bubblewrap (`harness/lib/bhcore.py:467-481`).

Found on fr8x, 2026-12-06 (item gh-179, two rounds, $0.83, tests never run): Claude Code disabled its sandbox for a missing `socat`, so the builder had no Bash at all. With `socat` installed, `bh check` still failed in turn on the unreadable toolchain (`~/.local/share/mise`), uv's managed Python, the shared clone's alternates, Claude Code's placeholder files under `git add -A`, the operator's shared test cache, and an inherited PATH naming an older plugin. Each allowance fixes one symptom; the builder's environment is undeclared.

What does a builder run in, so that its `bh check` is the measurer's run and the operator's credentials stay out of its reach?

## Decision Drivers

- QBC §0 P7: self-check while writing with the measurer's command; P3: a program, not an agent, sets up the environment; P6 and R4: the builder can't change what measures it.
- QBC §0 R10 and the launch probe (`bhbuilder.py:140`): a builder never reaches the host outside its isolation (no `docker` group).
- ID-11 (`catalog/rules.toml:993`): each duty has its own identity holding the least its steps need. ID-03 (`:921`): every account is declared, with its duty and removal path. ID-14 (`:1020`): a wider grant is an explicit owner decision. ID-01 (`:903`): no secret in arguments or logs.
- RL-16 (`:1191`): an unattended step runs under its own identity, non-interactively. RL-06 (`:1101`): every job has a deadline. RL-07 (`:1110`): re-runnable after a crash.
- Twelve-Factor X (dev/prod parity): the builder, the measurer and main's entry check run the same command in the same environment.
- No new service, daemon or image without a measured need (house rule; fr8x AGENTS.md "Measure before optimising").

## Considered Options

### O1. Keep the Claude Code sandbox, add allowances per path

Producer: the program writes the sandbox settings (`bhbuilder.py:84`), merged with the project's `sandbox` config. Carrier: Claude Code's bubblewrap plus seccomp. Reader: each Bash call. Every host path the toolchain and test entry touch is listed as `allowRead`/`allowWrite`; placeholder names are ignored in git; `socat` becomes a host prerequisite. Retry: a new round reuses the clone. Crash: processes die with the sandboxed shell. Delete: nothing to remove. The builder still runs as the operator's account, and every new tool or cache is another allowance.

### O2. A dedicated builder account, and one systemd unit per build

- **Account** `<project>-builder` (fr8x: `fr8x-builder`), declared in the host's IaC (fr8x `infra/host`) with its duty and removal path. It holds no forge token, no `.env`, no SSH keys, and no write access to the operator's checkout. It reads the pinned toolchain, which the install stage places in a host location readable by every account.
- **Per build**, the program starts the builder in a transient systemd unit, `systemd-run --uid=<builder> --wait --collect` with `ProtectHome=tmpfs`, `BindPaths=<clone>`, `PrivateTmp=yes`, `ProtectSystem=strict`, `ReadWritePaths=<clone> <project test cache>`, `IPAddressDeny=any` with `IPAddressAllow=` the model API endpoint, `RuntimeMaxSec=` the round's deadline, `MemoryMax=`/`CPUQuota=`, and a clean environment. A narrow sudoers rule lets the operator run exactly that launch.
- **Clone**: a full local clone owned by the builder account (no alternates into the operator's `.git`). The program installs the toolchain into it before the launch, as the measurer does (`bhcore.py:474`).
- **Inside**, Claude Code runs with full permissions: the account and the unit are the boundary, so there are no per-path allowances, and the packet and tests are protected by ownership (root- or operator-owned, read-only to the builder).
- Hops: program → systemd (unit) → builder account → `bh check` → the same `just test` the measurer seals. Retry: a new round is a new unit on the same clone. Crash: the unit's cgroup is killed whole (`--collect`); a rerun starts clean. Delete: removing the account and its clones ends the duty (ID-03).

### O3. A KVM microVM per build (Firecracker or Cloud Hypervisor)

The host has KVM. The program boots a microVM from an image holding the pinned toolchain, with the clone on a virtio disk or share, and the network off or allowlisted. Strongest boundary (its own kernel). Cost: a VM image built and kept in step with `mise.toml` and the lock files, a kernel, and boot plumbing; the shared test cache crosses into the VM by a share or a remote cache. Retry and crash: discard the VM, boot a new one. Delete: remove the image.

### O4. Delete builder isolation

The builder runs as the operator with full permissions and no sandbox. Measurement integrity already comes from structure: the program commits (`bhbuilder.py` `commit_build`), the measurer lays the planner's tests over the build in its own checkout (R4), and main's entry check reruns. The operator's credentials (forge token that can merge to main, `.env` secrets, SSH keys to hosts) are in the builder's reach.

## More Information

Evidence of the failure chain: the fr8x run of 2026-12-06 (`.brick-harness-s23/out/jobs/gh-179-builder-*`, `tree_changed` and no self-check), and the probe transcript in that session.

## Decision Outcome

Chosen: **O2**, a dedicated builder account and one systemd unit per build. The judge (`bh decide`, 2026-12-06; its full result is [evidence/0002-judge.json](evidence/0002-judge.json)) recommends O2; the owner approved it the same day.

The judge's objections, each settled here and each an acceptance target:

1. **One owner of the toolchain** (NO-20). The project's install stage (fr8x: `mise install`, which runs `just deps`) is the only installer. The program runs it as the builder account in the clone before each launch, with network, as the measurer prepares its checkout (`bhcore.py:474`). The builder account's own mise data holds the tools. No second location is declared.
2. **The model credential** (ID-01). It is a long-lived OAuth token made by `claude setup-token` (Claude Code's headless sign-in). The token is kept in a root-owned file, handed to the unit by `LoadCredential=`, and exported as `CLAUDE_CODE_OAUTH_TOKEN` inside the unit. It never appears in arguments or logs. The owner makes the token once.
3. **The launch grant** (ID-14). A root-owned launcher, `bh-builder-run`, takes one argument, the clone path. It checks that path is under the builder's clones root, then runs the one `systemd-run` command line written in it. A sudoers rule lets the operator run exactly that launcher. The owner approved this grant on 2026-12-06.
4. **Network.** IP allowlists can't follow the model API's changing addresses. Egress therefore stays open for the builder account, which holds no credential but the model token. A filtering proxy waits for a measured need. This point is the owner's to widen or narrow.
5. **Clones** are full local clones owned by the builder account, with no alternates into the operator's `.git`. The program reads them through a shared group to commit the build.
6. **O3** is kept for a measured breach of O2's boundary (PF-09).

Falsifying call (an acceptance test): as the operator, run `bh check` through `bh-builder-run` in a builder-owned clone. O2 is wrong if `just test` does not run as the measurer runs it, or if `~/.ssh`, the operator's `.env` or the forge token can be read inside the unit.

## Superseded, 2026-12-07

The owner chose **O4**: the builder runs as the operator, with full permissions and no sandbox. O2's dedicated account, launcher, sudoers rule and model token were more machinery than the risk needs. Standards: YAGNI (Extreme Programming, Beck): no machinery without a present need; Twelve-Factor X (dev/prod parity): the builder's self-check and the measurer run the same command in the same sealed environment; independent verification (NIST SP 800-218 SSDF PW.7, PW.8): what is trusted is the measurer's and the entry check's run, not the builder. Measurement integrity stays structural: the program commits the build, the measurer lays the plan commit's protected paths over it and reports a change to them as tampering (R4), and main's entry check runs again. The builder's `bh check` runs sealed in `_jail`, as the measurer's run does. The accepted cost: the operator's credentials are within the builder's reach. Removed in 2.3.0: `launch.*`, `sandbox`, `bh-builder-run` support and the sandbox probe.

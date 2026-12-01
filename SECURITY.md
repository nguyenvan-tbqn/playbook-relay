# Security policy

PlaybookRelay indexes third-party skills and hands their text to AI tools, and it edits user-level configuration. Both
deserve care.

## Reporting a vulnerability

Please report privately, not in a public issue. Either email **nguyenvan.tbqn@gmail.com** or use GitHub's
"Report a vulnerability" (private security advisory) on this repository. Include what you did, what happened, and the
version (`git rev-parse --short HEAD`). Expect an acknowledgement within a few days.

In scope: command or path injection, writes outside the paths listed in [docs/INSTALL.md](docs/INSTALL.md), a hook that can
fail or block a prompt, leaking of local data, a way for a skill's text to be executed or to override the user, and
anything that survives `uninstall-global`.

## What the tool does to protect you

- **Third-party text is labelled as hints** and never executed. Learning notes are sanitised and length-limited.
- **Unvetted (tier 3) skills** are not injected by the hook and need `--allow-untrusted` to install.
- **Pinned upstream revisions**; updates are explicit, diffed, scanned and reversible.
- **`playbook-relay audit`** scans skills and their scripts for pipe-to-shell, prompt injection and similar patterns.
- **Reversible installs:** everything written is recorded and removed by `uninstall-global`; your own files are not touched.
- **No telemetry, no network** except `git` against the upstream repositories you configured. Hooks never use the network.
- **`serve` binds to `127.0.0.1`.** Do not expose it to a network.

## What it cannot guarantee

- A skill is only as safe as its upstream repository. Run `audit` and read a skill before trusting it, especially one
  that ships scripts.
- Once a playbook is in an AI tool's context, that tool decides what to do with it.
- Prompts and playbooks are handled by your AI tool under its own privacy terms.

## Supported versions

Only the latest commit on the default branch receives fixes.

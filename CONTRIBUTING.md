# Contributing to PlaybookRelay

Thanks for helping. Good first contributions: a verified install path for a tool marked "unverified" in
[docs/INSTALL.md](docs/INSTALL.md), a Windows port, a skill that follows [docs/AUTHORING.md](docs/AUTHORING.md), or a
bug report with the exact command and output.

## Set up

```bash
git clone https://github.com/nguyenvan-tbqn/playbook-relay.git && cd playbook-relay
git config core.hooksPath .githooks          # pre-push leak check, once per clone
python3 -B -m unittest discover -s tests     # must pass; no network needed
```

Python 3.9+ and the standard library only. Please do not add third-party dependencies.

## Making a change

1. Open an issue first for anything large, so the direction is agreed.
2. Keep the change small and focused; add or update a test in `tests/`.
3. Run the tests and `./playbook-relay doctor`.
4. If you change commands, flags or environment variables, update [docs/COMMANDS.md](docs/COMMANDS.md).
5. Add a line to [CHANGELOG.md](CHANGELOG.md).
6. Open a pull request using the template.

## Rules of the road

- **Never write into a user's projects.** The tool installs at user level only.
- **Third-party content is data.** Anything read from a skill or a learning note must be treated as untrusted text,
  never executed or obeyed.
- **A hook must never fail or delay a prompt:** exit 0, no network, no index build.
- **Installs must be reversible.** Anything `install-global` writes has to be recorded so `uninstall-global` removes it
  and nothing else.
- Generated blocks (`<!-- hub:stats:begin -->`) are written by `playbook-relay update`; do not edit by hand.

## Adding a skill source

Skills come from upstream repositories listed in `sources-manifest.json`. To propose one, open an issue with the
repository URL, its license, and why it belongs. Unvetted sources start at trust tier 3.

## Reporting security problems

Do not open a public issue. See [SECURITY.md](SECURITY.md).

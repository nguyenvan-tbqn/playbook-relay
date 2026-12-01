# Update policy and learning

## Principles

| Principle | How |
| :--- | :--- |
| Nothing changes by itself | Every upstream repository is pinned to a commit (`sources-manifest.json`). |
| Updates are deliberate and recorded | `playbook-relay update --upstream` fetches, rebuilds, diffs against the previous catalog and writes `catalog/CHANGELOG.md`. |
| Broken updates roll back | If a pack would reference items that disappeared, the pins are restored automatically (`--force` to accept). |
| License changes are visible | Each update compares every repository's detected license and records changes. |
| Risky content is visible | Added or changed items are scanned for risky patterns; HIGH findings go into the changelog. |

## Suggested routine

| When | What | Command |
| :--- | :--- | :--- |
| Weekly | See which repositories have new commits (read-only) | `playbook-relay update --check` |
| When you choose | Adopt updates and read the changelog | `playbook-relay update --upstream` |
| After adopting | Licenses, content audit, quality check, health | `playbook-relay licenses`, `audit --strict`, `eval`, `doctor` |
| Monthly | Full audit and learning report | `audit --all`, `learn-report` |

`playbook-relay schedule install` sets up a weekly read-only check (launchd on macOS, cron elsewhere). It never adopts
updates.

## Learning (local, no model training)

One git-ignored file, `.playbook-relay-learning.jsonl`, records:

- `feedback good|bad` plus an optional one-line note. Similar future tasks rank the skill up or down, and notes appear as
  lessons in `plan`.
- `miss`: tasks nothing covered. `learn-report` lists them; `scaffold-skill --from-gap N` creates a draft skill.
- `served`: plans handed out, to find skills that are used but never rated.

Notes are untrusted text written by earlier sessions, so they are sanitised, length-limited and labelled as hints.
Nothing leaves your machine.

## Licenses

`playbook-relay licenses` lists upstream repositories with copyleft, custom or missing licenses.
`install-global` skips items from them by default (`--all-licenses` includes them). Symlinks stay on your machine, but review upstream licenses
before redistributing or commercial use.

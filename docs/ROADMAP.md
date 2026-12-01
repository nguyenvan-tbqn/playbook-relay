# Roadmap

Directions that would make PlaybookRelay easier to adopt and more useful. Contributions welcome.

1. **Packaging.** `pipx install playbook-relay`, Homebrew formula, and `npx`, so installation is one command with no clone.
2. **Distribution.** Listings in MCP server directories, a Claude Code plugin, Codex and Gemini CLI extensions.
3. **Evidence.** The first benchmark in `bench/` found no measurable benefit on common questions. Next: tasks that need skill-specific knowledge, more models, agentic runs that follow `show --lines`.
4. **Playbook format spec.** [Authoring guide](AUTHORING.md) exists; a formal, versioned spec and a linter (`playbook-relay lint-skill`) would follow.
5. **Community loop.** Opt-in, anonymised feedback sharing and a contribution flow for new playbooks.
6. **More tools.** Verified user-level layouts for Windsurf, Copilot, OpenCode; Antigravity and Roo via MCP.
7. **Windows support** and signed releases.
8. **Confidence calibration and query understanding.** Confidence should reflect match quality and margin, not raw score; long prompts should be reduced to their topic keywords before ranking.

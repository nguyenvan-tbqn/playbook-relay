# Writing a skill that `plan` reads well

`plan` extracts a playbook by structure, without an LLM. A skill that follows the layout below turns into clean,
ordered steps even for a small model. Any `SKILL.md` still works; this just gets the best result.

## Required

```markdown
---
name: my-skill-name          # lowercase, hyphens, must match the folder name
description: One or two sentences: what it does and when to use it. Max 1024 characters.
---
```

The description is what search matches first. Say what the user would type ("debug a failing test", "add Stripe
webhooks"), not only what the skill is called.

## Recommended sections

Section titles are matched by meaning, case-insensitive. Use any of the listed words in a heading.

| Role in the playbook | Heading words that are recognised | What to put there |
| :--- | :--- | :--- |
| When to use | "When to use", "Use this skill when", "Triggers" | 2-5 bullets of situations |
| Steps | "Workflow", "Process", "Procedure", "Instructions", "Steps", "Quick start", "Phase 1", "Step 1" | Numbered, imperative, one action each |
| Pitfalls | "Pitfalls", "Anti-patterns", "Gotchas", "Common mistakes", "Red flags", "Never", "Do not" | What goes wrong and why |
| Verification | "Verification", "Verify", "Checklist", "Success criteria", "Definition of done" | Checks that need real output as proof |
| Key points | "Rules", "Guidelines", "Principles", "Best practices", "Key concepts" | Used when there is no step list |

## Make steps followable

- One action per step, starting with a verb: "Run the failing test and copy the first error line."
- Name the exact command, file or tool. Avoid "ensure it works".
- Put the proof next to the claim in Verification: "`pytest -q` exits 0", "page returns 200".
- Keep the whole file focused. Large reference material belongs in separate files that the steps point to by name; the
  playbook gives exact line ranges, so the AI reads only the slice it needs.

## Skeleton

```markdown
---
name: add-rate-limiting
description: Add per-client rate limiting to an HTTP API. Use when an endpoint needs throttling or returns 429s.
---

# Add rate limiting

## When to use
- An endpoint is abused or needs a quota
- You need to return 429 with Retry-After

## Workflow
1. Identify the client key (API key, user id, then IP as a last resort).
2. Choose the algorithm: token bucket for bursts, fixed window for simplicity.
3. Add the limiter as middleware before the handler.
4. Return 429 with a `Retry-After` header.
5. Add a test that exceeds the limit.

## Pitfalls
- Keying only on IP breaks behind a proxy: read the forwarded header you trust.
- In-memory counters do not work across several instances.

## Verification
- The new test fails without the middleware and passes with it.
- A request over the limit returns 429 and `Retry-After`.
```

## Check your skill

```bash
playbook-relay scaffold-skill --task "add rate limiting"   # draft from a template
playbook-relay show <id> --outline                         # headings as the planner sees them
playbook-relay plan "add rate limiting to my API" --detail explicit
playbook-relay audit --packs <pack>                        # content scan
```

If `plan` shows `outline` instead of numbered steps, add a Workflow section. If Verification shows generic items, add
a Verification section.

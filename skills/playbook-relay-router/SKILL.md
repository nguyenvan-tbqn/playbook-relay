---
name: playbook-relay-router
description: >-
  Route any engineering, AI/Gemini/Claude/GPT, token-optimization, context-engineering, search/research,
  science/quant, embedded/Linux/K8s, tech discovery, upgrades/migrations, system architecture,
  frontend/UI/WordPress, mobile/game dev, testing/performance, code-review/PR-gate/QA/system-check,
  databases/observability, security/pentest, office document, or business task to the best verified skills,
  agents, and rules inside this unified hub (thousands of items across official and top-starred repositories).
  Use whenever a task needs specialized workflows.
---

# PlaybookRelay Router

This is **PlaybookRelay**, a shared: a read-only library of skills, specialist agents, commands and rules from official and top-starred repositories (Anthropic, Google/Gemini, OpenAI/Codex, Microsoft, GitHub, AWS, HashiCorp, Docker, Cloudflare, Vercel and many community frameworks). It lives outside any project: query it, do not copy it into the project you are working on. Current totals: `playbook-relay stats`.

## Start here: auto-refine rough prompts + fetch one playbook

If the user gives a short, rough, or vague ask, silently inspect local repo context (`AGENTS.md`, `CLAUDE.md`, `package.json`, `pyproject.toml`, `git status`) to ground **Goal, Scope, Plan & Verification**, then call:

```bash
playbook-relay plan "<3-6 topic keywords, e.g. stripe webhook signature; add the exact error text if debugging>" --detail explicit   # explicit = for smaller models
playbook-relay prompt "<rough ask>" --project . --compact                              # compile refined execution brief
```

It returns the best skill's ordered STEPS, AVOID list and VERIFY checklist, exact line ranges for details, lessons from earlier runs and a confidence level. **Never silently guess or auto-decide:** if confidence is `low`, `>=2` valid approaches exist, requirements/scope are ambiguous, or an action is risky/irreversible, STOP and ask the user concise clarifying questions first (using `ask-first-never-assume` or `interactive_feedback` MCP if available). Do not say a task is done until every VERIFY item has real output. Afterwards: `playbook-relay feedback <id> good|bad --note "<one line>"` (or `playbook-relay feedback --miss "<task>"`).

## Token-Optimal Retrieval Protocol (Index Map + TOON + SQLite FTS5/Vector)

> **NEVER read the full `catalog/catalog.json` (10+ MB) into context.** Use the compact Index Map and local SQLite Hybrid Search Engine (`catalog/hub_index.db`, FTS5 BM25 + TF-IDF Cosine sparse vectors):

1. **Read the compact Index Map (optional overview, ~23 KB):**
   - MCP resource `relay://index-map`, or `INDEX_MAP.md` in the hub's `catalog/` directory (quick overview of packs, domains, flagship skills & agents)
2. **Query with `--toon` by default (~55-65% fewer tokens than `--json`, sub-30 ms):**
   ```bash
   playbook-relay recommend "<describe the task in English or Vietnamese>" --toon
   playbook-relay search "<keyword>" --type skill --limit 10 --toon
   playbook-relay search "<keyword>" --type agent --limit 10 --toon
   ```
   *(Pass `--json` only when strict JSON is needed.)*
3. **Use Progressive Disclosure before loading large skills:**
   ```bash
   playbook-relay show <item-id> --outline
   playbook-relay show <item-id> --lines 1:120
   ```
   Use `--full` only for concise skills or when the full procedure is essential.
4. **Audit workspace token overhead & deploy to ALL AIs anytime:**
   ```bash
   playbook-relay budget
   playbook-relay packs
   playbook-relay install-global --packs core-lean,token-optimizer   # once per machine, symlinks + MCP for every AI tool
   playbook-relay update                                              # after the hub changed (re-indexes, refreshes the install)
   playbook-relay prompt "<task>" --compact --copy   # For Web UI AIs (ChatGPT Web, Claude.ai, Gemini Web)
   playbook-relay mcp-config                          # Copy-ready MCP setup for any MCP-enabled AI
   playbook-relay doctor                              # Health check across repos, packs, index & AI targets
   ```

## Available Domain Keys

- `search-research`: Search, web scraping/crawling, deep research, Context7 live docs, Firecrawl, Browser Use, tech discovery
- `system-architecture`: System design, AWS/GCP/Terraform, Temporal durable workflows, migrations, upgrades & modernization
- `science-data-quant`: Scientific research (K-Dense), bioinformatics, stats, chemistry, physics, ML4T & quant finance
- `ai-llm-gemini`: Gemini API/Live/SDK, Claude API, OpenAI/ChatGPT Apps/Agents SDK, LangChain/LangGraph, MCP servers, Hugging Face
- `frontend-ui-design`: Frontend design, Taste Skill, shadcn/ui, WordPress, React/Next.js, Expo/Flutter mobile, Remotion video
- `backend-api-data`: Supabase, Neon, Prisma, PlanetScale, ClickHouse, DuckDB, MongoDB, Redis, Better Auth, Firebase, Stripe, dbt, Resend
- `cloud-devops-infra`: Google Cloud (`gcloud`, GKE, BigQuery, Cloud Run), AWS, Azure/AKS, Grafana/k6, Linux, Kubernetes, Docker, Terraform, Cloudflare, Vercel
- `embedded-iot-hardware`: Embedded firmware (STM32, ESP32, RP2040), RTOS, ISR design, hardware serial debugging
- `game-dev`: Unity Technologies, Godot 4, Unreal, Three.js, Phaser, Bevy, Roblox, shaders & game math
- `security-audit`: Cloudflare Security Audit, Trail of Bits, CodeQL, AppSec, guardrails, authorized Kali pentest & CTF lab skills
- `sdlc-engineering`: Superpowers, Matt Pocock, Addy Osmani, gstack, Conductor, Playwright, TDD, debugging, performance
- `office-docs-workspace`: PDF, DOCX, PPTX, XLSX, Google Workspace (`gws-docs`, `gws-sheets`, `gws-drive`, `gws-gmail`)
- `business-growth-agency`: Anthropic Knowledge Work Plugins + Agency Agents + PostHog Analytics (Product, Marketing, Sales, Finance, Legal)
- `saas-integrations`: Composio connectors (Slack, Notion, Linear, Jira, GitHub, Figma, etc.)
- `meta-orchestration`: Multi-agent orchestration, subagents, Caveman token compression, skill creators

#!/usr/bin/env python3
"""Build unified, deduplicated catalog.json, CATALOG.md, and AGENTS.md from all cloned source repos."""

from __future__ import annotations

import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = ROOT / "sources-manifest.json"
CATALOG_DIR = ROOT / "catalog"

IGNORED_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    "dist",
    "build",
    ".venv",
    "venv",
    ".github",
}

DOMAIN_LABELS = {
    "search-research": "Search, Web Scraping, Deep Research & Tech Discovery",
    "system-architecture": "System Design, Architecture, Upgrades & Migrations",
    "science-data-quant": "Science, Bioinformatics, Analytics & Quant Finance",
    "ai-llm-gemini": "AI, LLM (Gemini, Claude, GPT/Codex) & Agent Engineering",
    "frontend-ui-design": "Frontend, UI/UX, WordPress, Mobile & Video",
    "backend-api-data": "Backend, APIs & Databases (Postgres, MongoDB, Redis, ClickHouse, DuckDB)",
    "cloud-devops-infra": "Cloud, DevOps, Linux, Kubernetes, Grafana & Terraform",
    "embedded-iot-hardware": "Embedded Firmware (STM32, ESP32, RTOS) & IoT Hardware",
    "game-dev": "Game Development (Unity, Godot, Unreal, Three.js, Phaser)",
    "security-audit": "Security Auditing, Pentest/CTF Labs & Guardrails",
    "sdlc-engineering": "SDLC, Code Review, QA Testing, System Checks & Debugging",
    "office-docs-workspace": "Office Documents & Google Workspace",
    "business-growth-agency": "Business, Product, Marketing, Analytics & Finance",
    "saas-integrations": "SaaS Connectors & App Automation",
    "meta-orchestration": "Token Optimization, Context Engineering & Multi-Agent",
}


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Parse basic YAML frontmatter without external dependencies."""
    if not text.startswith("---"):
        return {}, text

    lines = text.splitlines()
    end_idx = None
    for idx in range(1, min(len(lines), 120)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return {}, text

    fm_lines = lines[1:end_idx]
    body = "\n".join(lines[end_idx + 1 :])
    meta: dict[str, Any] = {}
    i = 0
    while i < len(fm_lines):
        line = fm_lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        m = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if not m:
            i += 1
            continue
        key, val = m.group(1), m.group(2).strip()

        if val in (">", ">-", "|", "|-"):
            block_lines: list[str] = []
            i += 1
            while i < len(fm_lines):
                nxt = fm_lines[i]
                if nxt.startswith((" ", "\t")) or nxt.strip() == "":
                    block_lines.append(nxt.strip())
                    i += 1
                else:
                    break
            sep = " " if val.startswith(">") else "\n"
            meta[key] = sep.join(part for part in block_lines if part).strip()
            continue

        if val == "":
            # Nested mapping or list
            items: list[str] = []
            nested: dict[str, str] = {}
            i += 1
            while i < len(fm_lines):
                nxt = fm_lines[i]
                if not (nxt.startswith((" ", "\t")) or nxt.strip().startswith("-")):
                    break
                ns = nxt.strip()
                if ns.startswith("- "):
                    items.append(ns[2:].strip().strip("'\""))
                elif ":" in ns:
                    nk, nv = ns.split(":", 1)
                    nested[nk.strip()] = nv.strip().strip("'\"")
                i += 1
            meta[key] = items if items else nested
            continue

        if val.startswith("[") and val.endswith("]"):
            inner = val[1:-1]
            meta[key] = [x.strip().strip("'\"") for x in inner.split(",") if x.strip()]
        else:
            meta[key] = val.strip("'\"")
        i += 1

    return meta, body


def extract_fallback_description(body: str) -> str:
    """Extract first concise non-heading paragraph from markdown body."""
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("#", "```", "---", "<!--", ">")):
            continue
        clean = re.sub(r"[*_`\[\]]", "", line)
        if len(clean) >= 20:
            return clean[:240]
    return ""


def normalize_slug(raw: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", raw.strip().lower()).strip("-")
    return slug if slug and slug not in {".", ".."} else "unnamed"


def _compile_kw_regex(keywords: tuple[str, ...]) -> re.Pattern[str]:
    """Compile boundary-aware keyword regex (trailing '*' permits suffix chars)."""
    parts: list[str] = []
    for kw in keywords:
        if kw.endswith("*"):
            parts.append(r"(?<![a-z0-9])" + re.escape(kw[:-1]))
        elif kw.endswith(("-", "/")):
            parts.append(r"(?<![a-z0-9])" + re.escape(kw))
        else:
            parts.append(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])")
    return re.compile("|".join(parts))


_DOMAIN_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("game-dev", _compile_kw_regex((
        "unity", "unity3d", "godot", "unreal", "phaser", "threejs", "three.js",
        "roblox", "game-dev", "gamedev", "game-design", "game-development",
        "slang-shader*", "shader-graph", "shader-programming*", "glsl",
        "bevy", "tilemap", "level-design",
    ))),
    ("embedded-iot-hardware", _compile_kw_regex((
        "stm32", "esp32", "rp2040", "freertos", "zephyr-rtos", "zephyr rtos",
        "firmware", "gpio", "interrupt service routine", "microcontroller*",
        "bare-metal",
    ))),
    ("science-data-quant", _compile_kw_regex((
        "bioinform*", "genomic*", "molecule*", "molecular", "protein*",
        "clinical-trial*", "quantitative", "backtest*", "alphagbm",
        "greeks", "sharpe", "trading-strategy", "scientific-*",
    ))),
    ("search-research", _compile_kw_regex((
        "deep-research", "web-search", "firecrawl", "context7", "find-docs",
        "scrape*", "scraping", "scraper", "crawl*", "literature",
        "research-synth*", "browser-use", "retrieving-developer-knowledge",
        "finding-google-skills",
    ))),
    ("system-architecture", _compile_kw_regex((
        "upgrade*", "migrat*", "moderniz*", "deprecat*", "system-design",
        "architecture", "architectural", "distributed", "temporal",
        "domain-modeling", "scalab*", "microservice*", "event-driven",
    ))),
    ("security-audit", _compile_kw_regex((
        "security", "audit*", "vulnerabilit*", "owasp", "pentest*", "cve",
        "zeroize", "semgrep", "threat*", "compliance", "guardrail*",
        "secret", "secrets",
    ))),
    ("office-docs-workspace", _compile_kw_regex((
        "gws-*", "google-docs", "google-sheets", "google-slides",
        "google-drive", "google-calendar", "gmail", "docx", "xlsx", "pptx",
        "pdf", "spreadsheet*", "doc-coauthor*",
    ))),
    ("ai-llm-gemini", _compile_kw_regex((
        "gemini", "claude-api", "huggingface", "hugging-face", "transformers",
        "lora", "llm*", "rag", "embedding*", "prompt-engineering*",
        "prompt-builder*", "system-prompt*", "prompt-caching", "prompt-opt*",
        "prompt-eval*", "prompt-template*", "prompt-improver", "enhance-prompt",
        "prompt-enhancer", "prompt-ops", "promptomatix", "prompt-lookup",
        "auto-prompt-refiner", "dspy", "langgpt", "improve_prompt", "prompting",
        "mcp-builder", "build-mcp", "openai", "gpt*", "codex", "chatgpt",
        "genkit", "ai-logic", "eval*", "agent-platform",
    ))),
    ("frontend-ui-design", _compile_kw_regex((
        "react", "reactjs", "nextjs", "next.js", "tailwind", "tailwindcss",
        "angular", "vue", "nuxt", "svelte", "astro", "jetpack-compose",
        "swiftui", "frontend", "ui-design", "ui/ux", "ux-*", "design-system*",
        "css", "web-design", "accessibility", "remotion", "expo",
        "react-native", "taste-skill", "figma", "animation*", "mobile",
    ))),
    ("backend-api-data", _compile_kw_regex((
        "supabase", "postgres", "postgresql", "sql", "sqlite", "mysql",
        "firestore", "firebase", "stripe", "payment*", "billing", "backend",
        "api", "apis", "fastapi", "django", "spring", "rust", "golang",
        "python", "typescript", "graphql", "redis", "mongodb", "clickhouse",
        "duckdb", "chdb", "database*", "alloydb", "spanner",
    ))),
    ("cloud-devops-infra", _compile_kw_regex((
        "gcloud", "gke", "cloud-run", "bigquery", "kubernetes", "kubectl",
        "helm", "grafana", "k6", "docker", "terraform", "ci/cd", "cicd",
        "vercel", "cloudflare", "devops", "sre", "deployment*", "monitoring",
        "prometheus", "aws", "azure", "aks", "lambda", "linux", "sysadmin",
    ))),
    ("business-growth-agency", _compile_kw_regex((
        "marketing", "sales", "finance", "financial", "legal",
        "customer-support", "human-resources", "brand-voice", "paid-media",
        "seo", "copywriting", "product-management", "prd", "growth",
        "accounting", "small-business", "support/", "crm", "revenue",
    ))),
    ("meta-orchestration", _compile_kw_regex((
        "orchestrat*", "multi-agent", "subagent*", "caveman", "compress*",
        "skill-creator", "plugin-creator", "memory-system", "mem-search",
        "compaction", "compact-guard", "token-opt*", "token-sav*",
        "token-budget*", "token-cost*", "token-eff*", "token-coach*",
        "token-dash*", "tiktoken", "tokscale", "tokencost", "llmlingua",
        "toon", "repomix", "gitingest", "headroom", "context-eng*",
        "context-comp*", "context-opt*", "context-deg*", "context-fund*",
        "context-mode", "ctx-stat*", "ctx-doc*", "omni-comp*", "omni-cache*",
        "omni-budget*", "omni-cost*", "omni-context*", "claude-mem", "qmd",
        "cost-track*", "cost-anal*", "write-concisely", "claude-md-budget",
        "symbol-ast", "coordinator", "dispatcher", "swarm",
    ))),
    ("sdlc-engineering", _compile_kw_regex((
        "tdd", "test", "tests", "testing", "playwright", "cypress", "selenium",
        "pytest", "jest", "vitest", "e2e", "debug*", "refactor*",
        "code-review*", "reviewer*", "architect*", "worktree*", "planning",
        "plan", "git", "benchmark*", "qa", "conductor", "superpower*",
        "grill*", "issue*",
    ))),
]

_DOMAIN_REPO_MAP: dict[str, frozenset[str]] = {
    "game-dev": frozenset({
        "gamedev-skills/awesome-gamedev-agent-skills",
        "Unity-Technologies/skills",
        "thedivergentai/Game-Dev-Agentic-Skills",
        "pbzona/godot-skills",
    }),
    "security-audit": frozenset({
        "cloudflare/security-audit-skill",
        "trailofbits/skills",
        "x-glacier/kali-pentest",
        "ljagiello/ctf-skills",
    }),
    "embedded-iot-hardware": frozenset({
        "rovinax/embedded-skills",
        "H1D/agent-skills-esp32",
    }),
    "science-data-quant": frozenset({
        "K-Dense-AI/scientific-agent-skills",
        "ml4t/skills",
        "JerryLiu369/awesome-quant-skills",
    }),
    "search-research": frozenset({
        "firecrawl/skills",
        "upstash/context7",
        "browser-use/browser-use",
    }),
    "meta-orchestration": frozenset({
        "JuliusBrussee/caveman",
        "muratcankoylan/Agent-Skills-for-Context-Engineering",
        "alexgreensh/token-optimizer",
        "mksglu/context-mode",
        "headroomlabs-ai/headroom",
        "ppgranger/token-saver",
        "ooples/token-optimizer-mcp",
        "thedotmack/claude-mem",
    }),
}

_BOILERPLATE_SUFFIX_RE = re.compile(r"-(?:cursorrules-prompt-file|prompt-file|cursorrules-prompt)\b")


def classify_domain(repo_id: str, rel_path: str, name: str, desc: str) -> str:
    """Classify an item into its primary domain via identity-first token matching."""
    p = rel_path.lower()

    if "composio-skills/" in p:
        return "saas-integrations"
    if "qa-embedded/" in p:
        return "embedded-iot-hardware"
    if "/ads/google-mobile-ads-" in p:
        return "frontend-ui-design"

    # Authoritative specialized repos take precedence over generic keyword mentions.
    for domain, repos in _DOMAIN_REPO_MAP.items():
        if repo_id in repos:
            return domain

    id_text = _BOILERPLATE_SUFFIX_RE.sub("", f"{name} {p}".lower())
    full_text = _BOILERPLATE_SUFFIX_RE.sub("", f"{name} {desc} {p}".lower())

    # Pass 1: classify from the item's name and relative path before body mentions can hijack it.
    # Pass 2: fall back to full description text.
    for candidate in (id_text, full_text):
        # Disambiguate Databricks Unity Catalog from Unity game engine.
        game_candidate = candidate.replace("unity and horizon catalogs", "").replace("unity catalog", "")
        for domain, pattern in _DOMAIN_PATTERNS:
            target = game_candidate if domain == "game-dev" else candidate
            if pattern.search(target):
                return domain

    if repo_id in ("anthropics/knowledge-work-plugins", "msitarzewski/agency-agents"):
        return "business-growth-agency"
    return "sdlc-engineering"


def is_canonical_skill(repo_id: str, rel_skill_md: str) -> bool:
    """Filter out mirror copies, translations, tests, and templates."""
    p = rel_skill_md.replace("\\", "/")
    parts = p.split("/")
    if any(seg in ("tests", "test", "fixtures", "eval", "evals", "node_modules") for seg in parts):
        return False

    if repo_id == "affaan-m/ECC":
        return parts[0] == "skills"
    if repo_id == "stripe/ai":
        return parts[0] == "skills"
    if repo_id == "google/skills":
        return parts[0] == "skills"
    if repo_id == "JuliusBrussee/caveman":
        return parts[0] == "skills"
    if repo_id == "garrytan/gstack":
        return parts[0] not in ("openclaw", "test", "qm", "docs", "claude-code", "codex", "extension", "contrib")
    if repo_id == "mattpocock/skills":
        return len(parts) >= 2 and parts[1] != "deprecated"
    if repo_id == "anthropics/skills":
        return parts[0] != "template"
    if repo_id == "gemini-cli-extensions/workspace":
        return not p.startswith(".gemini/")
    if repo_id == "expo/skills":
        return not p.startswith(".claude/")
    if repo_id == "flutter/agent-plugins":
        return parts[0] == "skills"
    if repo_id == "microsoft/playwright-cli":
        return parts[0] == "skills"
    if repo_id == "microsoft/skills":
        return p.startswith(".github/plugins/") or parts[0] == "skills"
    if repo_id == "neondatabase/agent-skills":
        return parts[0] == "skills"
    if repo_id == "upstash/context7":
        return parts[0] == "skills"
    if repo_id == "Integralist/agent-skills":
        return p.startswith(".agents/skills/")
    if repo_id == "langchain-ai/langchain-skills":
        return parts[0] == "skills" and ".legacy" not in parts
    if repo_id == "dbt-labs/dbt-agent-skills":
        return parts[0] == "skills"
    if repo_id == "PostHog/skills":
        return not p.startswith("skills/posthog/all/")
    if repo_id == "grafana/skills":
        return parts[0] != "template"
    if repo_id in ("mongodb/agent-skills", "redis/agent-skills"):
        return parts[0] == "skills"
    if repo_id == "x-glacier/kali-pentest":
        return parts[0] == "kali-pentest"
    if repo_id == "DietrichGebert/ponytail":
        return parts[0] == "skills"
    if repo_id == "nextlevelbuilder/ui-ux-pro-max-skill":
        return p.startswith(".claude/skills/")
    if repo_id in (
        "muratcankoylan/Agent-Skills-for-Context-Engineering",
        "alexgreensh/token-optimizer",
        "rohitg00/pro-workflow",
        "NeoLabHQ/context-engineering-kit",
        "mksglu/context-mode",
        "headroomlabs-ai/headroom",
        "yamadashy/repomix",
        "tobi/qmd",
        "cheaper-inference/OmniRoute",
        "ppgranger/token-saver",
    ):
        return parts[0] == "skills"
    if repo_id == "thedotmack/claude-mem":
        return p.startswith("plugin/skills/")
    if repo_id in ("rtk-ai/rtk", "colbymchenry/codegraph", "jgravelle/jcodemunch-mcp"):
        return p.startswith(".claude/skills/")
    if repo_id == "ryoppippi/ccusage":
        return p.startswith(".agents/skills/")
    if repo_id == "ooples/token-optimizer-mcp":
        return p.startswith("src/integrations/codex/plugin/skills/")
    if repo_id == "alirezarezvani/claude-skills":
        return parts[0] not in (".gemini", ".claude", ".codex", ".cursor")
    if repo_id in (
        "coderabbitai/skills",
        "SonarSource/sonarqube-agent-plugins",
        "semgrep/skills",
        "voidmatcha/e2e-skills",
        "fugazi/test-automation-skills-agents",
        "petrkindlmann/qa-skills",
        "JeremyMorgan/code-review-skills",
        "addyosmani/web-quality-skills",
        "lc-d/deep-a11y-web-skill",
    ):
        return parts[0] == "skills"
    if repo_id == "kyy-logs/code-review-gate-skill":
        return p == "skills/code-review-gate/SKILL.md"
    if repo_id == "testland/qa":
        return parts[0] == "plugins"
    if repo_id == "OneWave-AI/claude-skills":
        return parts[0] != "plugins"
    if repo_id == "Fission-AI/OpenSpec":
        return parts[0] == "skills"
    if repo_id == "bmad-code-org/BMAD-METHOD":
        return parts[0] == "skills" and "shapes" not in parts and "assets" not in parts
    if repo_id == "humanlayer/humanlayer":
        return p.startswith(".claude/skills/") and "references" not in parts
    if repo_id == "humanlayer/skills":
        return parts[0] == "plugins" and "references" not in parts
    if repo_id == "buildmoonshot/skillpacks":
        return parts[0] == "skills"
    if repo_id == "stanfordnlp/dspy":
        return False
    return True


def make_unique_id(prefix: str, repo_key: str, slug: str, rel_fallback: str, seen_ids: set[str]) -> str:
    """Return a guaranteed-unique canonical ID even when multiple subdirectories share a slug."""
    uid = f"{prefix}:{repo_key}/{slug}"
    if uid in seen_ids:
        uid = f"{prefix}:{repo_key}/{normalize_slug(rel_fallback)}"
    if uid in seen_ids:
        base = uid
        n = 2
        while f"{base}-{n}" in seen_ids:
            n += 1
        uid = f"{base}-{n}"
    seen_ids.add(uid)
    return uid


def is_canonical_rule(repo_id: str, rel_path: str) -> bool:
    """Select canonical rule files (.mdc / rules/*.md)."""
    p = rel_path.replace("\\", "/")
    fname = os.path.basename(p).lower()
    if fname in ("readme.md", "changelog.md"):
        return False
    parts = p.split("/")
    if repo_id == "PatrickJS/awesome-cursorrules":
        return parts[0] == "rules" and (fname.endswith(".mdc") or fname.endswith(".md"))
    if repo_id in ("affaan-m/ECC", "rohitg00/pro-workflow"):
        return parts[0] == "rules" and (fname.endswith(".md") or fname.endswith(".mdc"))
    if repo_id in ("NeoLabHQ/context-engineering-kit", "rtk-ai/rtk"):
        return p.startswith(".claude/rules/") and (fname.endswith(".md") or fname.endswith(".mdc"))
    if repo_id == "Graphify-Labs/graphify":
        return p == "graphify/always_on/antigravity-rules.md"
    if repo_id == "colbymchenry/codegraph":
        return p == ".cursor/rules/codegraph.mdc"
    if repo_id == "ooples/token-optimizer-mcp":
        return p == "src/integrations/cursor/token-optimizer.mdc"
    if repo_id == "yamadashy/repomix":
        return p == ".agents/rules/base.md"
    if repo_id == "SonarSource/sonarqube-agent-plugins":
        return p == "rules/sonarqube.md"
    if repo_id == "tuandinh-org/feedback-loop-mcp":
        return p == "rule.md"
    return False


def is_canonical_agent(repo_id: str, rel_path: str) -> bool:
    """Select only canonical specialist agent definitions."""
    p = rel_path.replace("\\", "/")
    fname = os.path.basename(p).lower()
    if fname in ("readme.md", "contributing.md", "contributing_zh-cn.md", "license.md", "changelog.md", "security.md", "agents.md", "claude.md", "gemini.md"):
        return False
    parts = p.split("/")
    if any(seg in ("docs", "tests", "test", "examples", "scripts", "node_modules") for seg in parts):
        return False

    if repo_id == "msitarzewski/agency-agents":
        allowed_divisions = {
            "academic", "design", "engineering", "finance", "game-development",
            "gis", "healthcare", "marketing", "paid-media", "product",
            "project-management", "research", "sales", "security",
            "spatial-computing", "specialized", "support", "testing",
        }
        return parts[0] in allowed_divisions and len(parts) >= 2
    if repo_id == "VoltAgent/awesome-claude-code-subagents":
        return parts[0] == "categories" and len(parts) >= 3
    if repo_id == "affaan-m/ECC":
        return parts[0] == "agents"
    if repo_id in (
        "addyosmani/agent-skills",
        "JuliusBrussee/caveman",
        "firebase/agent-skills",
        "rohitg00/pro-workflow",
        "NeoLabHQ/context-engineering-kit",
        "coderabbitai/skills",
        "SonarSource/sonarqube-agent-plugins",
        "fugazi/test-automation-skills-agents",
    ):
        return parts[0] == "agents"
    if repo_id == "alirezarezvani/claude-skills":
        return parts[0] not in (".gemini", ".claude", ".codex", ".cursor") and "/agents/" in f"/{p}"
    if repo_id == "testland/qa":
        return parts[0] == "plugins" and "/agents/" in f"/{p}"
    if repo_id == "muratcankoylan/Agent-Skills-for-Context-Engineering":
        return p.startswith("examples/llm-as-judge-skills/agents/") and fname not in ("index.md", "agents.md")
    if repo_id in ("rtk-ai/rtk", "jgravelle/jcodemunch-mcp"):
        return p.startswith(".claude/agents/")
    if repo_id == "yamadashy/repomix":
        return p.startswith(".agents/agents/")
    if repo_id == "ooples/token-optimizer-mcp":
        return p == "src/plugin/agents/worker.md"
    if repo_id in (
        "wshobson/agents",
        "anthropics/claude-plugins-official",
        "anthropics/knowledge-work-plugins",
        "anthropics/skills",
        "anthropics/claude-cookbooks",
        "trailofbits/skills",
        "openai/plugins",
        "davila7/claude-code-templates",
        "nextlevelbuilder/ui-ux-pro-max-skill",
        "humanlayer/skills",
    ):
        return "/agents/" in f"/{p}"
    if repo_id == "github/awesome-copilot":
        return parts[0] == "agents"
    if repo_id == "ljagiello/ctf-skills":
        return ".opencode/agents/" in p
    if repo_id == "getsentry/skills":
        return parts[0] == "agents"
    if repo_id == "microsoft/skills":
        return p.startswith(".github/agents/")
    if repo_id == "upstash/context7":
        return p == "plugins/cursor/context7/agents/docs-researcher.md"
    if repo_id == "Integralist/agent-skills":
        return p.startswith(".claude/agents/")
    return False


def is_canonical_command(repo_id: str, rel_path: str) -> bool:
    """Select canonical slash commands, excluding cross-platform mirror directories."""
    p = rel_path.replace("\\", "/")
    fname = os.path.basename(p).lower()
    if fname in ("readme.md", "changelog.md", "_conventions.md"):
        return False
    parts = p.split("/")
    mirror_prefixes = (".gemini", ".opencode", ".codex", ".cursor", ".kiro", ".agents", "src", "providers")
    if parts[0] in mirror_prefixes and not (repo_id == "yamadashy/repomix" and p.startswith(".agents/commands/")):
        return False
    if parts[0] == ".claude" and repo_id not in (
        "anthropics/claude-code",
        "anthropics/claude-cookbooks",
        "rtk-ai/rtk",
        "jgravelle/jcodemunch-mcp",
        "NeoLabHQ/context-engineering-kit",
        "thedotmack/claude-mem",
    ):
        return False
    if repo_id == "alexgreensh/token-optimizer":
        return parts[0] == "commands"
    if any(seg in ("docs", "tests", "test", ".cursor", ".codex", ".opencode", ".kiro") for seg in parts):
        return False
    if repo_id in ("affaan-m/ECC", "rohitg00/pro-workflow", "ppgranger/token-saver", "coderabbitai/skills"):
        return parts[0] == "commands"
    if repo_id == "github/spec-kit":
        return not any(p.startswith(x) for x in ("presets/self-test/", "presets/scaffold/", "extensions/selftest/", "extensions/template/")) and "/commands/" in f"/{p}"
    return "/commands/" in f"/{p}"


LOCAL_REPO = "hub/token-suite"


def collect_local_skills(directory: Path, seen_ids: set[str] | None = None) -> list[dict[str, Any]]:
    """Index hand-written skills found one level below `directory` (the router is skipped: it is deployed separately)."""
    seen = seen_ids if seen_ids is not None else set()
    found: list[dict[str, Any]] = []
    if not directory.is_dir():
        return found
    for sd in sorted(directory.iterdir()):
        skill_md = sd / "SKILL.md"
        if not sd.is_dir() or sd.name == "playbook-relay-router" or not skill_md.is_file():
            continue
        meta, body = parse_frontmatter(skill_md.read_text(encoding="utf-8", errors="ignore"))
        name = str(meta.get("name") or sd.name).strip()
        desc = str(meta.get("description") or extract_fallback_description(body)).strip()
        slug = normalize_slug(name)
        uid = f"skill:{LOCAL_REPO}/{slug}"
        if uid in seen:
            continue
        seen.add(uid)
        found.append({
            "id": uid, "type": "skill", "name": name, "slug": slug, "description": desc[:320],
            "domain": classify_domain(LOCAL_REPO, sd.name, name, desc), "repo": LOCAL_REPO, "group": "hub-builtin",
            "authority": "hub-curated", "trust_tier": 1, "stars": 0,
            "path": skill_md.relative_to(ROOT).as_posix() if skill_md.is_relative_to(ROOT) else str(skill_md),
            "dir_path": sd.relative_to(ROOT).as_posix() if sd.is_relative_to(ROOT) else str(sd), "extras": [],
        })
    return found


def build_catalog() -> dict[str, Any]:
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    absent = [r["id"] for r in manifest["repositories"] if not (ROOT / r["local_path"]).is_dir()]
    if absent and not os.environ.get("PLAYBOOK_RELAY_ALLOW_PARTIAL"):
        raise SystemExit(
            f"Refusing to rebuild catalog.json: {len(absent)} upstream repositories are not on disk (e.g. {absent[0]}). "
            "A partial rebuild would silently drop their items. Run `playbook-relay sync --new-only` first, "
            "or set PLAYBOOK_RELAY_ALLOW_PARTIAL=1 to build anyway.")

    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    repo_stats: dict[str, dict[str, int]] = {}

    for repo in manifest["repositories"]:
        repo_id = repo["id"]
        repo_dir = ROOT / repo["local_path"]
        if not repo_dir.is_dir():
            continue

        counts = {"skills": 0, "agents": 0, "commands": 0, "rules": 0}
        repo_key = repo_id.lower()

        for root_str, dirs, files in os.walk(repo_dir):
            dirs[:] = [
                d for d in sorted(dirs)
                if d not in IGNORED_DIRS or (repo_id == "microsoft/skills" and d == ".github")
            ]
            root_path = Path(root_str)

            # 1. Skills (SKILL.md)
            if "SKILL.md" in files:
                skill_md = root_path / "SKILL.md"
                rel_md = skill_md.relative_to(repo_dir).as_posix()
                if is_canonical_skill(repo_id, rel_md):
                    text = skill_md.read_text(encoding="utf-8", errors="ignore")
                    meta, body = parse_frontmatter(text)
                    dir_name = root_path.name if root_path != repo_dir else repo_id.split("/")[-1]
                    name = str(meta.get("name") or dir_name).strip()
                    desc = str(meta.get("description") or extract_fallback_description(body)).strip()
                    slug = normalize_slug(name)
                    uid = make_unique_id("skill", repo_key, slug, root_path.relative_to(repo_dir).as_posix(), seen_ids)

                    extras = [
                        sub for sub in ("scripts", "references", "assets", "agents", "examples")
                        if (root_path / sub).is_dir()
                    ]
                    items.append({
                        "id": uid,
                        "type": "skill",
                        "name": name,
                        "slug": slug,
                        "description": desc[:320],
                        "domain": classify_domain(repo_id, rel_md, name, desc),
                        "repo": repo_id,
                        "group": repo["group"],
                        "authority": repo["authority"],
                        "trust_tier": repo["trust_tier"],
                        "stars": repo["stars"],
                        "path": skill_md.relative_to(ROOT).as_posix(),
                        "dir_path": root_path.relative_to(ROOT).as_posix(),
                        "extras": extras,
                    })
                    counts["skills"] += 1

            # 2. Special skill file for Graphify + Agents, Commands & Rules
            for fname in sorted(files):
                if not (fname.endswith(".md") or fname.endswith(".toml") or fname.endswith(".mdc")):
                    continue
                fpath = root_path / fname
                rel_p = fpath.relative_to(repo_dir).as_posix()

                if repo_id == "Graphify-Labs/graphify" and rel_p == "graphify/skill-agents.md":
                    text = fpath.read_text(encoding="utf-8", errors="ignore")
                    meta, body = parse_frontmatter(text)
                    desc = str(meta.get("description") or extract_fallback_description(body)).strip()
                    uid = f"skill:{repo_key}/graphify"
                    seen_ids.add(uid)
                    items.append({
                        "id": uid,
                        "type": "skill",
                        "name": "graphify",
                        "slug": "graphify",
                        "description": desc[:320],
                        "domain": "search-research",
                        "repo": repo_id,
                        "group": repo["group"],
                        "authority": repo["authority"],
                        "trust_tier": repo["trust_tier"],
                        "stars": repo["stars"],
                        "path": fpath.relative_to(ROOT).as_posix(),
                        "dir_path": (repo_dir / "graphify" / "skills" / "agents").relative_to(ROOT).as_posix(),
                        "extras": ["references"],
                    })
                    counts["skills"] += 1
                    continue

                if fname.endswith(".md") and is_canonical_agent(repo_id, rel_p):
                    text = fpath.read_text(encoding="utf-8", errors="ignore")
                    meta, body = parse_frontmatter(text)
                    stem = fpath.stem
                    name = str(meta.get("name") or stem).strip()
                    desc = str(meta.get("description") or extract_fallback_description(body)).strip()
                    slug = normalize_slug(stem)
                    uid = make_unique_id("agent", repo_key, slug, rel_p[:-3], seen_ids)
                    items.append({
                        "id": uid,
                        "type": "agent",
                        "name": name,
                        "slug": slug,
                        "description": desc[:320],
                        "domain": classify_domain(repo_id, rel_p, name, desc),
                        "repo": repo_id,
                        "group": repo["group"],
                        "authority": repo["authority"],
                        "trust_tier": repo["trust_tier"],
                        "stars": repo["stars"],
                        "path": fpath.relative_to(ROOT).as_posix(),
                        "tools": meta.get("tools", []),
                    })
                    counts["agents"] += 1

                elif is_canonical_command(repo_id, rel_p):
                    text = fpath.read_text(encoding="utf-8", errors="ignore")
                    meta, body = parse_frontmatter(text)
                    stem = fpath.stem
                    name = str(meta.get("name") or stem).strip()
                    desc = str(meta.get("description") or extract_fallback_description(body)).strip()
                    slug = normalize_slug(stem)
                    uid = make_unique_id("cmd", repo_key, slug, rel_p, seen_ids)
                    items.append({
                        "id": uid,
                        "type": "command",
                        "name": name,
                        "slug": slug,
                        "description": desc[:320],
                        "domain": classify_domain(repo_id, rel_p, name, desc),
                        "repo": repo_id,
                        "group": repo["group"],
                        "authority": repo["authority"],
                        "trust_tier": repo["trust_tier"],
                        "stars": repo["stars"],
                        "path": fpath.relative_to(ROOT).as_posix(),
                    })
                    counts["commands"] += 1

                elif is_canonical_rule(repo_id, rel_p):
                    text = fpath.read_text(encoding="utf-8", errors="ignore")
                    meta, body = parse_frontmatter(text)
                    stem = fpath.stem
                    name = str(meta.get("name") or stem).strip()
                    desc = str(meta.get("description") or extract_fallback_description(body)).strip()
                    slug = normalize_slug(stem)
                    uid = make_unique_id("rule", repo_key, slug, rel_p, seen_ids)
                    items.append({
                        "id": uid,
                        "type": "rule",
                        "name": name,
                        "slug": slug,
                        "description": desc[:320],
                        "domain": classify_domain(repo_id, rel_p, name, desc),
                        "repo": repo_id,
                        "group": repo["group"],
                        "authority": repo["authority"],
                        "trust_tier": repo["trust_tier"],
                        "stars": repo["stars"],
                        "path": fpath.relative_to(ROOT).as_posix(),
                    })
                    counts["rules"] += 1

        repo_stats[repo_id] = counts

    # Hand-written local skills in the public skills/ directory (the router is deployed separately).
    local_items = collect_local_skills(ROOT / "skills", seen_ids)
    items.extend(local_items)
    if local_items:
        repo_stats[LOCAL_REPO] = {"skills": len(local_items), "agents": 0, "commands": 0, "rules": 0}

    # Sort deterministically: trust_tier asc, stars desc, type, slug
    items.sort(key=lambda x: (x["trust_tier"], -x["stars"], x["type"], x["slug"]))

    type_counts = Counter(x["type"] for x in items)
    domain_counts = Counter(x["domain"] for x in items)

    catalog = {
        "version": "1.0.0",
        "stats": {
            "total_items": len(items),
            "skills": type_counts.get("skill", 0),
            "agents": type_counts.get("agent", 0),
            "commands": type_counts.get("command", 0),
            "rules": type_counts.get("rule", 0),
            "repositories": len(manifest["repositories"]),
            "by_domain": dict(sorted(domain_counts.items())),
            "by_repo": repo_stats,
        },
        "domains": DOMAIN_LABELS,
        "items": items,
    }

    from build_index import build_all_indexes
    import relay_private

    relay_private.on_catalog_build(items, ROOT)  # optional private hook; no-op without an overlay
    build_all_indexes(catalog=catalog, manifest=manifest)
    return catalog


def write_markdown_catalogs(manifest: dict[str, Any], catalog: dict[str, Any], directory: Path) -> None:
    """Write human- and agent-friendly CATALOG.md and AGENTS.md summaries."""
    stats = catalog["stats"]
    items = catalog["items"]

    lines: list[str] = [
        "# PlaybookRelay — Master Catalog",
        "",
        f"> **Total indexed:** `{stats['total_items']}` canonical items — "
        f"**{stats['skills']} Skills**, **{stats['agents']} Specialist Agents**, "
        f"**{stats['commands']} Commands**, **{stats.get('rules', 0)} Rules** across **{stats['repositories']} Repositories**.",
        "",
        "Use `playbook-relay search <query>` or `playbook-relay recommend \"<your task>\"` to query any capability in milliseconds.",
        "",
        "## 1. Sources Inventory",
        "",
        "Each repository is pinned to one commit (`Pinned`): that is exactly the version this catalog was built from. "
        "`playbook-relay update --check` lists repositories that have moved on; `update --upstream` adopts the newer ones.",
        "",
        "| Repository | Group | License | Pinned | Stars | Skills | Agents | Commands | Rules | Highlights |",
        "| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- |",
    ]

    for repo in manifest["repositories"]:
        rid = repo["id"]
        rc = stats["by_repo"].get(rid, {"skills": 0, "agents": 0, "commands": 0, "rules": 0})
        revision = repo.get("revision", "")
        pinned = f"[`{revision[:9]}`]({repo['url'][:-4]}/commit/{revision})" if revision else "not pinned"
        lines.append(
            f"| [{rid}]({repo['url'][:-4]}) | `{repo['group']}` | {repo.get('license', 'unknown')} | {pinned} | {repo['stars']:,} | "
            f"{rc['skills']} | {rc['agents']} | {rc['commands']} | {rc.get('rules', 0)} | {repo['summary']} |"
        )

    lines.extend([
        "",
        "## 2. Domain Coverage",
        "",
        "| Domain Key | Description | Count |",
        "| :--- | :--- | ---: |",
    ])
    for dom_key, dom_label in DOMAIN_LABELS.items():
        lines.append(f"| `{dom_key}` | {dom_label} | {stats['by_domain'].get(dom_key, 0)} |")

    # Highlight top authoritative skills per domain (tier 1 & 2)
    lines.extend(["", "## 3. Featured High-Authority Skills by Domain", ""])
    by_dom: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in items:
        if item["type"] == "skill" and item["trust_tier"] <= 2:
            by_dom[item["domain"]].append(item)

    for dom_key, dom_label in DOMAIN_LABELS.items():
        featured = by_dom.get(dom_key, [])[:20]
        if not featured:
            continue
        lines.append(f"### {dom_label} (`{dom_key}`)")
        lines.append("")
        for it in featured:
            desc = it["description"].replace("\n", " ")[:130]
            lines.append(f"- **`{it['id']}`** ({it['repo']}, {it['stars']:,}★) — {desc}")
        lines.append("")

    (directory / "CATALOG.md").write_text("\n".join(lines), encoding="utf-8")

    # Write AGENTS.md directory of all specialist agents
    agent_lines: list[str] = [
        "# Specialist Agents & Subagents Directory",
        "",
        f"> **{stats['agents']} canonical specialist agents** from Anthropic Official, Agency Agents, ECC, VoltAgent Subagents, wshobson/agents, Trail of Bits, Addy Osmani, Firebase, and Caveman.",
        "",
        "To inspect an agent prompt: `playbook-relay show <agent-id>`",
        "To install an agent into Antigravity / Claude Code / Gemini CLI: `playbook-relay install <agent-id> --target all`",
        "",
    ]
    agents_by_domain: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for it in items:
        if it["type"] == "agent":
            agents_by_domain[it["domain"]].append(it)

    for dom_key, dom_label in DOMAIN_LABELS.items():
        group_agents = agents_by_domain.get(dom_key, [])
        if not group_agents:
            continue
        agent_lines.append(f"## {dom_label} ({len(group_agents)} agents)")
        agent_lines.append("")
        for ag in group_agents[:40]:
            desc = ag["description"].replace("\n", " ")[:120]
            agent_lines.append(f"- **`{ag['id']}`** ({ag['repo']}) — {desc}")
        if len(group_agents) > 40:
            agent_lines.append(f"- *...and {len(group_agents) - 40} more (run `playbook-relay search --type agent --domain {dom_key}`)*")
        agent_lines.append("")

    (directory / "AGENTS.md").write_text("\n".join(agent_lines), encoding="utf-8")


if __name__ == "__main__":
    result = build_catalog()
    print(json.dumps(result["stats"], indent=2))

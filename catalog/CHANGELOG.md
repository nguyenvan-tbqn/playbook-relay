# Catalog changelog

## 2026-12-03 upstream update

- repositories advanced: 64
- items: +36 added, -282 removed, ~225 changed
- new tier-3 (unvetted) items: 30
- license changes: 0
- risky patterns in added/changed items: 4
- packs broken: 0

### Risky patterns

- skill:integralist/agent-skills/conventions-make: pipe-to-shell at sources/search-research/integralist-agent-skills/.agents/skills/conventions-make/references/GO-TEMPLATE.md:154
- skill:stripe/ai/stripe-directory: pipe-to-shell at sources/official-tech/stripe-ai/skills/stripe-directory/SKILL.md:134
- skill:unity-technologies/skills/unity-cli: pipe-to-shell at sources/game-dev/unity-skills/skills/unity-cli/SKILL.md:111
- skill:unity-technologies/skills/unity-cli: pipe-to-shell at sources/game-dev/unity-skills/skills/unity-cli/references/diagnostics-maintenance.md:695

### Removed

- skill:huggingface/skills/huggingface-best
- skill:posthog/skills/adding-warehouse-person-properties
- skill:posthog/skills/analyzing-ai-citations
- skill:posthog/skills/analyzing-expensive-users
- skill:posthog/skills/analyzing-experiment-session-replays
- skill:posthog/skills/analyzing-funnel-correlation
- skill:posthog/skills/analyzing-offline-evaluations
- skill:posthog/skills/analyzing-task-runs
- skill:posthog/skills/assessing-heatmaps
- skill:posthog/skills/auditing-endpoints
- skill:posthog/skills/auditing-experiments-flags
- skill:posthog/skills/auditing-warehouse-source-health
- skill:posthog/skills/auditing-warehouse-view-health
- skill:posthog/skills/authoring-data-quality-checks
- skill:posthog/skills/authoring-error-tracking-alerts
- skill:posthog/skills/authoring-insight-alerts
- skill:posthog/skills/authoring-log-alerts
- skill:posthog/skills/authoring-scouts
- skill:posthog/skills/building-a-dashboard
- skill:posthog/skills/building-canvases
- skill:posthog/skills/building-html-canvases
- skill:posthog/skills/building-loops
- skill:posthog/skills/building-notebook-apps
- skill:posthog/skills/building-react-quill-canvases
- skill:posthog/skills/building-workflows
- skill:posthog/skills/checking-deploy-timing
- skill:posthog/skills/checking-member-access
- skill:posthog/skills/choosing-trend-or-slope-view
- skill:posthog/skills/cleaning-up-stale-feature-flags
- skill:posthog/skills/composing-grid-canvases
- skill:posthog/skills/configuring-experiment-analytics
- skill:posthog/skills/configuring-experiment-rollout
- skill:posthog/skills/consuming-endpoints-from-client-code
- skill:posthog/skills/context-layer-consolidation
- skill:posthog/skills/context-layer-dreaming
- skill:posthog/skills/context-layer-health-check
- skill:posthog/skills/copying-endpoints-across-projects
- skill:posthog/skills/copying-flags-across-projects
- skill:posthog/skills/creating-ai-subscription
- skill:posthog/skills/creating-an-endpoint
- ... and 242 more

### Added

- skill:alirezarezvani/claude-skills/figure-view
- skill:firebase/agent-skills/firebase-ssr
- skill:garrytan/gstack/digital-twin
- skill:integralist/agent-skills/spec-rewrite
- skill:sickn33/agentic-awesome-skills/ai-video-pricing
- skill:sickn33/agentic-awesome-skills/avro-schema-evolution-audit
- skill:sickn33/agentic-awesome-skills/design-token-alias-validation
- skill:sickn33/agentic-awesome-skills/dotlottie-bundle-validation
- skill:sickn33/agentic-awesome-skills/epistemic-claim-hygiene
- skill:sickn33/agentic-awesome-skills/epub-accessibility-audit
- skill:sickn33/agentic-awesome-skills/fda-483-readiness
- skill:sickn33/agentic-awesome-skills/geoparquet-metadata-validation
- skill:sickn33/agentic-awesome-skills/git-brief
- skill:sickn33/agentic-awesome-skills/http-range-response-testing
- skill:sickn33/agentic-awesome-skills/icalendar-recurrence-audit
- skill:sickn33/agentic-awesome-skills/iceberg-snapshot-maintenance-review
- skill:sickn33/agentic-awesome-skills/kubernetes-crd-storage-version-audit
- skill:sickn33/agentic-awesome-skills/multi-layer-seo-governance
- skill:sickn33/agentic-awesome-skills/netcdf-cf-time-audit
- skill:sickn33/agentic-awesome-skills/npm-package-exports-audit
- skill:sickn33/agentic-awesome-skills/oci-image-platform-audit
- skill:sickn33/agentic-awesome-skills/onnx-opset-compatibility-audit
- skill:sickn33/agentic-awesome-skills/optimize-react
- skill:sickn33/agentic-awesome-skills/prometheus-alert-rule-testing
- skill:sickn33/agentic-awesome-skills/research-dataset-discovery
- skill:sickn33/agentic-awesome-skills/rust-cargo-feature-unification
- skill:sickn33/agentic-awesome-skills/rust-tokio-cancellation-safe-io
- skill:sickn33/agentic-awesome-skills/rust-tree-sitter-queries
- skill:sickn33/agentic-awesome-skills/rust-yrs-shared-map-identity
- skill:sickn33/agentic-awesome-skills/sqlx-sqlite-transactions
- skill:sickn33/agentic-awesome-skills/sse-reconnect-replay-testing
- skill:sickn33/agentic-awesome-skills/stac-catalog-validation
- skill:sickn33/agentic-awesome-skills/terraform-provider-lock-platform-audit
- skill:sickn33/agentic-awesome-skills/wasm-component-wit-compatibility
- skill:unity-technologies/skills/light-scene
- skill:unity-technologies/skills/transform-cli

### Changed

- agent:addyosmani/agent-skills/web-performance-auditor
- agent:msitarzewski/agency-agents/engineering-database-optimizer
- agent:wshobson/agents/receipt-verifier
- cmd:addyosmani/agent-skills/webperf
- cmd:alirezarezvani/claude-skills/cs-harness
- cmd:anthropics/claude-plugins-official/modernize-extract-rules
- cmd:garrytan/gstack/gstack-setup
- cmd:wshobson/agents/audit-chain
- cmd:wshobson/agents/verify-receipt
- skill:addyosmani/agent-skills/browser-testing-with-devtools
- skill:addyosmani/agent-skills/code-review-and-quality
- skill:addyosmani/agent-skills/context-engineering
- skill:addyosmani/agent-skills/debugging-and-error-recovery
- skill:addyosmani/agent-skills/documentation-and-adrs
- skill:addyosmani/agent-skills/git-workflow-and-versioning
- skill:addyosmani/agent-skills/performance-optimization
- skill:addyosmani/agent-skills/shipping-and-launch
- skill:addyosmani/agent-skills/source-driven-development
- skill:alirezarezvani/claude-skills/agent-harness
- skill:anthropics/skills/claude-api
- skill:browser-use/browser-use/browser-use
- skill:browser-use/browser-use/open-source
- skill:cloudflare/skills/cf-cli
- skill:cloudflare/skills/cloudflare
- skill:docker/skills/docker-agent-deploy
- skill:docker/skills/docker-build-strategies
- skill:docker/skills/docker-compose-patterns
- skill:docker/skills/docker-project-foundations
- skill:docker/skills/docker-sandboxes-network-credentials
- skill:expo/skills/expo-overview
- skill:firebase/agent-skills/extension-to-functions-codebase
- skill:firebase/agent-skills/firebase-ai-logic-basics
- skill:firebase/agent-skills/firebase-analytics
- skill:firebase/agent-skills/firebase-app-hosting-basics
- skill:firebase/agent-skills/firebase-auth-basics
- skill:firebase/agent-skills/firebase-basics
- skill:firebase/agent-skills/firebase-crashlytics
- skill:firebase/agent-skills/firebase-data-connect
- skill:firebase/agent-skills/firebase-firestore
- skill:firebase/agent-skills/firebase-hosting-basics
- ... and 185 more


## 2026-12-01 upstream update

- repositories advanced: 21
- items: +26 added, -7 removed, ~224 changed
- new tier-3 (unvetted) items: 15
- license changes: 0
- risky patterns in added/changed items: 2
- packs broken: 0

### Risky patterns

- skill:integralist/agent-skills/conventions-make: pipe-to-shell at sources/search-research/integralist-agent-skills/.agents/skills/conventions-make/references/GO-TEMPLATE.md:145
- skill:integralist/agent-skills/conventions-make: pipe-to-shell at sources/search-research/integralist-agent-skills/.agents/skills/conventions-make/references/GO-TEMPLATE.md:155

### Removed

- agent:coderabbitai/skills/autofix
- agent:coderabbitai/skills/code-reviewer
- cmd:coderabbitai/skills/review
- cmd:coderabbitai/skills/setup
- skill:coderabbitai/skills/autofix
- skill:coderabbitai/skills/code-review
- skill:coderabbitai/skills/coderabbit-setup

### Added

- agent:coderabbitai/skills/coderabbit-autofix
- agent:coderabbitai/skills/coderabbit-config
- agent:coderabbitai/skills/coderabbit-review
- agent:coderabbitai/skills/coderabbit-secure
- cmd:garrytan/gstack/gstack-setup
- skill:coderabbitai/skills/coderabbit-autofix
- skill:coderabbitai/skills/coderabbit-review
- skill:integralist/agent-skills/conventions-make
- skill:posthog/skills/investigating-web-vitals
- skill:posthog/skills/supporting-experiment-tickets
- skill:posthog/skills/supporting-survey-tickets
- skill:sickn33/agentic-awesome-skills/ast-grep-codemods
- skill:sickn33/agentic-awesome-skills/axum-development
- skill:sickn33/agentic-awesome-skills/biome-toolchain
- skill:sickn33/agentic-awesome-skills/duckdb-analytics
- skill:sickn33/agentic-awesome-skills/edgrapi
- skill:sickn33/agentic-awesome-skills/geospatial-python
- skill:sickn33/agentic-awesome-skills/korean-text-qa
- skill:sickn33/agentic-awesome-skills/property-based-testing
- skill:sickn33/agentic-awesome-skills/rust-migration
- skill:sickn33/agentic-awesome-skills/safari-extension-expert
- skill:sickn33/agentic-awesome-skills/socialmediascraper-request-planning
- skill:sickn33/agentic-awesome-skills/sqlalchemy-alembic
- skill:sickn33/agentic-awesome-skills/sqlite-development
- skill:sickn33/agentic-awesome-skills/tapline-search-api
- skill:sickn33/agentic-awesome-skills/tauri-development

### Changed

- skill:coderabbitai/skills/coderabbit-config
- skill:garrytan/gstack/captain
- skill:garrytan/gstack/eval-plan
- skill:garrytan/gstack/retro
- skill:google/skills/assuredworkloads-environment-assessor
- skill:google/skills/bigquery-migration-sql-translator
- skill:google/skills/google-cloud-networking-observability
- skill:integralist/agent-skills/domain-modeling
- skill:posthog/skills/adding-warehouse-person-properties
- skill:posthog/skills/analyzing-ai-citations
- skill:posthog/skills/analyzing-expensive-users
- skill:posthog/skills/analyzing-experiment-session-replays
- skill:posthog/skills/analyzing-funnel-correlation
- skill:posthog/skills/analyzing-offline-evaluations
- skill:posthog/skills/analyzing-task-runs
- skill:posthog/skills/assessing-heatmaps
- skill:posthog/skills/auditing-endpoints
- skill:posthog/skills/auditing-experiments-flags
- skill:posthog/skills/auditing-warehouse-source-health
- skill:posthog/skills/auditing-warehouse-view-health
- skill:posthog/skills/authoring-data-quality-checks
- skill:posthog/skills/authoring-error-tracking-alerts
- skill:posthog/skills/authoring-insight-alerts
- skill:posthog/skills/authoring-log-alerts
- skill:posthog/skills/authoring-scouts
- skill:posthog/skills/building-a-dashboard
- skill:posthog/skills/building-canvases
- skill:posthog/skills/building-html-canvases
- skill:posthog/skills/building-loops
- skill:posthog/skills/building-notebook-apps
- skill:posthog/skills/building-react-quill-canvases
- skill:posthog/skills/building-workflows
- skill:posthog/skills/checking-deploy-timing
- skill:posthog/skills/checking-member-access
- skill:posthog/skills/choosing-trend-or-slope-view
- skill:posthog/skills/cleaning-up-stale-feature-flags
- skill:posthog/skills/composing-grid-canvases
- skill:posthog/skills/configuring-experiment-analytics
- skill:posthog/skills/configuring-experiment-rollout
- skill:posthog/skills/consuming-endpoints-from-client-code
- ... and 184 more


Newest first. Written by `playbook-relay update --upstream`.


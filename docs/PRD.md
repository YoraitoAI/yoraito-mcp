# PRD: yoraito-mcp

## Overview

**Product:** yoraito-mcp
**Alternative to:** (no direct competitor — finance MCP servers are emerging)
**Category:** Finance MCP Server + Skills
**License:** AGPL-3.0-only (open source)
**Status:** Draft
**Target Release:** v1.0.0

## Product Vision

yoraito-mcp is an open-source MCP server that exposes finance tools (reconciliation, evidence, lineage, covenant, model diff) as MCP tools, with SKILL.md files that teach AI agents how to use them. Any AI client (Claude, Cursor, OpenCode, Windsurf) can install it with one command and immediately have finance capabilities.

This is the open-source version of what YoraitoWork does internally with its finance MCP sidecar.

## Primary Value Proposition

- **One-Command Install:** `npx yoraito-mcp` and you have finance tools in your AI agent.
- **Skills Included:** SKILL.md files teach the AI agent the workflows, not just the tools.
- **No Vendor Lock-In:** Works with any MCP-compatible client.
- **No Per-User Fees:** Free and open source.
- **Local-First:** Financial data stays on your machine.
- **Extensible:** Add your own tools and skills.

## AI Integration (Embedded AI Agent)

### What is the AI Agent?

The AI agent is the embedded intelligence layer that ships with every Yoraito micro-solution. It is not a separate product — it is the intelligence layer inside each tool. AI helps users interact with the tool through natural language, proposes actions, explains results, and guides workflows.

### Model Flexibility

The AI agent works with **whatever model the user has configured**:
- **Local models:** Ollama, MLX (Apple Silicon), vLLM, llama.cpp
- **Cloud models:** OpenAI, Anthropic, Google, OpenRouter, or any OpenAI-compatible endpoint
- **No model lock-in:** The user chooses. AI adapts to the model's capabilities.

### How AI is Embedded

- **In-app chat panel:** A sidebar or floating chat widget in the web UI
- **MCP server:** The AI agent can be invoked via MCP from any AI client (Claude, Cursor, OpenCode)
- **CLI:** The AI agent can be invoked from the command line for scripting and automation
- **Context-aware:** The AI agent has access to the app's data, state, and available operations

### AI Boundary (Non-Negotiable)

- **AI proposes, code executes.** The AI agent never calculates numbers. It proposes actions, suggests categorizations, drafts explanations. The deterministic code executes.
- **No AI-generated numbers.** Every number in the output comes from code/SQL, not from the LLM.
- **Human approval for writes.** The AI agent can propose writes but a human must approve before execution.
- **Evidence trail.** Every AI action is logged with: input, proposed action, approval status, execution result.

### AI Capabilities

The AI agent can:
- Answer questions about the data
- Propose actions ("I found 3 unmatched items. Want me to suggest matches?")
- Guide workflows ("To reconcile, first upload your bank statement, then...")
- Explain results ("Revenue was 12% over budget because of 3 large deals in Q3")
- Draft reports ("Here is a draft variance commentary for the board pack")
- Invoke MCP tools on behalf of the user

The AI agent cannot:
- Calculate numbers (code does that)
- Approve its own actions (human does that)
- Modify data without approval (trust rail enforces this)
- Access data outside the app's scope

### Technical Implementation

- **Model configuration:** Environment variable or config file. Supports any OpenAI-compatible endpoint.
- **Prompt management:** System prompt + app-specific context (data schema, available tools, current state)
- **Tool calling:** The AI agent invokes MCP tools via the app's MCP server
- **Streaming:** Responses stream to the UI for real-time feedback
- **Fallback:** If no model is configured, AI features are disabled but the app works normally

### AI Agent in the Architecture

The AI agent sits alongside the core engine, not on top of it:

```
+-----------------------------------------------------------------------------+
|                    APP ARCHITECTURE WITH AI AGENT                            |
+-----------------------------------------------------------------------------+

  +-------------------+     +-------------------+     +-------------------+
  |   Core Engine     |     |   AI Agent        |     |   MCP Server      |
  |   (deterministic) |<--->|   (proposes)      |<--->|   (tools)         |
  +-------------------+     +-------------------+     +-------------------+
         |                          |                          |
         v                          v                          v
  +-----------------------------------------------------------------------------+
  |                    LOCAL STORAGE (DuckDB on Parquet)                         |
  +-----------------------------------------------------------------------------+
```

The AI agent reads from storage, proposes actions, and invokes MCP tools. The core engine executes. Storage is the single source of truth.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         YORAITO-MCP ARCHITECTURE                            │
└─────────────────────────────────────────────────────────────────────────────┘

  ┌───────────────────────┐
  │ AI Client             │
  │ (Claude, Cursor, etc.)│
  └───────────┬───────────┘
              │ MCP Protocol (stdio/SSE)
              ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│               YORAITO-MCP SERVER (Node.js/Python)                           │
│                                                                             │
│ ┌───────────────────┐    ┌────────────────────┐    ┌─────────────────────┐ │
│ │ Tool Registry     │    │ Skill Loader       │    │ Auth Manager        │ │
│ │ (finance tools)   │    │ (SKILL.md files)   │    │ (local credentials) │ │
│ └───────────────────┘    └────────────────────┘    └─────────────────────┘ │
│ ┌───────────────────┐    ┌────────────────────┐    ┌─────────────────────┐ │
│ │ Recon Tools       │    │ Evidence Tools     │    │ Lineage Tools       │ │
│ └───────────────────┘    └────────────────────┘    └─────────────────────┘ │
│ ┌───────────────────┐    ┌────────────────────┐    ┌─────────────────────┐ │
│ │ Covenant Tools    │    │ Model Diff Tools   │    │ Sync Tools          │ │
│ └───────────────────┘    └────────────────────┘    └─────────────────────┘ │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                        │
                                        ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         LOCAL STORAGE (DuckDB on Parquet)                   │
│ path: ~/.yoraito-mcp/data/                                                  │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                        │
                    ┌───────────────────┴───────────────────┐
                    ▼                                       ▼
┌──────────────────────────────────────┐┌─────────────────────────────────────┐
│ Finance Tools (from other products)  ││ Skills (SKILL.md files)             │
│ (recon, evidence, lineage, etc.)     ││ (workflow instructions)             │
└──────────────────────────────────────┘└─────────────────────────────────────┘
```

## Existing Open-Source to Extend (VERIFIED)

| Project | License | Stars | Last Updated | What it does | Usable? |
|---|---|---|---|---|---|
| zavora-ai/mcp-finance | Other | 4 | Nov 2026 | Finance & Accounting MCP (invoices, expenses, accounts, journal entries, reconciliation, reports) | Study only (unknown license) |

### Build approach
Build from scratch. Study zavora-ai/mcp-finance for MCP tool patterns. Do not copy code (unknown license). Your own YoraitoWork finance MCP is a better base.

---

## Core Functional Requirements

### 1. MCP Server
- Standard MCP protocol (stdio + SSE transport)
- Tool discovery: AI client can list available tools
- Tool execution: AI client can call tools with parameters
- Resource serving: SKILL.md files as MCP resources
- Prompt serving: workflow prompts as MCP prompts

### 2. Finance Tools (bundled)
- **Reconciliation:** `recon.ingest`, `recon.match`, `recon.exceptions`, `recon.report`
- **Evidence:** `evidence.create_manifest`, `evidence.hash`, `evidence.build_pack`, `evidence.verify`
- **Lineage:** `lineage.wrap`, `lineage.query`, `lineage.graph`, `lineage.impact`
- **Covenant:** `covenant.ingest_agreement`, `covenant.calculate`, `covenant.sensitivity`, `covenant.report`
- **Model Diff:** `modeldiff.compare`, `modeldiff.summary`, `modeldiff.impact`, `modeldiff.export`
- **Sync:** `sync.connect`, `sync.pull`, `sync.export`, `sync.lineage`
- **Expenses:** `expenses.capture`, `expenses.categorize`, `expenses.approve`, `expenses.report`
- **Cap Table:** `captable.add_stakeholder`, `captable.issue_grant`, `captable.model_scenario`, `captable.report`

### 3. Skills (SKILL.md files)
- Each skill teaches the AI agent a complete workflow
- Skills are loaded by the AI client (Claude, Cursor, OpenCode)
- Skills reference MCP tools by name
- Skills include: when to use, what parameters to pass, how to interpret results, what to do with exceptions

### 4. Skills Included

| Skill | Workflow | Tools Used |
|---|---|---|
| `yoraito-recon.md` | Reconcile two sources | recon.ingest, recon.match, recon.exceptions, recon.report |
| `yoraito-evidence.md` | Create evidence pack | evidence.create_manifest, evidence.hash, evidence.build_pack, evidence.verify |
| `yoraito-lineage.md` | Track data lineage | lineage.wrap, lineage.query, lineage.graph, lineage.impact |
| `yoraito-covenant.md` | Check covenant compliance | covenant.ingest_agreement, covenant.calculate, covenant.sensitivity, covenant.report |
| `yoraito-model-diff.md` | Diff two Excel models | modeldiff.compare, modeldiff.summary, modeldiff.impact, modeldiff.export |
| `yoraito-sync.md` | Sync accounting to spreadsheet | sync.connect, sync.pull, sync.export, sync.lineage |
| `yoraito-expenses.md` | Manage expenses | expenses.capture, expenses.categorize, expenses.approve, expenses.report |
| `yoraito-captable.md` | Manage cap table | captable.add_stakeholder, captable.issue_grant, captable.model_scenario, captable.report |

### 5. Configuration
- Model configuration: environment variable or config file
- Supports any OpenAI-compatible endpoint
- Local model support: Ollama, MLX, vLLM, llama.cpp
- Cloud model support: OpenAI, Anthropic, Google, OpenRouter
- No model lock-in

### 6. Extensibility
- Add custom tools: drop a Python/JS file in `tools/` directory
- Add custom skills: drop a SKILL.md file in `skills/` directory
- Add custom data sources: implement a connector interface
- Plugin system: load third-party tool packs

## User Journeys

### Journey 1: Install and use
1. Developer runs: `npx yoraito-mcp`
2. MCP server starts on stdio
3. Developer adds to Claude Desktop config: `{"mcpServers": {"yoraito": {"command": "npx", "args": ["yoraito-mcp"]}}}`
4. Developer restarts Claude Desktop
5. Claude now has finance tools available
6. Developer asks: "Reconcile my bank statement with my GL"
7. Claude reads the recon skill, invokes recon.ingest, recon.match, recon.report
8. Claude presents results with explanations

### Journey 2: Use with Cursor
1. Developer adds yoraito-mcp to Cursor MCP config
2. Developer opens a financial model in Cursor
3. Developer asks: "What changed between this model and last month's?"
4. Cursor reads the model-diff skill, invokes modeldiff.compare
5. Cursor presents diff with AI summary

### Journey 3: Use with OpenCode
1. Developer adds yoraito-mcp to OpenCode config
2. Developer asks: "Create an evidence pack for Q3 close"
3. OpenCode reads the evidence skill, invokes evidence.create_manifest, evidence.hash, evidence.build_pack
4. OpenCode presents evidence pack with verification instructions

### Journey 4: Extend with custom tools
1. Developer creates `tools/my_custom_tool.py`
2. Developer creates `skills/my_custom_skill.md`
3. Restarts yoraito-mcp
4. New tool and skill available to all AI clients

---

## Technical Architecture Specifications

### Technology Stack

- **Server:** Node.js (MCP SDK) or Python (FastMCP)
- **Transport:** stdio (default) + SSE (optional, for web clients)
- **Tools:** Python (FastAPI) or Node.js (Hono) — mixed based on tool
- **Storage:** DuckDB (local, on Parquet files)
- **Skills:** Markdown files (SKILL.md format)
- **Packaging:** npm (npx yoraito-mcp)
- **Desktop Wrapper (Optional):** Tauri v2

### Data Schema

```sql
-- Shared across all tools
CREATE TABLE tool_calls (
    id TEXT PRIMARY KEY,
    tool_name TEXT NOT NULL,
    parameters JSON NOT NULL,
    result JSON,
    status TEXT NOT NULL, -- success, error, pending
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    duration_ms INTEGER
);

CREATE TABLE skill_usage (
    id TEXT PRIMARY KEY,
    skill_name TEXT NOT NULL,
    tool_calls JSON NOT NULL, -- array of tool call IDs
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### Data Flow

```
[ AI Client (Claude/Cursor/OpenCode) ]
       │
       │ 1. MCP Protocol (stdio/SSE)
       ▼
[ yoraito-mcp Server ]
       │
       │ 2. Tool discovery / execution
       ▼
[ Tool Registry ]
       │
       │ 3. Route to appropriate tool
       ▼
[ Finance Tools (recon, evidence, lineage, etc.) ]
       │
       │ 4. Execute operation
       ▼
[ DuckDB Storage ]
       │
       │ 5. Store results
       ▼
[ MCP Response ]
       │
       │ 6. Return result to AI client
       ▼
[ AI Client ]
       │
       │ 7. Present to user
```

## Security & Data Compliance

- **Local-First:** All data stays on your machine. No cloud upload.
- **Zero Telemetry:** No usage data collected or transmitted.
- **No Cloud Dependency:** Works fully offline.
- **Data Ownership:** Parquet files are the single source of truth.
- **AI Boundary:** AI invokes tools. Code executes. No AI-generated results.
- **Credential Storage:** OS keychain for API tokens (QBO, Xero, etc.)

## MCP Tools

### Recon Tools
- `recon.ingest` — import source data
- `recon.match` — run matching engine
- `recon.exceptions` — list exceptions
- `recon.report` — generate reconciliation report
- `recon.export` — export evidence pack

### Evidence Tools
- `evidence.create_manifest` — create evidence manifest
- `evidence.hash` — hash source files
- `evidence.build_pack` — assemble evidence pack
- `evidence.verify` — verify evidence pack
- `evidence.export` — export evidence pack

### Lineage Tools
- `lineage.wrap` — wrap SQL query, record lineage
- `lineage.query` — query lineage for column/table
- `lineage.graph` — generate lineage graph
- `lineage.impact` — find downstream dependencies
- `lineage.export` — export lineage

### Covenant Tools
- `covenant.ingest_agreement` — parse credit agreement
- `covenant.calculate` — calculate all covenants
- `covenant.sensitivity` — run sensitivity analysis
- `covenant.report` — generate compliance certificate

### Model Diff Tools
- `modeldiff.compare` — diff two Excel/CSV models
- `modeldiff.summary` — get AI summary of changes
- `modeldiff.impact` — get impact analysis
- `modeldiff.export` — export diff report

### Sync Tools
- `sync.connect` — connect to QBO/Xero/Zoho
- `sync.pull` — pull data from source
- `sync.export` — export to Excel/Sheets/CSV
- `sync.lineage` — query data lineage
- `sync.schedule` — set up recurring sync

### Expense Tools
- `expenses.capture` — capture expense from receipt
- `expenses.categorize` — auto-categorize expense
- `expenses.approve` — route for approval
- `expenses.report` — generate expense reports

### Cap Table Tools
- `captable.add_stakeholder` — add stakeholder
- `captable.issue_grant` — issue equity grant
- `captable.model_scenario` — run dilution scenario
- `captable.report` — generate ownership summary

## Skills

All skills follow the SKILL.md format and are loaded by the AI client:

- `yoraito-recon.md` — reconciliation workflow
- `yoraito-evidence.md` — evidence pack workflow
- `yoraito-lineage.md` — data lineage workflow
- `yoraito-covenant.md` — covenant compliance workflow
- `yoraito-model-diff.md` — model diff workflow
- `yoraito-sync.md` — accounting sync workflow
- `yoraito-expenses.md` — expense management workflow
- `yoraito-captable.md` — cap table workflow

## Development Roadmap

### Phase 1: Core Server
- [ ] MCP server (stdio + SSE transport)
- [ ] Tool registry (register all finance tools)
- [ ] Skill loader (load SKILL.md files)
- [ ] Auth manager (OS keychain for credentials)

### Phase 2: Tool Integration
- [ ] Integrate recon tools
- [ ] Integrate evidence tools
- [ ] Integrate lineage tools
- [ ] Integrate covenant tools
- [ ] Integrate model diff tools
- [ ] Integrate sync tools
- [ ] Integrate expense tools
- [ ] Integrate cap table tools

### Phase 3: Skills
- [ ] Write all 8 SKILL.md files
- [ ] Test skills with Claude, Cursor, OpenCode
- [ ] Refine based on AI agent feedback

### Phase 4: Polish & Launch
- [ ] npm packaging (`npx yoraito-mcp`)
- [ ] README + documentation
- [ ] Demo video (install → use in Claude)
- [ ] Blog post
- [ ] Publish to GitHub + npm

## Success Metrics
- 1,000 GitHub stars in first month
- 100 active users (developers using it in AI clients)
- 10 blog posts / demo videos / community mentions
- Listed on MCP directories and awesome-mcp lists

## What We're NOT Building
- No accounting (use QBO/Xero for that)
- No ERP (that's yoraito-erp's job)
- No AI that calculates numbers (AI proposes, code executes)
- No cloud hosting (local-first)
- No per-user fees
- No mobile app (CLI + web first)
- No real-time collaboration (single-user first)

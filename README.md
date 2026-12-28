# RELAY-6 (`relay-6-research`)

<p align="center">
  <b>Resilient Evidence-Ledger Architecture for Long-Horizon Yield (6-Agent)</b><br/>
  <b>English</b> | <a href="./README_CN.md">简体中文</a>
</p>

Designed and maintained by [TKSBG](https://github.com/TKSBG) · [Project and credits](AUTHORS.md) · [Cite](CITATION.cff) · [MIT](LICENSE)

> **Stop losing research state every time a chat session times out.**
>
> **RELAY-6** is a universal, domain-agnostic long-horizon research skill built for **GPT Bot (invoking GPT-6.3 Astra / GPT-6.2 Astra)** as well as **Codex**, **Antigravity**, and **Claude Code**. It orchestrates **6 concurrent agents (1 main orchestrator + 5 parallel workers)** to iteratively model, compute, falsify, fork via TRIZ, and blind-audit each other across **24-hour+ (or infinitely resumable)** complex research projects — backed by a zero-dependency Python deterministic ledger and SHA-256 proof store.

---

## Why This Exists

Most AI research workflows break down after 20 minutes:
1. **Context rot & session timeouts**: Bots forget earlier math, repeat work, or force you to start over whenever a session expires or hits a limit.
2. **Hallucination vs. conservatism trap**: Free-form brainstorming invents physically impossible ideas; harsh critic loops kill every bold concept until only conservative legacy baselines remain.
3. **Echo-chamber self-review**: The same model context grades its own homework without independent falsification.

**RELAY-6 solves this by moving long-horizon memory, scheduling, anti-cheat accounting, and adversarial governance OUT of fragile chat context into a deterministic local state machine (`scripts/research_ledger.py`, Python 3.9+ stdlib only).**

AI bots become stateless, replaceable worker slots — letting you **continuously chain bots across sessions for 24h+ (or indefinitely)** on *any* scientific or engineering topic without losing a single proof, design version, or negative result.

---

## RELAY-6 Core Architecture

```mermaid
flowchart TD
    S["Seed Lanes (lanes/*.csv)"] --> Q["Ready Queue (next)"]
    Q --> W["Dispatch Worker Slot (start)"]
    W -->|Milestone file| P["proof (SHA-256 immutable snapshot)"]
    P --> W
    W -->|Verified / Scoped exclusion| D["done (release slot)"]
    W -->|Quantitative failure| F["fail (TRIZ Failure Card -> Dual Fork)"]
    F --> F1["Same-lane Physical Fix"]
    F --> F2["Cross-lane Alt Mechanism (avoid original worker)"]
    F1 --> Q
    F2 --> Q
    W -->|Missing data claim| B["block -> Fresh-Worker external_check"]
    B -->|Confirmed blocked| E["allow (mark external, keep other lanes running)"]
    B -->|Computable| R["reject (send back to queue)"]
    R --> Q
    D --> REP{"Unmet goal / idle lane?"}
    REP -->|Yes| RES["Auto-replenish from reserve.json / Adversarial unlock"]
    RES --> Q
```

### 7 Built-in Engineering Guardrails
1. **Infinite Cross-Session Bot Relay (`CHECKPOINT_*.zip`)**: Every ~2h (or before session limits), `pack` exports a verifiable checkpoint bundle with `checkpoint_hashes.json` (excluding bulky read-only `inputs/`). Upload it to any new session and resume cleanly via `verify.py --restore --core` → `audit` → `pause` → `next`.
2. **Single-Writer OS-Locked Ledger + N Concurrent Workers**: `MAIN` exclusively writes `run/state.json` (`.ledger.lock`); parallel workers write only to isolated `work/<LANE>/` folders and release their slots immediately upon delivery.
3. **Content-Addressed SHA-256 Proof Store**: Every `proof`, `done`, or `fail` requires a real non-empty artifact file in `work/`. Duplicate content hashes are automatically rejected.
4. **Proof-of-Work Union Clock**: Overlapping parallel worker intervals are merged (counted once); gaps exceeding the heartbeat cap (default 30 min) keep the artifact without counting idle time.
5. **Anti-Conservatism Failure Forking (`fail` + Offline TRIZ)**: Failures are never silently discarded. Agents query the bundled offline TRIZ knowledge pack (`39×39` contradiction matrix, `40` inventive principles, `23` cross-disciplinary physical effects), write a Failure Target Card, and automatically fork both a **physical fix** and an **alternative mechanism** (forced onto a different worker via `avoid`).
6. **Anti-Laziness External Block Check (`block` → `external_check`)**: Claiming "missing experimental data" automatically dispatches an independent worker to verify whether bounds or proxy analyses remain computable.
7. **Fresh-Worker Blind Audits (`R*`, `Z1`, `Z2`) & Tamper-Locked Final Gate**: Reviewers must be brand-new worker IDs never seen in `state.json`. Starting `Z1` hashes all of `work/final/`; any subsequent edit automatically invalidates prior approvals.

---

## Budget Presets

Control token and quota usage via `--preset` (customizable anytime in `project.json`):

| Preset | Stop Mode | Concurrency | Lanes | Best For |
|---|---|---|---|---|
| `lean` *(default)* | Milestone convergence | 1 Main + 3 Workers | `A, B, E, F` | Daily research, low quota burn, fast validation |
| `standard` | Milestone / 6h target | 1 Main + 4 Workers | `A, B, E, F` | Paper/patent breakthroughs with dual final gates `Z1/Z2` |
| `deep24h` | 24h net union clock + 18h adversarial unlock | 1 Main + 5 Workers | `A–F` | Full 24-hour adversarial deep research |

---

## Quick Start

### 1. Install as an Agent Skill (Antigravity / Codex / Claude Code)
```bash
git clone https://github.com/TKSBG/relay-6-long-horizon-research.git ~/.agents/skills/relay-6-research
```
Then simply tell your agent:
> *"Use the `relay-6-research` skill to launch a `lean` multi-agent research workspace on `<your topic>`."*

### 2. Scaffold Any Topic (or Export a ChatGPT / Codex Bot Starter ZIP)
Requires **Python 3.9+** (standard library only, zero `pip install`):

```bash
python scripts/scaffold_project.py \
  --id MY_TOPIC \
  --topic "Solid-State Electrolyte Interface Dendrite Suppression" \
  --goal "Derive governing chemo-mechanical equations, falsify naive coatings, and design a minimum testable cell." \
  --preset lean \
  --out "./my_topic_research" \
  --zip
```

This creates a self-contained workspace and `MY_TOPIC_lean_starter.zip` containing `project.json`, `lanes/*.csv`, `reserve.json`, `01_研究协议.md`, `research_ledger.py`, `verify.py`, offline `triz/`, `package_hashes.json`, plus ready-to-paste `00_START_PROMPT.txt` and `00_RESUME_PROMPT.txt`.

### 3. Infinite Cross-Session Run on ChatGPT Bot / Codex
1. **Start**: Upload `MY_TOPIC_lean_starter.zip` and paste `00_START_PROMPT.txt`.
2. **Checkpoint**: Every ~2 hours (or before hitting limits), download `exports/MY_TOPIC_CHECKPOINT_*.zip`.
3. **Resume indefinitely**: Open a fresh session, upload the latest `CHECKPOINT_*.zip`, and paste `00_RESUME_PROMPT.txt`.

---

## Repository Structure

```text
relay-6-research/
├── SKILL.md                           # Agent Skill entrypoint (YAML frontmatter + runbook)
├── README.md                          # English documentation
├── README_CN.md                       # Chinese documentation (简体中文)
├── LICENSE                            # MIT License
├── scripts/
│   ├── research_ledger.py             # Deterministic multi-agent state machine (Python stdlib)
│   ├── scaffold_project.py            # Universal topic scaffolder & starter-zip bundler
│   └── verify.py                      # SHA-256 manifest & checkpoint verifier
├── references/
│   ├── protocol_template.md           # First-Principles + FBS + TRIZ + Uzzi 90/10 protocol
│   └── chatgpt_bot_adapter.md         # ChatGPT/Codex 24h cross-session adaptation guide
└── resources/
    └── triz/
        ├── lookup.py                  # Offline CLI for TRIZ matrix, principles & physical effects
        └── triz_knowledge_pack.json   # 39×39 contradiction matrix, 40 principles, 23 effects
```

---

## Acknowledgments & License

- Offline TRIZ matrix & inventive principles pack incorporates open-source engineering TRIZ data inspired by `TRIZ-Agents`, `Heinrich-The-Inventing-Machine`, and `AutoTRIZ`, extended with cross-disciplinary physical effects.
- Released under the [MIT License](./LICENSE).

---
name: relay-6-research
description: >-
  Universal multi-agent long-horizon autonomous research & innovation framework that nests
  any scientific or engineering topic into a deterministic ledger, supports ChatGPT/Codex
  24-hour cross-session bot runs, and enforces First-Principles deconstruction, quantitative
  Python hard-calc gates, TRIZ failure-forking, blind independent audits, and SHA-256
  checkpoints. Use when the user wants to launch a long-running multi-agent research project,
  package any topic into a ChatGPT/Codex long-run starter zip, resume a checkpointed research
  session, or run rigorous iterative innovation with anti-hallucination and anti-conservatism
  guardrails.
---

# RELAY-6: Long-Horizon Multi-Agent Research Engine (`relay-6-research`)

Designed and maintained by [TKSBG](https://github.com/TKSBG) · [RELAY-6](https://github.com/TKSBG/relay-6-long-horizon-research) · [MIT](LICENSE) · [Credits](AUTHORS.md)

A domain-agnostic research orchestration skill that turns any multi-agent LLM host (**Antigravity**, **Codex**, **ChatGPT Bot**, or **Claude Code**) into a disciplined, resumable, self-replenishing research system for **any topic**.

Core principle: **Never rely on fragile chat context for long-horizon state.** Offload task scheduling, cryptographic proof tracking, non-overlapping time accounting, failure-forking, independent blind audits, and cross-session checkpoints to the deterministic Python stdlib state machine [`scripts/research_ledger.py`](./scripts/research_ledger.py).

---

## Step 1: Choose Budget Preset & Scaffold Any Topic

Before starting, pick a budget preset based on the user's quota and depth needs:

| Preset | Stop Mode | Concurrency | Lanes | Best For |
|---|---|---|---|---|
| `lean` *(default)* | Milestone convergence | 1 Main + 3 Workers | `A, B, E, F` | Daily research, low quota burn, fast validation |
| `standard` | Milestone / 6h target | 1 Main + 4 Workers | `A, B, E, F` | Serious paper/patent breakthrough with dual final gates `Z1/Z2` |
| `deep24h` | 24h net union clock + 18h adversarial unlock | 1 Main + 5 Workers | `A–F` | Full-scale 24h autonomous deep dive (PN G3 full protocol) |

Run the scaffolder to generate a self-contained project directory (and optional `.zip` for ChatGPT/Codex upload):

```bash
python scripts/scaffold_project.py \
  --id MY_TOPIC \
  --topic "Your Research Topic" \
  --goal "Core scientific/engineering question and quantitative criteria" \
  --preset lean \
  --out "./my_topic_research" \
  --zip
```
*(Run from this skill's directory, e.g. `~/.agents/skills/relay-6-research/`.)*

> Customize `lanes/*.csv`, `reserve.json`, and `project.json` in the generated directory before `init` if the topic needs domain-specific lanes, benchmarks, or model-tier allowlists.

---

## Step 2: Operating Mode

### Mode A — Run Directly in Antigravity / Codex / Claude Code
1. Enter the scaffolded project directory and verify integrity:
   ```bash
   python verify.py --core
   python research_ledger.py init
   python research_ledger.py next
   ```
2. **Orchestrator (`MAIN`)** exclusively runs `research_ledger.py` (protected by OS file lock `.ledger.lock`) and owns Lane `A`.
3. Spawn parallel subagents (via `invoke_subagent` in Antigravity or worker instances in Codex) for Lanes `B–F`, respecting `max_sub_workers` in `project.json`.
   - Give each worker only its task card (`python research_ledger.py show <TID>`) and its isolated output folder `work/<LANE>/`.
   - Keep `E01a` **blind** (do not expose legacy designs until `E01a` is finished).
4. **Enforce the 5 Research Guardrails** (full details in [`references/protocol_template.md`](./references/protocol_template.md)):
   - **Deconstruct first**: FBS 5 layers (`Purpose / Function Verbs / Medium / Mechanism / Space-Time Boundary`) + First-Principles governing equations.
   - **Real proof files**: Every `proof`, `done`, or `fail` must reference a newly created non-empty file inside `work/`. Identical SHA-256 content is rejected.
   - **Never discard on failure — fork via TRIZ**: When a quantitative check fails, run `python triz/lookup.py` (contradiction matrix, 40 principles, 23 physical effects), write a 《死穴靶点卡》 (`templates/failure_card.md`), and call:
     ```bash
     python research_ledger.py fail <TID> <file_rel_to_work> "<failure_reason>" "<physical_fix_task>" "<alternative_mechanism_task>"
     ```
     This automatically keeps the negative result and forks two new tasks (the alternative mechanism forces a different worker via `avoid`).
   - **Verify external blocks**: Calling `block` automatically spawns an `external_check` task for an independent fresh worker so the agent cannot quit prematurely on "missing data".
   - **Fresh-worker blind audits & final gates**: Periodic `R*` reviews and final gates `Z1`/`Z2` require workers that have **never appeared in `state.json` history**, and lock `work/final/` via `final_hash`.
5. **Checkpoint every ~2 hours or before session limits**:
   ```bash
   python research_ledger.py tables
   python research_ledger.py audit
   python research_ledger.py pack
   ```
   Hand the generated `exports/<ID>_CHECKPOINT_*.zip` to the user.

### Mode B — Export & Run on ChatGPT Bot / Codex Long-Run
1. Run `scaffold_project.py` with `--zip` to generate `<ID>_<preset>_starter.zip`.
2. Upload the `.zip` to ChatGPT / Codex and paste the generated `00_START_PROMPT.txt`.
3. When a session nears timeout or quota limit, download the latest `exports/<ID>_CHECKPOINT_*.zip`. In a new session, upload it and paste `00_RESUME_PROMPT.txt`.
4. Read [`references/chatgpt_bot_adapter.md`](./references/chatgpt_bot_adapter.md) for platform-specific quota control, model tiering (`flexible` / `tiered` / `strict`), and cross-session recovery checks.

---

## Step 3: Essential Ledger Commands Quick Reference

| Command | Purpose |
|---|---|
| `init` / `next` / `show <TID>` | Initialize ledger (once), inspect next actions (`run/NEXT.txt`), view task details |
| `start <TID> <WORKER> <REQ_MODEL> <ACTUAL_MODEL>` | Claim a slot (`MAIN` or unique worker ID; use `unreported` if actual model not echoed) |
| `version <LANE> <VID> <PARENTS_OR_-> <FILE> "<TITLE>"` | Register a design/hypothesis version into the DAG lineage |
| `proof <TID> <FILE> "<NOTE>"` | Record an incremental milestone artifact (resets 30-min heartbeat clock) |
| `done <TID> <FILE> "<CONCLUSION>"` | Complete a task and release the worker slot |
| `fail <TID> <FILE> "<WHY>" "<FIX_Q>" "<ALT_Q>"` | Mark negative result & auto-fork physical fix + alternative mechanism |
| `block <TID> <FILE> "<MISSING>"` | Mark waiting & spawn independent `external_check` |
| `allow` / `approve` / `reject` | Adjudicate `external_check`, `review`, or `final` (`Z1`/`Z2`) |
| `add <LANE> <PARENT_OR_-> "<Q>"` / `revive <TID> "<EVIDENCE>"` | Dynamically add targeted follow-up or revive an earlier negative/external task |
| `pause "<WHY>"` / `interrupt <TID> "<WHY>"` / `cut <START_UTC> <END_UTC> "<WHY>"` | Release dead slots on resume or deduct idle time |
| `tables` / `audit` / `gate` / `close` / `pack` | Export CSV indices, full event-replay audit, open `Z1/Z2`, close project, export verifiable ZIP |

---

## References & Bundled Assets
- [`references/protocol_template.md`](./references/protocol_template.md) — Universal multi-agent research & innovation protocol (First-Principles + FBS + TRIZ + Uzzi 90/10).
- [`references/chatgpt_bot_adapter.md`](./references/chatgpt_bot_adapter.md) — ChatGPT / Codex 24-hour bot adaptation, model tiering, and cross-session resume runbook.
- [`scripts/research_ledger.py`](./scripts/research_ledger.py) — Deterministic Python stdlib state machine.
- [`scripts/scaffold_project.py`](./scripts/scaffold_project.py) — Universal project & starter-zip generator.
- [`scripts/verify.py`](./scripts/verify.py) — SHA-256 integrity verifier.
- [`resources/triz/lookup.py`](./resources/triz/lookup.py) & [`resources/triz/triz_knowledge_pack.json`](./resources/triz/triz_knowledge_pack.json) — Offline 39×39 contradiction matrix, 40 inventive principles, and 23 cross-disciplinary physical effects.

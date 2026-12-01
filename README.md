# Infographie Student AI Team (`infographie-team`)

An execution-first multi-agent system built on **Google ADK 2.x** (`gemini-4-neon`) and **Antigravity Skills** for a Graphic Design (*Infographie*) student in tool-mastery mode.

## What It Solves

- **Eliminates Kick & YouTube drift** during peak evening risk windows (`20:00–23:30`) with hard browser cutoffs and structured daily execution blocks.
- **Replaces passive tutorial binges** with a strict ratio: **`≥65%` hands-on Adobe Illustrator practice** and **`≤30%` passive study** using verified official Adobe documentation.
- **Enforces quality automatically** via a 4-agent graph (**Lead → Curator ∥ Planner → Join → Checker** with a max 2-round fix loop) and a **Human-in-the-Loop** approval pause before locking any daily plan.
- **Tracks weekly consistency** via `team_state/runs.jsonl` and a Sunday `19:00` weekly improvement loop.

---

## Install in 3 Steps

1. **Clone the repository**
   ```bash
   git clone https://github.com/<your-username>/infographie-team.git
   cd infographie-team
   ```

2. **Create a virtual environment & install dependencies**
   ```bash
   python -m venv .venv
   .venv\Scripts\activate        # Windows (macOS/Linux: source .venv/bin/activate)
   pip install -r requirements.txt
   ```

3. **Set your Gemini API key** (via environment variable — never hardcode it)
   ```powershell
   # Windows PowerShell (persistent user env var)
   [Environment]::SetEnvironmentVariable("GEMINI_API_KEY", "YOUR_API_KEY", "User")
   ```
   *(Or on macOS/Linux: `export GEMINI_API_KEY="YOUR_API_KEY"`)*

---

## Run the Team

```bash
python run.py
```

Run the unit test suite (verifies parallel fan-out, `JoinNode`, 2-round Checker loop cap, HITL pause/resume, and JSONL logging):

```bash
python -m unittest discover -s tests
```

---

## Project Structure

- `.agents/skills/` — Antigravity skills (`infographie-lead`, `infographie-curator`, `infographie-planner`, `infographie-checker`)
- `infographie_team/` — Python ADK 2.x `Workflow` graph (`workflow.py`, `prompts.py`, `schemas.py`)
- `plans/` — Approved daily drills and the 30-day pro fast-track execution program
- `team_state/` — Persistent team memory (`memory.md`) and run logs (`runs.jsonl`)
- `tests/` — Workflow graph unit tests

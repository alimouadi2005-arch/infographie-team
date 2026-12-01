"""ADK 2.x declarative Workflow graph for the Infographie Student Agent Team.

Uses google.adk.workflow (Workflow, JoinNode, START, DEFAULT_ROUTE) and
RequestInput for Human-in-the-Loop approval. Zero deprecated SequentialAgent,
ParallelAgent, or LoopAgent wrappers.
"""

from __future__ import annotations

from datetime import date
import json
from pathlib import Path
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.context import Context
from google.adk.events.event import Event
from google.adk.events.request_input import RequestInput
from google.adk.tools import google_search
from google.adk.workflow import DEFAULT_ROUTE, JoinNode, START, Workflow
from google.genai import types

from .prompts import CHECKER_INSTRUCTION, CURATOR_INSTRUCTION, PLANNER_INSTRUCTION
from .schemas import CheckerScorecard, MissionBrief

MODEL_ID = "gemini-4-neon"
MAX_QUALITY_ROUNDS = 2


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _read_memory(root: Path) -> str:
    mem_path = root / "team_state" / "memory.md"
    if mem_path.exists():
        return mem_path.read_text(encoding="utf-8").strip()
    return "No prior team memory found."


def _skip_if_clean(branch: str):
    """Skip re-running an LlmAgent during Checker retry if its branch passed."""

    def _callback(callback_context: CallbackContext) -> types.Content | None:
        round_num = int(callback_context.state.get("round", 0))
        if round_num == 0:
            return None
        fixes = callback_context.state.get(f"fix_{branch}", [])
        if fixes:
            return None
        cached_key = "curator_pack" if branch == "curator" else "planner_sheet"
        cached = callback_context.state.get(cached_key)
        if cached:
            return types.Content(role="model", parts=[types.Part(text=str(cached))])
        return None

    return _callback


def build_default_curator() -> LlmAgent:
    return LlmAgent(
        name="Curator",
        model=MODEL_ID,
        description="Finds 2-3 verified beginner-to-intermediate Adobe tutorials within watch budget.",
        instruction=(
            CURATOR_INSTRUCTION
            + "\n\nMission Brief:\n{mission_brief?}\n\nChecker Fixes (if any):\n{fix_curator?}"
        ),
        tools=[google_search],
        output_key="curator_pack",
        before_agent_callback=_skip_if_clean("curator"),
    )


def build_default_planner() -> LlmAgent:
    return LlmAgent(
        name="Planner",
        model=MODEL_ID,
        description="Builds time-blocked schedule, Kick/YouTube guardrails, and hands-on Adobe drill.",
        instruction=(
            PLANNER_INSTRUCTION
            + "\n\nMission Brief:\n{mission_brief?}\n\nChecker Fixes (if any):\n{fix_planner?}"
        ),
        output_key="planner_sheet",
        before_agent_callback=_skip_if_clean("planner"),
    )


def build_default_checker() -> LlmAgent:
    return LlmAgent(
        name="Checker",
        model=MODEL_ID,
        description="Scores joined draft against done-well criteria and outputs CheckerScorecard.",
        instruction=(
            CHECKER_INSTRUCTION
            + "\n\nMission Brief:\n{mission_brief?}\n\nJoined Draft:\n{joined_draft?}"
        ),
        output_schema=CheckerScorecard,
        output_key="checker_scorecard",
    )


def build_workflow(
    *,
    root_dir: Path | None = None,
    curator_node: Any = None,
    planner_node: Any = None,
    checker_node: Any = None,
) -> Workflow:
    """Build and validate the ADK 2.x Infographie Student Team Workflow graph."""
    base_dir = root_dir or _project_root()

    def lead_brief(ctx: Context, node_input: Any) -> dict[str, Any]:
        """[Lead] Read memory.md and build the structured MissionBrief."""
        payload: dict[str, Any] = {}
        raw_input = node_input
        if hasattr(raw_input, "parts") and raw_input.parts:
            raw_input = "".join(
                p.text for p in raw_input.parts if getattr(p, "text", None)
            )
        if isinstance(raw_input, dict):
            payload = raw_input
        elif isinstance(raw_input, str) and raw_input.strip():
            try:
                payload = json.loads(raw_input)
            except json.JSONDecodeError:
                payload = {"topic": raw_input}

        total_minutes = int(payload.get("total_minutes", 120))
        brief = MissionBrief(
            date=str(payload.get("date", date.today().isoformat())),
            software=str(payload.get("software", "Adobe Illustrator")),
            topic=str(payload.get("topic", "Pen Tool & Bezier curves")),
            time_window=str(payload.get("time_window", "18:00-20:00")),
            total_minutes=total_minutes,
            max_watch_minutes=int(total_minutes * 0.30),
            min_practice_minutes=int(total_minutes * 0.65),
            risk_window=str(payload.get("risk_window", "20:00-23:30")),
            memory_summary=_read_memory(base_dir),
        )
        ctx.state["mission_brief"] = brief.model_dump()
        ctx.state["round"] = 0
        ctx.state["fix_curator"] = []
        ctx.state["fix_planner"] = []
        ctx.state["node_trace"] = [
            {"node": "Lead:Brief", "round": 0, "output": brief.model_dump()}
        ]
        return brief.model_dump()

    curator = curator_node or build_default_curator()
    planner = planner_node or build_default_planner()
    join_branches = JoinNode(name="JoinBranches")

    def lead_join(ctx: Context, node_input: Any) -> str:
        """[Lead] Merge Curator and Planner outputs into one joined draft."""
        joined_map = node_input if isinstance(node_input, dict) else {}
        curator_text = str(
            joined_map.get(getattr(curator, "name", "Curator"))
            or ctx.state.get("curator_pack", "")
        )
        planner_text = str(
            joined_map.get(getattr(planner, "name", "Planner"))
            or ctx.state.get("planner_sheet", "")
        )
        ctx.state["curator_pack"] = curator_text
        ctx.state["planner_sheet"] = planner_text

        round_num = int(ctx.state.get("round", 0))
        brief = ctx.state.get("mission_brief", {})
        joined_md = (
            f"# Daily Infographie Execution Plan ({brief.get('date', '')})\n"
            f"- **Software:** {brief.get('software', '')}\n"
            f"- **Skill Target:** {brief.get('topic', '')}\n"
            f"- **Window:** {brief.get('time_window', '')} "
            f"(Watch <= {brief.get('max_watch_minutes')} min | "
            f"Adobe Practice >= {brief.get('min_practice_minutes')} min)\n"
            f"- **Kick/YouTube Risk Window:** {brief.get('risk_window', '')}\n\n"
            f"## Curated Student Resources\n{curator_text}\n\n"
            f"## Schedule, Guardrails & Adobe Drill\n{planner_text}\n"
        )
        ctx.state["joined_draft"] = joined_md
        trace = list(ctx.state.get("node_trace", []))
        trace.append(
            {
                "node": "Lead:Join",
                "round": round_num,
                "curator_chars": len(curator_text),
                "planner_chars": len(planner_text),
            }
        )
        ctx.state["node_trace"] = trace
        return joined_md

    checker = checker_node or build_default_checker()

    def checker_router(ctx: Context, node_input: Any):
        """[Checker Router] Enforce <= 2 fix rounds before routing to HITL approval."""
        raw = ctx.state.get("checker_scorecard") or node_input
        if isinstance(raw, CheckerScorecard):
            card = raw
        elif isinstance(raw, dict):
            card = CheckerScorecard.model_validate(raw)
        elif isinstance(raw, str):
            card = CheckerScorecard.model_validate_json(raw)
        else:
            card = CheckerScorecard(
                score=0,
                verdict="FAIL",
                time_ratio_ok=False,
                links_verified_ok=False,
                guardrails_ok=False,
                drill_fit_ok=False,
                cohesive_join_ok=False,
                fix_planner=["Checker returned unparseable output; regenerate schedule."],
                summary="Unparseable checker output.",
            )

        round_num = int(ctx.state.get("round", 0))
        ctx.state["checker_scorecard"] = card.model_dump()
        trace = list(ctx.state.get("node_trace", []))
        trace.append(
            {"node": "Checker", "round": round_num, "scorecard": card.model_dump()}
        )
        ctx.state["node_trace"] = trace

        if card.verdict == "FAIL" and round_num < MAX_QUALITY_ROUNDS:
            ctx.state["round"] = round_num + 1
            ctx.state["fix_curator"] = card.fix_curator
            ctx.state["fix_planner"] = card.fix_planner
            yield Event(route="fix_loop", output="fix_loop")
            return

        ctx.state["fix_curator"] = []
        ctx.state["fix_planner"] = []
        ctx.state["escalated_with_issues"] = card.verdict == "FAIL"
        yield Event(route="approve", output="approve")

    def approval_gate(ctx: Context, node_input: Any):
        """[Approve] Human-in-the-loop pause before saving plan or logging run."""
        scorecard = ctx.state.get("checker_scorecard", {})
        escalated = bool(ctx.state.get("escalated_with_issues", False))
        status_line = (
            "ESCALATED AFTER 2 ROUNDS (unresolved issues remain)"
            if escalated
            else "CHECKER APPROVED"
        )
        yield RequestInput(
            interrupt_id="plan_approval",
            message=(
                f"[{status_line} | Score: {scorecard.get('score', '?')}/10]\n"
                "Approve to lock today's plan and append to runs.jsonl? "
                'Respond with {"approved": true} or {"approved": false, "notes": "..."}'
            ),
            payload={
                "scorecard": scorecard,
                "escalated": escalated,
                "joined_draft": ctx.state.get("joined_draft", ""),
            },
        )

    def persist_run(ctx: Context, node_input: Any) -> dict[str, Any]:
        """[RunLog] Persist approved Markdown plan and append JSONL log entry."""
        decision = node_input if isinstance(node_input, dict) else {"approved": True}
        approved = bool(decision.get("approved", True))
        brief = ctx.state.get("mission_brief", {})
        scorecard = ctx.state.get("checker_scorecard", {})
        rounds_used = int(ctx.state.get("round", 0))

        plans_dir = base_dir / "plans"
        state_dir = base_dir / "team_state"
        plans_dir.mkdir(parents=True, exist_ok=True)
        state_dir.mkdir(parents=True, exist_ok=True)

        plan_file = ""
        if approved:
            target = plans_dir / f"{brief.get('date', date.today().isoformat())}.md"
            target.write_text(str(ctx.state.get("joined_draft", "")), encoding="utf-8")
            plan_file = str(target)

        log_entry = {
            "date": brief.get("date", date.today().isoformat()),
            "software": brief.get("software", ""),
            "topic": brief.get("topic", ""),
            "score": scorecard.get("score", 0),
            "verdict": scorecard.get("verdict", "FAIL"),
            "rounds_used": rounds_used,
            "approved": approved,
            "plan_file": plan_file,
            "notes": decision.get("notes", ""),
        }
        runs_path = state_dir / "runs.jsonl"
        with runs_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(log_entry, ensure_ascii=False) + "\n")

        ctx.state["final_log"] = log_entry
        return log_entry

    return Workflow(
        name="infographie_student_team",
        edges=[
            (START, lead_brief),
            (lead_brief, (curator, planner)),
            (curator, join_branches),
            (planner, join_branches),
            (join_branches, lead_join),
            (lead_join, checker),
            (checker, checker_router),
            (
                checker_router,
                {
                    "fix_loop": (curator, planner),
                    "approve": approval_gate,
                    DEFAULT_ROUTE: approval_gate,
                },
            ),
            (approval_gate, persist_run),
        ],
    )

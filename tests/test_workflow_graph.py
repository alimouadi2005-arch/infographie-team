"""Verify ADK 2.x Workflow graph structure, fan-out/JoinNode, 2-round loop cap, and HITL pause."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from google.adk.agents.context import Context
from google.adk.runners import Runner
from google.adk.sessions.in_memory_session_service import InMemorySessionService
from google.genai import types

from infographie_team.schemas import CheckerScorecard
from infographie_team.workflow import MODEL_ID, build_workflow


class WorkflowGraphTests(unittest.TestCase):
    def test_parallel_join_two_round_loop_cap_and_hitl_approval(self) -> None:
        self.assertEqual(MODEL_ID, "gemini-4-neon")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "team_state").mkdir(parents=True)
            (root / "team_state" / "memory.md").write_text(
                "Student Illustrator beginner-to-intermediate.", encoding="utf-8"
            )

            calls = {"Curator": 0, "Planner": 0, "Checker": 0}

            def stub_curator(ctx: Context, node_input):
                if int(ctx.state.get("round", 0)) > 0 and not ctx.state.get("fix_curator"):
                    return ctx.state["curator_pack"]
                calls["Curator"] += 1
                return f"Curator pack v{calls['Curator']}"

            def stub_planner(ctx: Context, node_input):
                if int(ctx.state.get("round", 0)) > 0 and not ctx.state.get("fix_planner"):
                    return ctx.state["planner_sheet"]
                calls["Planner"] += 1
                return f"Planner drill v{calls['Planner']}"

            def stub_checker(ctx: Context, node_input):
                calls["Checker"] += 1
                # Fail every round so we prove the cap stops at Round 2 (3 total checks: 0, 1, 2)
                card = CheckerScorecard(
                    score=6,
                    verdict="FAIL",
                    time_ratio_ok=True,
                    links_verified_ok=True,
                    guardrails_ok=False,
                    drill_fit_ok=True,
                    cohesive_join_ok=True,
                    fix_curator=[],
                    fix_planner=["Tighten Kick blocker action"],
                    summary="Needs tighter blocker rule.",
                )
                ctx.state["checker_scorecard"] = card.model_dump()
                return card.model_dump()

            stub_curator.__name__ = "Curator"
            stub_planner.__name__ = "Planner"
            stub_checker.__name__ = "Checker"

            wf = build_workflow(
                root_dir=root,
                curator_node=stub_curator,
                planner_node=stub_planner,
                checker_node=stub_checker,
            )

            async def run_test():
                session_service = InMemorySessionService()
                runner = Runner(
                    app_name="test_app",
                    node=wf,
                    session_service=session_service,
                    auto_create_session=True,
                )
                msg = types.Content(
                    role="user",
                    parts=[
                        types.Part(
                            text=json.dumps(
                                {
                                    "date": "2026-11-27",
                                    "software": "Adobe Illustrator",
                                    "topic": "Pen Tool & Bezier curves",
                                    "time_window": "18:00-20:00",
                                    "total_minutes": 120,
                                    "risk_window": "20:00-23:30",
                                }
                            )
                        )
                    ],
                )
                interrupt_id = None
                inv_id = None
                async for ev in runner.run_async(
                    user_id="u1", session_id="s1", new_message=msg
                ):
                    inv_id = ev.invocation_id or inv_id
                    for fc in ev.get_function_calls():
                        if fc.name == "adk_request_input":
                            interrupt_id = fc.id or fc.args["interruptId"]

                self.assertIsNotNone(interrupt_id, "HITL RequestInput pause must trigger")
                # Curator only ran once because fix_curator was empty; Planner ran 3 times (0, 1, 2)
                self.assertEqual(calls["Curator"], 1)
                self.assertEqual(calls["Planner"], 3)
                self.assertEqual(calls["Checker"], 3)

                resume_msg = types.Content(
                    role="user",
                    parts=[
                        types.Part(
                            function_response=types.FunctionResponse(
                                id=interrupt_id,
                                name="adk_request_input",
                                response={"approved": True, "notes": "Accepted after escalation"},
                            )
                        )
                    ],
                )
                final_outputs = []
                async for ev in runner.run_async(
                    user_id="u1",
                    session_id="s1",
                    invocation_id=inv_id,
                    new_message=resume_msg,
                ):
                    if ev.output:
                        final_outputs.append(ev.output)

                self.assertTrue((root / "plans" / "2026-11-27.md").exists())
                runs = (root / "team_state" / "runs.jsonl").read_text(encoding="utf-8").splitlines()
                self.assertEqual(len(runs), 1)
                entry = json.loads(runs[0])
                self.assertEqual(entry["rounds_used"], 2)
                self.assertTrue(entry["approved"])
                self.assertTrue(len(final_outputs) >= 1)

            asyncio.run(run_test())


if __name__ == "__main__":
    unittest.main()

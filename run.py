"""One-command CLI runner for the Infographie Student Agent Team (ADK 2.x)."""

from __future__ import annotations

import argparse
import asyncio
from datetime import date
import json
import os
from pathlib import Path
import sys

from google.adk.runners import Runner
from google.adk.sessions.in_memory_session_service import InMemorySessionService
from google.genai import types

from infographie_team.workflow import MODEL_ID, build_workflow


def _require_api_key() -> None:
    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
        return
    print(
        "ERROR: GEMINI_API_KEY is not set in your environment.\n"
        "Set it locally in PowerShell (never paste keys in chat):\n"
        '  $env:GEMINI_API_KEY = "YOUR_API_KEY"\n'
        "Or persistently for your user account:\n"
        '  [Environment]::SetEnvironmentVariable("GEMINI_API_KEY", "YOUR_API_KEY", "User")',
        file=sys.stderr,
    )
    sys.exit(1)


async def _run_team(args: argparse.Namespace) -> None:
    _require_api_key()
    root_dir = Path(__file__).resolve().parent
    workflow = build_workflow(root_dir=root_dir)
    session_service = InMemorySessionService()

    runner = Runner(
        app_name="infographie_student_team",
        node=workflow,
        session_service=session_service,
        auto_create_session=True,
    )

    payload = {
        "date": args.date,
        "software": args.software,
        "topic": args.topic,
        "time_window": f"{args.start}-{args.end}",
        "total_minutes": args.minutes,
        "risk_window": args.risk,
    }
    initial_msg = types.Content(
        role="user", parts=[types.Part(text=json.dumps(payload))]
    )

    user_id = "student"
    session_id = f"run-{args.date}"
    interrupt_id = "plan_approval"
    inv_id = None

    print(f"=== Running Infographie Team ({MODEL_ID}) ===")
    async for event in runner.run_async(
        user_id=user_id, session_id=session_id, new_message=initial_msg
    ):
        inv_id = event.invocation_id or inv_id
        if event.author:
            print(f"[{event.author}]")
        if event.output:
            print(event.output)
        for fc in event.get_function_calls():
            if fc.name == "adk_request_input" and fc.args:
                interrupt_id = fc.id or fc.args.get("interruptId", "plan_approval")
                print("\n--- HUMAN APPROVAL REQUIRED ---")
                print(fc.args.get("message", "Approve plan?"))

    choice = "y" if args.auto_approve else input("\nApprove and log run? [y/N]: ").strip().lower()
    approved = choice in ("y", "yes")
    resume_msg = types.Content(
        role="user",
        parts=[
            types.Part(
                function_response=types.FunctionResponse(
                    id=interrupt_id,
                    name="adk_request_input",
                    response={"approved": approved},
                )
            )
        ],
    )
    async for event in runner.run_async(
        user_id=user_id,
        session_id=session_id,
        invocation_id=inv_id,
        new_message=resume_msg,
    ):
        if event.output:
            print("\n=== Final Log ===")
            print(event.output)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the Infographie Student Agent Team (ADK 2.x + Gemini 4 Neon)."
    )
    parser.add_argument("--date", default=date.today().isoformat(), help="Plan date YYYY-MM-DD")
    parser.add_argument("--software", default="Adobe Illustrator", help="Target Adobe app")
    parser.add_argument("--topic", default="Pen Tool & Bezier curves", help="Skill drill topic")
    parser.add_argument("--start", default="18:00", help="Session start HH:MM")
    parser.add_argument("--end", default="20:00", help="Session end HH:MM")
    parser.add_argument("--minutes", type=int, default=120, help="Total study minutes")
    parser.add_argument("--risk", default="20:00-23:30", help="Kick/YouTube risk window")
    parser.add_argument(
        "--auto-approve",
        action="store_true",
        help="Skip interactive prompt and approve immediately",
    )
    args = parser.parse_args()
    asyncio.run(_run_team(args))


if __name__ == "__main__":
    main()

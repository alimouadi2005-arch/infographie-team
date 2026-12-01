"""Pydantic schemas for the Infographie Student Agent Team."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class MissionBrief(BaseModel):
    """Structured brief emitted by Lead before parallel fan-out."""

    date: str
    software: str
    topic: str
    level: str = "Beginner-to-Intermediate"
    time_window: str
    total_minutes: int
    max_watch_minutes: int
    min_practice_minutes: int
    risk_window: str
    memory_summary: str


class CheckerScorecard(BaseModel):
    """Structured output returned by Checker."""

    score: int = Field(ge=0, le=10)
    verdict: Literal["PASS", "FAIL"]
    time_ratio_ok: bool
    links_verified_ok: bool
    guardrails_ok: bool
    drill_fit_ok: bool
    cohesive_join_ok: bool
    fix_curator: list[str] = Field(default_factory=list)
    fix_planner: list[str] = Field(default_factory=list)
    summary: str

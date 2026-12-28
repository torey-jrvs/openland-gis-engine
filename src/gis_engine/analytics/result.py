"""Standard result object returned by every analytic."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class AnalyticResult:
    task_id: str
    name: str
    status: str  # ok, skipped, stub, error
    summary: str
    metrics: dict[str, Any] = field(default_factory=dict)
    assumptions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    outputs: dict[str, str] = field(default_factory=dict)
    tables: dict[str, list[dict[str, Any]]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "name": self.name,
            "status": self.status,
            "summary": self.summary,
            "metrics": self.metrics,
            "assumptions": self.assumptions,
            "warnings": self.warnings,
            "outputs": self.outputs,
            "tables": self.tables,
        }


def skipped(task_id: str, name: str, reason: str, assumptions: list[str] | None = None) -> AnalyticResult:
    return AnalyticResult(
        task_id=task_id,
        name=name,
        status="skipped",
        summary=reason,
        assumptions=assumptions or [],
        warnings=[reason],
    )


def stub(task_id: str, name: str, reason: str, needed: list[str]) -> AnalyticResult:
    return AnalyticResult(
        task_id=task_id,
        name=name,
        status="stub",
        summary=reason,
        assumptions=["This task is registered so later work can plug in without changing the CLI."],
        warnings=[reason],
        metrics={"needed_inputs": needed, "implemented": False},
    )

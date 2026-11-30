"""Explanation-based action-priority rules and durable SQLite storage."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator
from uuid import uuid4

from planner import Action, TABLE, normalize_blocks, normalize_stacks, state_from_stacks


def learn_rules(
    blocks: list[str],
    initial: Any,
    goal: Any,
    plan: list[dict[str, str | None]],
) -> list[dict[str, Any]]:
    """Generalize goal-achieving final placements from a successful plan."""
    names = normalize_blocks(blocks)
    normalize_stacks(initial, names, "Initial configuration")
    goal_stacks = normalize_stacks(goal, names, "Goal configuration")
    goal_state = state_from_stacks(goal_stacks, names)
    positions = {name: index for index, name in enumerate(names)}
    learned: dict[str, dict[str, Any]] = {}

    for index, raw_action in enumerate(plan):
        action = Action(
            str(raw_action.get("name", "")).upper(),
            str(raw_action.get("block", "")).upper(),
            str(raw_action["target"]).upper() if raw_action.get("target") else None,
        )
        if action.name not in ("STACK", "PLACE") or action.block not in positions:
            continue
        block_index = positions[action.block]
        desired = goal_state[block_index]
        actual = positions.get(action.target, None) if action.target else TABLE
        if desired != actual:
            continue
        moved_again = any(
            str(later.get("block", "")).upper() == action.block
            and str(later.get("name", "")).upper() in ("PICK", "UNSTACK", "STACK", "PLACE")
            for later in plan[index + 1 :]
        )
        if moved_again:
            continue

        action_name = action.name
        conditions = (
            [
                "A block is being held",
                "The goal requires this block on a clear block",
            ]
            if action_name == "STACK"
            else [
                "A block is being held",
                "The goal requires this block on the table",
            ]
        )
        if action_name == "STACK":
            conditions.append("The target block is clear")
        learned[action_name] = {
            "id": f"ebl-{action_name.lower()}",
            "name": (
                "Goal-directed stacking"
                if action_name == "STACK"
                else "Goal-directed table placement"
            ),
            "action": action_name,
            "conditions": conditions,
            "explanation": (
                "From the successful plan, generalize the final placement: when a "
                "held block's goal is to rest on a clear block, prioritize STACK."
                if action_name == "STACK"
                else "From the successful plan, generalize the final placement: when "
                "a held block's goal is the table, prioritize PLACE."
            ),
            "source": "Successful plan explanation",
            "variables": ["block", "goal-support"],
        }
    return list(learned.values())


class RuleStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS learned_rules (
                    signature TEXT PRIMARY KEY,
                    rule_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS evaluation_runs (
                    id TEXT PRIMARY KEY,
                    problem_name TEXT NOT NULL,
                    blocks_json TEXT NOT NULL,
                    baseline_expanded INTEGER NOT NULL,
                    learned_expanded INTEGER NOT NULL,
                    baseline_ms REAL NOT NULL,
                    learned_ms REAL NOT NULL,
                    baseline_plan_length INTEGER NOT NULL,
                    learned_plan_length INTEGER NOT NULL,
                    rule_fires INTEGER NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS solved_problems (
                    id TEXT PRIMARY KEY,
                    block_count INTEGER NOT NULL,
                    expanded INTEGER NOT NULL,
                    elapsed_ms REAL NOT NULL,
                    mode TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def get_rules(self) -> list[dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT rule_json FROM learned_rules ORDER BY created_at, signature"
            ).fetchall()
        return [json.loads(row["rule_json"]) for row in rows]

    def save_rules(self, rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
        inserted: list[dict[str, Any]] = []
        with self._connection() as connection:
            for rule in rules:
                signature = str(rule["id"])
                cursor = connection.execute(
                    "INSERT OR IGNORE INTO learned_rules (signature, rule_json) VALUES (?, ?)",
                    (signature, json.dumps(rule, sort_keys=True)),
                )
                if cursor.rowcount:
                    inserted.append(rule)
        return inserted

    def record_evaluation(self, result: dict[str, Any]) -> None:
        with self._connection() as connection:
            connection.execute(
                """INSERT INTO evaluation_runs (
                    id, problem_name, blocks_json, baseline_expanded, learned_expanded,
                    baseline_ms, learned_ms, baseline_plan_length, learned_plan_length, rule_fires
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    uuid4().hex,
                    result["name"],
                    json.dumps(result["blocks"]),
                    result["without_ebl"]["expanded"],
                    result["with_ebl"]["expanded"],
                    result["without_ebl"]["elapsed_ms"],
                    result["with_ebl"]["elapsed_ms"],
                    result["without_ebl"]["plan_length"],
                    result["with_ebl"]["plan_length"],
                    result["with_ebl"]["rule_fires"],
                ),
            )

    def record_solution(self, result: dict[str, Any], mode: str) -> None:
        with self._connection() as connection:
            connection.execute(
                """INSERT INTO solved_problems (id, block_count, expanded, elapsed_ms, mode)
                    VALUES (?, ?, ?, ?, ?)""",
                (
                    uuid4().hex,
                    sum(len(stack) for stack in result["initial"]),
                    result["expanded"],
                    result["elapsed_ms"],
                    mode,
                ),
            )

    def dashboard(self) -> dict[str, Any]:
        with self._connection() as connection:
            row = connection.execute(
                """SELECT COUNT(*) AS problems,
                    COALESCE(SUM(baseline_expanded), 0) AS without_ebl,
                    COALESCE(SUM(learned_expanded), 0) AS with_ebl,
                    COALESCE(AVG(baseline_ms), 0) AS avg_baseline_ms,
                    COALESCE(AVG(learned_ms), 0) AS avg_learned_ms,
                    COALESCE(AVG(baseline_plan_length), 0) AS avg_plan_length
                    FROM evaluation_runs"""
            ).fetchone()
            rule_count = connection.execute(
                "SELECT COUNT(*) AS count FROM learned_rules"
            ).fetchone()["count"]
            solved_count = connection.execute(
                "SELECT COUNT(*) AS count FROM solved_problems"
            ).fetchone()["count"]
        without_ebl = int(row["without_ebl"])
        with_ebl = int(row["with_ebl"])
        reduction = (
            round((without_ebl - with_ebl) / without_ebl * 100, 2)
            if without_ebl
            else 0
        )
        return {
            "problems_solved": int(row["problems"]) + int(solved_count),
            "expansions_without_ebl": without_ebl,
            "expansions_with_ebl": with_ebl,
            "expansion_reduction_percent": reduction,
            "average_execution_ms": round(float(row["avg_learned_ms"]), 4),
            "average_baseline_ms": round(float(row["avg_baseline_ms"]), 4),
            "average_plan_length": round(float(row["avg_plan_length"]), 2),
            "learned_rule_count": int(rule_count),
        }

    def recent_evaluations(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT problem_name, blocks_json, baseline_expanded, learned_expanded,
                    baseline_ms, learned_ms, baseline_plan_length, learned_plan_length,
                    rule_fires, created_at
                    FROM evaluation_runs ORDER BY created_at DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        return [
            {
                "name": row["problem_name"],
                "blocks": json.loads(row["blocks_json"]),
                "without_ebl": row["baseline_expanded"],
                "with_ebl": row["learned_expanded"],
                "baseline_ms": round(row["baseline_ms"], 4),
                "learned_ms": round(row["learned_ms"], 4),
                "rule_fires": row["rule_fires"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

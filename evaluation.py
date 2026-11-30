"""Transfer problems and measured baseline-versus-EBL evaluation."""

from __future__ import annotations

from typing import Any

from ebl import RuleStore, learn_rules
from planner import PlanningError, breadth_first_search, normalize_blocks, normalize_stacks


def default_cases() -> list[dict[str, Any]]:
    return [
        {
            "name": "Training · place C on B",
            "blocks": ["A", "B", "C", "D"],
            "initial": [["A", "B"], ["C"], ["D"]],
            "goal": [["A", "B", "C"], ["D"]],
        },
        {
            "name": "Transfer · move B onto D",
            "blocks": ["A", "B", "C", "D"],
            "initial": [["A", "B"], ["C", "D"]],
            "goal": [["A"], ["C", "D", "B"]],
        },
        {
            "name": "Transfer · move C onto A",
            "blocks": ["A", "B", "C", "D"],
            "initial": [["A"], ["B", "C"], ["D"]],
            "goal": [["A", "C"], ["B"], ["D"]],
        },
        {
            "name": "Transfer · reverse a three-block tower",
            "blocks": ["A", "B", "C", "D"],
            "initial": [["A", "B", "C"], ["D"]],
            "goal": [["C", "B", "A"], ["D"]],
        },
    ]


def _validate_case(case: Any, index: int) -> dict[str, Any]:
    if not isinstance(case, dict):
        raise PlanningError(f"Problem {index + 1} must be an object.")
    name = str(case.get("name") or f"Problem {index + 1}").strip()
    blocks = normalize_blocks(case.get("blocks", []))
    initial = normalize_stacks(case.get("initial"), blocks, f"{name}: initial configuration")
    goal = normalize_stacks(case.get("goal"), blocks, f"{name}: goal configuration")
    return {"name": name, "blocks": list(blocks), "initial": initial, "goal": goal}


def run_evaluation(
    cases: list[dict[str, Any]],
    store: RuleStore,
) -> dict[str, Any]:
    if not isinstance(cases, list) or len(cases) < 2:
        raise PlanningError("Transfer evaluation needs at least two distinct problems.")
    validated = [_validate_case(case, index) for index, case in enumerate(cases)]
    signatures = {
        (tuple(case["blocks"]), str(case["initial"]), str(case["goal"])) for case in validated
    }
    if len(signatures) < 2:
        raise PlanningError("Transfer evaluation problems must have distinct configurations.")

    rules = store.get_rules()
    comparisons: list[dict[str, Any]] = []
    learned_during_run: list[dict[str, Any]] = []
    for case in validated:
        baseline = breadth_first_search(case["blocks"], case["initial"], case["goal"])
        guided = breadth_first_search(case["blocks"], case["initial"], case["goal"], rules)
        without_ebl = baseline.as_dict()
        with_ebl = guided.as_dict()
        saving = without_ebl["expanded"] - with_ebl["expanded"]
        reduction = (
            round(saving / without_ebl["expanded"] * 100, 2)
            if without_ebl["expanded"]
            else 0
        )
        comparison = {
            **case,
            "without_ebl": without_ebl,
            "with_ebl": with_ebl,
            "expansions_saved": saving,
            "expansion_reduction_percent": reduction,
        }
        store.record_evaluation(comparison)
        comparisons.append(comparison)

        # A rule is extracted only from a successfully found baseline plan, then
        # becomes available to subsequent cases, which model repeated solving.
        newly_learned = store.save_rules(
            learn_rules(case["blocks"], case["initial"], case["goal"], without_ebl["plan"])
        )
        if newly_learned:
            learned_during_run.extend(newly_learned)
            rules.extend(newly_learned)

    total_without = sum(item["without_ebl"]["expanded"] for item in comparisons)
    total_with = sum(item["with_ebl"]["expanded"] for item in comparisons)
    return {
        "comparisons": comparisons,
        "summary": {
            "problem_count": len(comparisons),
            "expansions_without_ebl": total_without,
            "expansions_with_ebl": total_with,
            "expansions_saved": total_without - total_with,
            "expansion_reduction_percent": (
                round((total_without - total_with) / total_without * 100, 2)
                if total_without
                else 0
            ),
            "learned_rules_added": len(learned_during_run),
            "rule_fires": sum(item["with_ebl"]["rule_fires"] for item in comparisons),
        },
    }

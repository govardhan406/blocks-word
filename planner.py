"""A small, complete Blocks World domain and breadth-first planner."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from time import perf_counter
from typing import Any, Iterable


TABLE = -1
HELD = -2


class PlanningError(ValueError):
    """Raised when a Blocks World configuration or planning request is invalid."""


@dataclass(frozen=True)
class Action:
    name: str
    block: str
    target: str | None = None

    def as_dict(self) -> dict[str, str | None]:
        return {"name": self.name, "block": self.block, "target": self.target}

    def describe(self) -> str:
        if self.name == "PICK":
            return f"Pick up {self.block} from the table"
        if self.name == "UNSTACK":
            return f"Unstack {self.block} from {self.target}"
        if self.name == "PLACE":
            return f"Place {self.block} on the table"
        return f"Stack {self.block} on {self.target}"


@dataclass
class PlanResult:
    plan: list[Action]
    expanded: int
    generated: int
    duplicate_states: int
    rule_fires: int
    elapsed_ms: float
    initial: list[list[str]]
    goal: list[list[str]]

    def as_dict(self) -> dict[str, Any]:
        return {
            "plan": [action.as_dict() for action in self.plan],
            "steps": [action.describe() for action in self.plan],
            "plan_length": len(self.plan),
            "expanded": self.expanded,
            "generated": self.generated,
            "duplicate_states": self.duplicate_states,
            "rule_fires": self.rule_fires,
            "elapsed_ms": round(self.elapsed_ms, 4),
            "initial": self.initial,
            "goal": self.goal,
        }


def normalize_blocks(blocks: Iterable[str]) -> tuple[str, ...]:
    if not isinstance(blocks, (list, tuple)):
        raise PlanningError("Blocks must be provided as a list of names.")
    if any(not isinstance(block, str) for block in blocks):
        raise PlanningError("Each block name must be text.")
    names = tuple(block.strip().upper() for block in blocks)
    if not names or len(names) > 4:
        raise PlanningError("Choose between 1 and 4 blocks.")
    if any(not name or len(name) > 12 for name in names):
        raise PlanningError("Each block name must contain 1 to 12 characters.")
    if len(set(names)) != len(names):
        raise PlanningError("Block names must be unique.")
    return names


def normalize_stacks(configuration: Any, blocks: tuple[str, ...], label: str) -> list[list[str]]:
    """Accept bottom-to-top stacks as arrays or a `stacks` object."""
    if isinstance(configuration, dict):
        configuration = configuration.get("stacks")
    if not isinstance(configuration, list) or not configuration:
        raise PlanningError(f"{label} must be a non-empty list of block stacks.")

    seen: list[str] = []
    stacks: list[list[str]] = []
    for stack in configuration:
        if not isinstance(stack, list) or not stack:
            raise PlanningError(f"{label} stacks must each contain at least one block.")
        if any(not isinstance(block, str) for block in stack):
            raise PlanningError(f"{label} block names must be text.")
        normalized = [block.strip().upper() for block in stack]
        seen.extend(normalized)
        stacks.append(normalized)
    if len(seen) != len(blocks) or set(seen) != set(blocks):
        raise PlanningError(
            f"{label} must use every selected block exactly once ({', '.join(blocks)})."
        )
    if len(seen) != len(set(seen)):
        raise PlanningError(f"{label} contains a block more than once.")
    return stacks


def state_from_stacks(stacks: list[list[str]], blocks: tuple[str, ...]) -> tuple[int, ...]:
    positions = {block: index for index, block in enumerate(blocks)}
    supports = [TABLE] * len(blocks)
    for stack in stacks:
        for index, block in enumerate(stack):
            supports[positions[block]] = TABLE if index == 0 else positions[stack[index - 1]]
    return tuple(supports)


def _actions(state: tuple[int, ...], blocks: tuple[str, ...]) -> list[Action]:
    holding = next((index for index, support in enumerate(state) if support == HELD), None)
    clear = {index for index in range(len(blocks)) if index not in state}
    if holding is None:
        available: list[Action] = []
        for block, support in enumerate(state):
            if block not in clear:
                continue
            if support == TABLE:
                available.append(Action("PICK", blocks[block]))
            elif support >= 0:
                available.append(Action("UNSTACK", blocks[block], blocks[support]))
        return available

    held_block = blocks[holding]
    available = [Action("PLACE", held_block)]
    for target in sorted(clear):
        if target != holding:
            available.append(Action("STACK", held_block, blocks[target]))
    return available


def apply_action(state: tuple[int, ...], action: Action, blocks: tuple[str, ...]) -> tuple[int, ...]:
    """Apply one legal action, raising PlanningError for illegal transitions."""
    positions = {block: index for index, block in enumerate(blocks)}
    if action.block not in positions:
        raise PlanningError(f"Unknown block: {action.block}")
    block = positions[action.block]
    holding = next((index for index, support in enumerate(state) if support == HELD), None)
    clear = {index for index in range(len(blocks)) if index not in state}
    updated = list(state)

    if action.name in ("PICK", "UNSTACK"):
        if holding is not None or block not in clear:
            raise PlanningError("Pick and unstack require an empty hand and a clear block.")
        expected = TABLE if action.name == "PICK" else positions.get(action.target, None)
        if state[block] != expected or (action.name == "UNSTACK" and expected is None):
            raise PlanningError(f"{action.name} preconditions are not satisfied.")
        updated[block] = HELD
    elif action.name in ("PLACE", "STACK"):
        if holding != block:
            raise PlanningError("Only the block currently held can be placed or stacked.")
        if action.name == "PLACE":
            updated[block] = TABLE
        else:
            target = positions.get(action.target, None)
            if target is None or target == block or target not in clear:
                raise PlanningError("Stacking requires a different, clear target block.")
            if state[target] == HELD:
                raise PlanningError("A block cannot be stacked on the held block.")
            updated[block] = target
    else:
        raise PlanningError(f"Unknown action: {action.name}")
    return tuple(updated)


def _rule_priority(
    action: Action,
    goal: tuple[int, ...],
    blocks: tuple[str, ...],
    rules: list[dict[str, Any]],
) -> int:
    positions = {block: index for index, block in enumerate(blocks)}
    desired_support = goal[positions[action.block]]
    for rule in rules:
        if rule.get("action") != action.name:
            continue
        if action.name == "STACK" and desired_support >= 0:
            if positions.get(action.target) == desired_support:
                return 0
        elif action.name == "PLACE" and desired_support == TABLE:
            return 0
    return 1


def breadth_first_search(
    blocks: Iterable[str],
    initial_configuration: Any,
    goal_configuration: Any,
    rules: list[dict[str, Any]] | None = None,
) -> PlanResult:
    """Find an optimal action-count plan; EBL rules only reorder valid BFS successors."""
    started = perf_counter()
    names = normalize_blocks(blocks)
    initial_stacks = normalize_stacks(initial_configuration, names, "Initial configuration")
    goal_stacks = normalize_stacks(goal_configuration, names, "Goal configuration")
    initial = state_from_stacks(initial_stacks, names)
    goal = state_from_stacks(goal_stacks, names)
    usable_rules = rules or []

    queue = deque([initial])
    parents: dict[tuple[int, ...], tuple[tuple[int, ...] | None, Action | None]] = {
        initial: (None, None)
    }
    expanded = generated = duplicates = rule_fires = 0

    while queue:
        state = queue.popleft()
        if state == goal:
            plan: list[Action] = []
            cursor = state
            while parents[cursor][0] is not None:
                previous, action = parents[cursor]
                assert previous is not None and action is not None
                plan.append(action)
                cursor = previous
            plan.reverse()
            return PlanResult(
                plan,
                expanded,
                generated,
                duplicates,
                rule_fires,
                (perf_counter() - started) * 1000,
                initial_stacks,
                goal_stacks,
            )

        expanded += 1
        possible = _actions(state, names)
        priorities = [_rule_priority(action, goal, names, usable_rules) for action in possible]
        rule_fires += priorities.count(0)
        possible = [
            item[1]
            for item in sorted(
                enumerate(possible),
                key=lambda item: (priorities[item[0]], item[0]),
            )
        ]
        for action in possible:
            successor = apply_action(state, action, names)
            generated += 1
            if successor in parents:
                duplicates += 1
                continue
            parents[successor] = (state, action)
            queue.append(successor)

    raise PlanningError("No plan exists for these configurations.")

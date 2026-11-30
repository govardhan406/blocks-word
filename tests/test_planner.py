import tempfile
import unittest
from pathlib import Path

from app import create_app
from ebl import RuleStore, learn_rules
from evaluation import default_cases, run_evaluation
from planner import Action, PlanningError, apply_action, breadth_first_search, normalize_blocks


class PlannerTests(unittest.TestCase):
    def test_bfs_finds_shortest_legal_plan_and_solves_identical_state(self):
        result = breadth_first_search(["A", "B"], [["A"], ["B"]], [["A", "B"]])
        self.assertEqual(result.plan, [Action("PICK", "B"), Action("STACK", "B", "A")])
        same = breadth_first_search(["A"], [["A"]], [["A"]])
        self.assertEqual(same.plan, [])
        self.assertEqual(same.expanded, 0)

    def test_actions_enforce_clear_blocks_and_single_hand(self):
        blocks = ("A", "B")
        state = (1, -1)  # A is on B, so A is clear and B is not.
        with self.assertRaises(PlanningError):
            apply_action(state, Action("UNSTACK", "B", "A"), blocks)
        held = apply_action(state, Action("UNSTACK", "A", "B"), blocks)
        self.assertEqual(held, (-2, -1))
        with self.assertRaises(PlanningError):
            apply_action(held, Action("PICK", "B"), blocks)

    def test_invalid_configuration_is_rejected(self):
        with self.assertRaisesRegex(PlanningError, "exactly once"):
            breadth_first_search(["A", "B"], [["A"], ["A"]], [["A", "B"]])
        with self.assertRaises(PlanningError):
            normalize_blocks(["A", "A"])

    def test_ebl_rule_matches_goal_placement_without_changing_plan_optimality(self):
        blocks = ["A", "B", "C", "D"]
        initial = [["A", "B"], ["C"], ["D"]]
        goal = [["A", "B", "C"], ["D"]]
        baseline = breadth_first_search(blocks, initial, goal)
        rules = learn_rules(blocks, initial, goal, baseline.as_dict()["plan"])
        self.assertTrue(any(rule["action"] == "STACK" for rule in rules))
        guided = breadth_first_search(blocks, initial, goal, rules)
        self.assertGreater(guided.rule_fires, 0)
        self.assertEqual(len(guided.plan), len(baseline.plan))

    def test_table_placement_rule_uses_table_goal_condition(self):
        blocks = ["A", "B"]
        initial = [["A", "B"]]
        goal = [["A"], ["B"]]
        result = breadth_first_search(blocks, initial, goal)
        rules = learn_rules(blocks, initial, goal, result.as_dict()["plan"])
        table_rule = next(rule for rule in rules if rule["action"] == "PLACE")
        self.assertIn("The goal requires this block on the table", table_rule["conditions"])
        self.assertNotIn("The target block is clear", table_rule["conditions"])


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database = Path(self.temp_dir.name) / "test.sqlite3"
        self.app = create_app({"TESTING": True, "DATABASE": str(database)})
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_solve_learn_dashboard_and_evaluation_api(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"An AI-Based Planning and Learning System", page.data)
        problem = {
            "blocks": ["A", "B", "C", "D"],
            "initial": [["A", "B"], ["C"], ["D"]],
            "goal": [["A", "B", "C"], ["D"]],
        }
        solved = self.client.post("/api/solve", json=problem)
        self.assertEqual(solved.status_code, 200)
        self.assertEqual(solved.get_json()["result"]["plan_length"], 2)

        learned = self.client.post("/api/learn", json=problem)
        self.assertEqual(learned.status_code, 200)
        self.assertTrue(learned.get_json()["rules"])

        evaluation = self.client.post(
            "/api/evaluate", json={"problems": default_cases()}
        )
        self.assertEqual(evaluation.status_code, 200)
        result = evaluation.get_json()
        self.assertEqual(len(result["comparisons"]), 4)
        self.assertGreater(sum(item["with_ebl"]["rule_fires"] for item in result["comparisons"]), 0)

        dashboard = self.client.get("/api/dashboard").get_json()
        self.assertEqual(dashboard["metrics"]["problems_solved"], 6)
        self.assertGreater(dashboard["metrics"]["learned_rule_count"], 0)

    def test_api_returns_explicit_validation_errors(self):
        response = self.client.post("/api/solve", json={"blocks": ["A"], "initial": [], "goal": []})
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.get_json())
        self.assertEqual(self.client.post("/api/evaluate", json={"problems": []}).status_code, 400)
        invalid_blocks = self.client.post(
            "/api/evaluate",
            json={"problems": [{"blocks": None, "initial": [], "goal": []}, {"blocks": ["A"], "initial": [["A"]], "goal": [["A"]]}]},
        )
        self.assertEqual(invalid_blocks.status_code, 400)

    def test_rule_store_persists_rules(self):
        path = Path(self.temp_dir.name) / "rules.sqlite3"
        store = RuleStore(path)
        rule = {"id": "test-rule", "name": "Test", "action": "STACK"}
        self.assertEqual(store.save_rules([rule]), [rule])
        self.assertEqual(RuleStore(path).get_rules(), [rule])


if __name__ == "__main__":
    unittest.main()

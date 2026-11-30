"""Flask application for the Blocks World planning and EBL demonstration."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from flask import Flask, jsonify, render_template, request

from ebl import RuleStore, learn_rules
from evaluation import default_cases, run_evaluation
from planner import PlanningError, breadth_first_search, normalize_blocks


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE=str(Path(app.instance_path) / "blocks_world.sqlite3"),
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    if test_config:
        app.config.update(test_config)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    store = RuleStore(app.config["DATABASE"])
    app.extensions["rule_store"] = store

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/dashboard")
    def dashboard():
        return jsonify(
            {
                "metrics": store.dashboard(),
                "rules": store.get_rules(),
                "recent": store.recent_evaluations(),
            }
        )

    @app.get("/api/evaluation-cases")
    def evaluation_cases():
        return jsonify({"problems": default_cases()})

    @app.post("/api/solve")
    def solve():
        payload = _json_body()
        blocks = _blocks(payload)
        rules = store.get_rules() if payload.get("use_rules") else []
        result = breadth_first_search(
            blocks, payload.get("initial"), payload.get("goal"), rules=rules
        )
        serialized = result.as_dict()
        store.record_solution(serialized, "ebl" if rules else "baseline")
        return jsonify({"result": serialized, "rules_used": len(rules)})

    @app.post("/api/learn")
    def learn():
        payload = _json_body()
        blocks = _blocks(payload)
        result = breadth_first_search(blocks, payload.get("initial"), payload.get("goal"))
        serialized = result.as_dict()
        extracted = learn_rules(
            blocks, payload.get("initial"), payload.get("goal"), serialized["plan"]
        )
        added = store.save_rules(extracted)
        store.record_solution(serialized, "learn")
        return jsonify(
            {
                "result": serialized,
                "learned": added,
                "rules": store.get_rules(),
                "message": (
                    f"Learned {len(added)} new reusable rule(s)."
                    if added
                    else "The plan succeeded; its rule pattern is already in the knowledge base or no generalized placement applied."
                ),
            }
        )

    @app.post("/api/evaluate")
    def evaluate():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            raise PlanningError("Send a JSON object; `problems` is optional.")
        cases = payload.get("problems", default_cases())
        result = run_evaluation(cases, store)
        return jsonify(result)

    @app.errorhandler(PlanningError)
    def planning_error(error: PlanningError):
        return jsonify({"error": str(error)}), 400

    @app.errorhandler(413)
    def request_too_large(_error):
        return jsonify({"error": "Request body is too large."}), 413

    @app.errorhandler(500)
    def unexpected_error(error):
        app.logger.exception("Unexpected application error: %s", error)
        return jsonify({"error": "The server could not complete this request."}), 500

    return app


def _json_body() -> dict[str, Any]:
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise PlanningError("Send a JSON object with blocks, initial, and goal.")
    return payload


def _blocks(payload: dict[str, Any]) -> list[str]:
    blocks = payload.get("blocks")
    if not isinstance(blocks, list):
        raise PlanningError("Blocks must be provided as a list of names.")
    return list(normalize_blocks(blocks))


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)

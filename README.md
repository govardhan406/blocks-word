# Blocks World AI — Planning & Learning

An interactive Flask application for the project **“Solving Repeated Blocks World Problems Using Explanation-Based Learning Compared with Planning Without Learned Rules to Reduce Search Expansions”**.

The app implements the Blocks World domain, optimal breadth-first search, explanation-based learning (EBL) of generalized goal-placement rules, persistent SQLite storage, and a transfer evaluation that reports measured search expansions and execution time. Learned rules prioritize matching legal BFS actions; they do not remove other actions, so plans remain complete and shortest by action count. Results are measurements, not preset performance claims.

## Run locally in VS Code

1. Install Python 3.10 or later and open this folder in VS Code.
2. In the integrated terminal, create and activate a virtual environment:

   **Windows PowerShell**
   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   **macOS / Linux**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```
3. Install Flask:
   ```bash
   python -m pip install -r requirements.txt
   ```
4. Start the development server:
   ```bash
   python app.py
   ```
5. Open <http://127.0.0.1:5000> in a browser. Use **Start simulation** to plan a task, **Solve & learn** to extract a rule, and **Run transfer evaluation** to compare repeated problems.

The Flask development server is for local demonstration, not production deployment. Learned rules and run history are stored in `instance/blocks_world.sqlite3`; the file is created automatically and is not source code.

## Public deployment (free Render)

This repository includes a Render Blueprint in `render.yaml`. To publish the site:

1. Push this project branch to the public GitHub repository.
2. Sign in to [Render](https://render.com/) and choose **New → Blueprint**.
3. Connect `govardhan406/blocks-word`, select the branch containing `render.yaml`, and create the `blocks-world-ai` service.
4. Wait for the first deploy to finish, then open the `onrender.com` URL shown in the Render dashboard.

The free web service sleeps after inactivity and can take a short time to wake when opened. Its filesystem is temporary, so learned rules and evaluation history may reset when Render restarts or redeploys the service. Keeping a URL available does not guarantee uninterrupted uptime.

## Blocks World input

Enter up to four block names separated by commas in the **Blocks** field. Configurations use stacks separated by `|`, with each stack written bottom-to-top. For example, `A B | C | D` describes A on the table, B on A, and C and D on separate table positions. Every selected block must occur exactly once in both configurations. Use the visual builder to drag a clear top block onto another stack or tap the block and its destination; the text fields update automatically.

The planner supports `PICK`, `PLACE`, `STACK`, and `UNSTACK`. Its symbolic state represents each block's support and the single robot hand. Invalid configurations and illegal transitions are rejected.

## API

- `GET /api/dashboard` — stored metrics, generalized rules, and recent evaluations.
- `GET /api/evaluation-cases` — built-in distinct transfer tasks.
- `POST /api/solve` — JSON `{ "blocks": ["A", "B"], "initial": [["A"], ["B"]], "goal": [["A", "B"]], "use_rules": false }`.
- `POST /api/learn` — solve a problem and persist generalized rules from its successful plan.
- `POST /api/evaluate` — compare at least two distinct problems; omit `problems` to use the built-in tasks.

Errors return a JSON `error` message and an appropriate HTTP status.

## Tests

```bash
python -m unittest discover -s tests -v
```

## Project information

- **Team:** R. Sai Kalyan Nayak, V. Govardhan Reddy, Bommisetti Amar
- **Guide:** Dr. M Jayaprakash
- **Institution:** Saveetha School of Engineering, Chennai
- **Course:** MLA0102 — Artificial Intelligence and Expert Systems

## Technology

Python, Flask, SQLite, HTML, CSS, JavaScript, breadth-first search, and explanation-based learning.

"""
Flask UI server for the Test Case Generator pipeline.

Run from the project root:
    source venv/bin/activate
    python -m ui.app
"""

import asyncio
import json
import os
import queue
import re
import sys
import threading

from flask import Flask, Response, jsonify, render_template, request, stream_with_context
from dotenv import load_dotenv

# Load API keys from test_case_agent/.env
_env_path = os.path.join(os.path.dirname(__file__), "..", "test_case_agent", ".env")
load_dotenv(_env_path)

# Make sure the project root is on sys.path so we can import test_case_agent
_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from test_case_agent.agent import root_agent  # noqa: E402 — must come after env load

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types as genai_types

# ---------------------------------------------------------------------------
# ADK runner (one shared runner; each request gets its own session)
# ---------------------------------------------------------------------------

_session_service = InMemorySessionService()
_runner = Runner(
    agent=root_agent,
    app_name="veridokai",
    session_service=_session_service,
)

app = Flask(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _extract_test_cases(text: str) -> list:
    """Pull the first JSON array out of a markdown ```json … ``` block."""
    match = re.search(r"```json\s*([\s\S]*?)\s*```", text)
    if match:
        try:
            data = json.loads(match.group(1))
            if isinstance(data, list):
                return data
        except json.JSONDecodeError:
            pass
    # Fallback: bare JSON array anywhere in the text
    match = re.search(r"\[\s*\{[\s\S]*?\}\s*\]", text)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, list):
                return data
        except json.JSONDecodeError:
            pass
    return []


def _get_latest_output() -> list:
    """Read test cases from the most recently saved output JSON file."""
    output_dir = os.path.join(_project_root, "output")
    if not os.path.exists(output_dir):
        return []
    files = sorted(
        [os.path.join(output_dir, f) for f in os.listdir(output_dir) if f.endswith(".json")],
        key=os.path.getmtime,
        reverse=True,
    )
    if not files:
        return []
    try:
        with open(files[0]) as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _run_pipeline_thread(ticket_text: str, ev_queue: queue.Queue) -> None:
    """Runs the ADK pipeline in a background thread with its own event loop."""

    async def _async_run():
        session = await _session_service.create_session(
            app_name="veridokai",
            user_id="web_user",
        )
        message = genai_types.Content(
            role="user",
            parts=[genai_types.Part(text=ticket_text)],
        )
        async for event in _runner.run_async(
            user_id="web_user",
            session_id=session.id,
            new_message=message,
        ):
            ev_queue.put(event)
        ev_queue.put(None)  # sentinel — stream is finished

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(_async_run())
    except Exception as exc:  # noqa: BLE001
        ev_queue.put({"__error__": str(exc)})
    finally:
        loop.close()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/generate", methods=["POST"])
def generate():
    data = request.get_json(force=True)
    ticket_text = (data.get("ticket_text") or "").strip()
    if not ticket_text:
        return {"error": "ticket_text is required"}, 400

    ev_queue: queue.Queue = queue.Queue()
    thread = threading.Thread(
        target=_run_pipeline_thread,
        args=(ticket_text, ev_queue),
        daemon=True,
    )
    thread.start()

    def sse_stream():
        current_agent = None
        agent_order = ["analyzer", "writer", "reviewer"]
        # Track which agents have been signalled as started
        started = set()

        while True:
            try:
                event = ev_queue.get(timeout=180)
            except queue.Empty:
                yield _sse({"type": "error", "message": "Pipeline timed out after 180 s"})
                break

            # Error dict from the thread
            if isinstance(event, dict) and "__error__" in event:
                yield _sse({"type": "error", "message": event["__error__"]})
                break

            # Sentinel — pipeline finished
            if event is None:
                if current_agent:
                    yield _sse({"type": "agent_end", "agent": current_agent})
                yield _sse({"type": "complete"})
                break

            author = getattr(event, "author", None) or "unknown"

            # Detect agent transitions
            if author != current_agent and author in agent_order:
                if current_agent and current_agent in agent_order:
                    yield _sse({"type": "agent_end", "agent": current_agent})
                current_agent = author
                if author not in started:
                    started.add(author)
                    yield _sse({"type": "agent_start", "agent": author})

            # Emit final text response from each agent
            if (
                hasattr(event, "is_final_response")
                and event.is_final_response()
                and getattr(event, "content", None)
                and event.content.parts
            ):
                text = event.content.parts[0].text or ""

                if author == "analyzer":
                    yield _sse({"type": "analysis", "text": text})

                elif author == "writer":
                    yield _sse({"type": "writer_text", "text": text})
                    test_cases = _extract_test_cases(text)
                    if not test_cases:
                        test_cases = _get_latest_output()
                    if test_cases:
                        yield _sse({"type": "test_cases", "data": test_cases})

                elif author == "reviewer":
                    yield _sse({"type": "review", "text": text})

    return Response(
        stream_with_context(sse_stream()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload)}\n\n"


# ---------------------------------------------------------------------------
# Output file routes (load previously saved test cases)
# ---------------------------------------------------------------------------

@app.route("/api/outputs")
def list_outputs():
    output_dir = os.path.join(_project_root, "output")
    if not os.path.exists(output_dir):
        return jsonify([])
    files = sorted(
        [f for f in os.listdir(output_dir) if f.endswith(".json")],
        reverse=True,  # newest first
    )
    return jsonify(files)


@app.route("/api/output/<filename>")
def get_output(filename):
    if "/" in filename or "\\" in filename or filename.startswith("."):
        return jsonify({"error": "Invalid filename"}), 400
    output_dir = os.path.join(_project_root, "output")
    filepath = os.path.join(output_dir, filename)
    if not os.path.isfile(filepath):
        return jsonify({"error": "Not found"}), 404
    with open(filepath) as f:
        data = json.load(f)
    return jsonify(data)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    print(f"\n  VeriDokAI  →  http://localhost:{port}\n")
    app.run(debug=True, port=port, threaded=True)

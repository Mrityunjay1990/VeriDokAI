# VeriDokAI — AI-Powered Test Management

A QA-focused multi-agent system built with Google's **Agent Development Kit (ADK)** that
takes a Jira ticket or requirement document and produces a structured set of test cases
displayed in a Jira-like test management UI.

Three-stage pipeline: **Analyzer** extracts requirements → **Writer** generates structured
JSON test cases → **Reviewer** critiques coverage and quality.

---

## Project structure

```
jira-test-agent/
├── README.md                    <-- you are here
├── requirements.txt             <-- Python packages to install
├── sample_tickets/
│   └── PROJ-1234.txt            <-- a sample Jira ticket to test with
└── test_case_agent/             <-- the ADK agent package
    ├── __init__.py
    ├── agent.py                 <-- the actual agent code
    └── .env.example             <-- template for your API key
```

---

## Step 1 — Install Python (if you don't have it)

You need **Python 3.10 or higher**. Check what you have:

```bash
python --version
```

If it says 3.10+ you're set. If not, install from https://www.python.org/downloads/
(on Windows, **check the box that says "Add Python to PATH"** during install).

---

## Step 2 — Get a free Gemini API key

1. Go to https://aistudio.google.com/apikey
2. Sign in with a Google account
3. Click **"Create API key"** and copy it somewhere safe

No credit card needed. The free tier is plenty for this project.

---

## Step 3 — Set up the project

Open a terminal (Command Prompt or PowerShell on Windows, Terminal on Mac/Linux),
then `cd` into the unzipped project folder:

```bash
cd path/to/jira-test-agent
```

### 3a. Create a virtual environment

A virtual environment is an isolated Python sandbox for this project so its
packages don't conflict with anything else on your machine.

```bash
python -m venv venv
```

This creates a folder called `venv`. Now activate it:

**Windows (Command Prompt):**
```
venv\Scripts\activate
```

**Windows (PowerShell):**
```
venv\Scripts\Activate.ps1
```

**Mac / Linux:**
```bash
source venv/bin/activate
```

After activation your prompt will show `(venv)` at the front. That's how you
know it worked.

### 3b. Install the dependencies

```bash
pip install -r requirements.txt
```

This installs ADK and a small helper for environment variables. Takes ~30 seconds.

### 3c. Add your API key

In the `test_case_agent` folder, copy `.env.example` to a new file called `.env`
(remove `.example` from the name) and paste your Gemini API key:

```
GOOGLE_GENAI_USE_VERTEXAI=FALSE
GOOGLE_API_KEY=AIzaSy...your_actual_key_here
```

⚠️ **Never commit `.env` to Git.** A `.gitignore` should always exclude it.

---

## Step 4 — Run the agent

You have two ways to run it. Try the web UI first — it's much more useful for
seeing what the agent is actually doing.

### Option A: ADK Web UI (recommended)

From the project root (the `jira-test-agent` folder, NOT inside `test_case_agent`):

```bash
adk web
```

Open the URL it prints (usually http://localhost:8000) in your browser. Pick
`test_case_agent` from the dropdown, then paste the contents of
`sample_tickets/PROJ-1234.txt` into the chat window and hit send.

You'll see the agent:
1. Read the ticket
2. Call the `save_test_cases` tool (visible in the trace panel — click on it to
   inspect the inputs and outputs)
3. Return a summary

A new file appears in `output/` with all the generated test cases as JSON.

### Option B: Command line

```bash
adk run test_case_agent
```

Then paste the ticket text into the prompt and press Enter twice.

---

## Step 5 — Try it with your own tickets

Drop your own ticket descriptions into `sample_tickets/` and feed them to the
agent. Things to try:
- A vague ticket — see how the agent handles ambiguity
- An ERP-flavored ticket (your domain) — see if the test cases reflect domain risk
- A ticket with a security angle — see if non-functional cases get generated
- An empty/garbage input — observe failure behavior (this is QE gold for talking
  about LLM robustness in interviews)

---

## What to learn from this project

For your interview prep and LinkedIn content, here's the framing:

- **Agent design**: A single agent with a clear instruction prompt and one tool
  is the smallest real production pattern. You can speak to the trade-offs
  vs. a multi-agent approach.
- **Tool calling**: The `save_test_cases` function is invoked by the LLM —
  learn to read the trace and understand exactly what input the model sent.
  This is what testing agentic systems is largely about.
- **The QE angle**: Notice how non-deterministic the output is across runs.
  That's exactly why traditional pass/fail testing breaks down with LLM agents
  and why eval frameworks (LangSmith, DeepEval, Promptfoo) exist.

---

## Next steps (Phase 2 preview)

Once this is comfortable, the upgrade path:

1. **Add a second agent** — a "reviewer" that critiques the generated test cases
   and feeds them back. Use ADK's `SequentialAgent` to chain analyzer → writer
   → reviewer.
2. **Add ADK's built-in evaluation** — define a small set of golden tickets +
   expected test case attributes, then run `adk eval` to score quality
   automatically across runs.
3. **Connect to a real Jira** — swap the text-file input for ADK's Atlassian
   integration so the agent pulls tickets directly.
4. **Deploy to Vertex AI Agent Engine** — Google's managed runtime. One CLI
   command and your agent is running on Google Cloud with built-in
   observability via Cloud Trace.

That progression — from local single agent to deployed multi-agent system with
evals — is the entire production agentic AI story in one project.

---

## Troubleshooting

**`adk: command not found`**
Your virtual environment isn't activated. Re-run the activate command from Step 3a.

**`google.api_core.exceptions.PermissionDenied`**
Your API key is wrong or missing. Double-check `.env` is in the
`test_case_agent` folder and the key has no spaces or quotes around it.

**Agent runs but returns plain text instead of saving a file**
Re-read the agent's instruction in `agent.py`. The instruction is the agent's
"job description." Tightening it changes behavior — this is your first taste
of prompt engineering as a QE discipline.

**`ModuleNotFoundError: No module named 'google.adk'`**
The install didn't complete. Run `pip install -r requirements.txt` again
inside an activated venv.

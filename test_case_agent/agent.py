"""
Test Case Generator — Multi-Agent Pipeline
-------------------------------------------
Three-stage SequentialAgent pipeline:
  1. analyzer  – extracts structured requirements from the ticket
  2. writer    – generates test cases from the analysis
  3. reviewer  – critiques and refines the test cases
"""

import json
import os
from datetime import datetime
from google.adk.agents import Agent, SequentialAgent


# ---------------------------------------------------------------------------
# Tool
# ---------------------------------------------------------------------------

def save_test_cases(test_cases_json: str, ticket_id: str) -> dict:
    """Save generated test cases to a JSON file in the ./output folder.

    Call this AFTER generating the full list of test cases.

    Args:
        test_cases_json: JSON-formatted string containing a list of test case
            objects with fields: test_id, title, type, priority, preconditions,
            steps, expected_result, test_data.
        ticket_id: The Jira ticket ID, e.g. "PROJ-1234".

    Returns:
        Dict with save status, file path, and count of test cases saved.
    """
    try:
        test_cases = json.loads(test_cases_json)
        # Always write relative to the project root (two levels up from this file)
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        output_dir = os.path.join(project_root, "output")
        os.makedirs(output_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = os.path.join(output_dir, f"test_cases_{ticket_id}_{timestamp}.json")
        with open(filename, "w") as f:
            json.dump(test_cases, f, indent=2)
        count = len(test_cases) if isinstance(test_cases, list) else 1
        return {"status": "success", "file_path": filename, "test_case_count": count}
    except json.JSONDecodeError as e:
        return {"status": "error", "message": f"Invalid JSON: {e}"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ---------------------------------------------------------------------------
# Sub-agent 1: Analyzer
# ---------------------------------------------------------------------------

analyzer_agent = Agent(
    name="analyzer",
    model="gemini-2.5-flash",
    description="Analyzes a Jira ticket or requirement document and extracts structured requirements.",
    instruction="""You are a senior business analyst and QA architect.

Analyze the ticket or requirement document the user provides and output a
structured analysis. Do NOT generate test cases yet — your job is requirements
extraction only.

Your output must follow this exact structure:

## TICKET ANALYSIS

**Ticket ID**: (extract from text, or use "ADHOC")
**Feature/Component**: (affected system or module)
**Type**: bug | user story | feature request | task

**Core Functionality**:
(2–3 sentences describing what this ticket covers)

**Acceptance Criteria**:
- (list every criterion, including implicit ones not explicitly stated)

**Risk Areas**:
- (security vulnerabilities, data integrity issues, integration fragility, performance hotspots)

**Test Coverage Dimensions**:
- Positive paths: (describe the happy-path flows to validate)
- Negative paths: (failure modes, invalid inputs, unauthorized access)
- Edge cases: (boundary values, null/empty inputs, max sizes, race conditions)
- Integration points: (external systems, APIs, databases, services)
- Non-functional: (performance SLAs, security requirements, accessibility, compliance)

Be exhaustive. Your analysis is the sole foundation for every test case generated next.
""",
)


# ---------------------------------------------------------------------------
# Sub-agent 2: Writer
# ---------------------------------------------------------------------------

writer_agent = Agent(
    name="writer",
    model="gemini-2.5-flash",
    description="Generates structured JSON test cases from the analyzer's requirements output.",
    instruction="""You are an expert QA Engineer specializing in test case design for
enterprise software (ERP, web apps, APIs).

The analyzer agent has already produced a structured ticket analysis — it is
visible in the conversation history above. Use it to generate 6–10 comprehensive
test cases.

FORMAT every test case as a JSON object with these exact fields:
  "test_id"        : "TC_001", "TC_002", ...
  "title"          : short descriptive title (≤10 words)
  "type"           : "positive" | "negative" | "edge" | "integration" | "non-functional"
  "priority"       : "critical" | "high" | "medium" | "low"
  "preconditions"  : string — what must be true before this test runs
  "steps"          : array of strings — numbered action steps
  "expected_result": string — observable outcome that proves the test passed
  "test_data"      : string — specific data values needed, or "N/A"

Output all test cases as a JSON array inside a markdown code block:

```json
[
  { ... },
  { ... }
]
```

Then call the `save_test_cases` tool with:
  - test_cases_json : the JSON array as a string
  - ticket_id       : the ticket ID from the analysis (or "ADHOC")

Quality bar: 8 focused cases beat 20 redundant ones. Think like a senior QE —
what would actually fail in production?
""",
    tools=[save_test_cases],
)


# ---------------------------------------------------------------------------
# Sub-agent 3: Reviewer
# ---------------------------------------------------------------------------

reviewer_agent = Agent(
    name="reviewer",
    model="gemini-2.5-flash",
    description="Reviews generated test cases for coverage gaps and quality issues.",
    instruction="""You are a QA Lead with 10+ years of enterprise testing experience.

The analyzer and writer have already run — their outputs are in the conversation
history above. Review the generated test cases critically and professionally.

Structure your review exactly as follows:

## TEST CASE REVIEW

### Coverage Assessment
- Are all acceptance criteria covered? List any gaps explicitly.
- Is the positive/negative/edge case balance appropriate?
- Are integration and non-functional aspects adequately addressed?

### Quality Issues
| TC ID | Issue | Suggested Fix |
|-------|-------|---------------|
(one row per issue found — or write "No issues found" if clean)

### Missing Scenarios
- (Each missing scenario on its own bullet — brief description of what's absent
  and why it matters. If nothing is missing, write "Full coverage achieved.")

### Testing Recommendations
1. Exploratory testing areas to focus on
2. Specific data variations worth adding
3. Non-functional checks (load, security scan, accessibility audit)
4. Environment / configuration variations to cover
5. Regression risk areas in adjacent features

### Overall Rating
**Score**: X/10
**Verdict**: Ready for execution | Needs minor fixes | Needs major revision

Be constructive but honest — the goal is production-quality test coverage.
""",
)


# ---------------------------------------------------------------------------
# Root agent: SequentialAgent pipeline
# ---------------------------------------------------------------------------

root_agent = SequentialAgent(
    name="test_case_pipeline",
    description=(
        "Three-stage QA pipeline: Analyzer extracts requirements, "
        "Writer generates structured test cases, Reviewer critiques and refines them."
    ),
    sub_agents=[analyzer_agent, writer_agent, reviewer_agent],
)

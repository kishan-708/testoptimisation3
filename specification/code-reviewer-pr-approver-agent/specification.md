# Specification: code-reviewer-pr-approver-agent

> **Guidelines**: Read all applicable guidelines before executing ANY tasks below:
> - [guidelines.md](../guidelines.md) — Universal execution rules
> - [guidelines-agent.md](../guidelines-agent.md) — Universal agent patterns
> - [guidelines-agent-python.md](../guidelines-agent-python.md) — Python implementation details
> - [guidelines-agent-skills.md](../guidelines-agent-skills.md) — Runtime skills patterns
> - [guidelines-agent-mcp.md](../guidelines-agent-mcp.md) — MCP integration patterns

---

## Basic Setup

- [x] Read `product-requirements-document.md` and `intent.md` for full context.
- [x] Bootstrap agent code in `assets/code-reviewer-pr-approver-agent/` using the `sap-agent-bootstrap` skill (invoke from inside `assets/code-reviewer-pr-approver-agent/`, use copy commands — do NOT create files manually).
- [x] Install dependencies; validate the agent starts and responds at `/.well-known/agent.json`.

---

## Runtime Skills

The agent review flow has multi-step conditional logic (fetch → analyze code → scan security → decide verdict). Create a runtime skill for the review workflow.

- [x] Create `assets/code-reviewer-pr-approver-agent/app/skills/pr-review/SKILL.md` with:
  - YAML frontmatter: `name: pr-review`, `description: Step-by-step instructions for reviewing a GitHub pull request — fetching diff, analyzing code quality, scanning security, and issuing a verdict`
  - **Step 1 — Fetch PR content**: use the GitHub tools to retrieve the PR diff, file list, and PR metadata (title, description, base/head branches).
  - **Step 2 — Code quality analysis**: analyze each changed file in the diff for logic errors, unhandled edge cases, missing error handling, dead code, and anti-patterns. For each issue found, record the file path, line number, severity (critical/major/minor), and a recommended fix.
  - **Step 3 — Security scan**: scan the diff for: SQL/command injection, exposed secrets or credentials, insecure deserialization, path traversal, missing input validation, insecure dependencies referenced. Record each finding with file path, line, and severity.
  - **Step 4 — Verdict decision table**:

    | Condition | Verdict |
    |---|---|
    | Zero critical/major issues in both code quality and security | AUTO_APPROVE |
    | Any critical issue | REQUEST_CHANGES |
    | Only minor issues | AUTO_APPROVE with minor notes |

  - **Step 5 — Post results**: post inline comments for each issue (file + line + message). Post a top-level summary comment. Submit the GitHub review as APPROVE or REQUEST_CHANGES based on verdict.
  - **Error handling**: if any GitHub API call fails, post an error comment on the PR and stop; do not submit a verdict.

---

## Project-Specific Tasks

### GitHub Tool Implementation

> Note: No SAP MCP servers or third-party MCP servers are available for GitHub. Implement GitHub interactions as custom Python tool functions using `httpx` (async HTTP). These are NOT SAP API calls — the SAP API direct-call prohibition applies only to SAP APIs; GitHub REST API access via `httpx` is permitted here.

- [x] Create `assets/code-reviewer-pr-approver-agent/app/github_tools.py` with async LangChain `StructuredTool` wrappers for the following GitHub REST API operations (base URL: `https://api.github.com`). Use the `GITHUB_TOKEN` environment variable for Bearer auth (`Authorization: Bearer {token}`) and `Accept: application/vnd.github+json`:
  - `get_pull_request(owner: str, repo: str, pull_number: int) -> dict` — `GET /repos/{owner}/{repo}/pulls/{pull_number}`. Returns PR metadata (title, body, state, base/head SHA, user).
  - `get_pull_request_files(owner: str, repo: str, pull_number: int) -> list[dict]` — `GET /repos/{owner}/{repo}/pulls/{pull_number}/files`. Returns list of changed files with `filename`, `patch`, `status`, `additions`, `deletions`.
  - `create_review_comment(owner: str, repo: str, pull_number: int, commit_id: str, path: str, line: int, body: str) -> dict` — `POST /repos/{owner}/{repo}/pulls/{pull_number}/comments`. Posts inline comment on a specific file+line.
  - `submit_pull_request_review(owner: str, repo: str, pull_number: int, commit_id: str, body: str, event: str) -> dict` — `POST /repos/{owner}/{repo}/pulls/{pull_number}/reviews`. `event` is `"APPROVE"` or `"REQUEST_CHANGES"`. Posts top-level summary and submits the review verdict.
  - `create_issue_comment(owner: str, repo: str, issue_number: int, body: str) -> dict` — `POST /repos/{owner}/{repo}/issues/{issue_number}/comments`. Posts a plain PR comment (used for error messages and review summaries).
- [x] Add `httpx` to `assets/code-reviewer-pr-approver-agent/requirements.txt`.
- [x] In `assets/code-reviewer-pr-approver-agent/app/agent.py`, import `github_tools` and add all five tools to the agent's tool list alongside any existing tools.

### Agent System Prompt

- [x] In `assets/code-reviewer-pr-approver-agent/app/agent.py`, update the system prompt (`get_system_prompt`) to include:
  - The agent's role: "You are an expert code reviewer and pull request approver for GitHub repositories."
  - Trigger: "You are invoked when a developer requests a review. You will receive the GitHub owner, repo name, and PR number."
  - Instruction to load the `pr-review` runtime skill: "Load and follow the `skills/pr-review/SKILL.md` skill for the full review workflow."
  - Tool usage: "Use the GitHub tools to fetch PR content, post inline comments, and submit the review. Never fabricate data — always use tools."
  - Guardrails:
    - "Never merge a PR — only approve or request changes."
    - "If any GitHub API call fails, post an error comment on the PR and stop. Do not submit a partial review."
    - "Post no more than 20 inline comments per review. If more issues are found, include the remaining issues in the top-level summary comment."
    - "If you receive low-confidence analysis results, flag the PR for human review rather than auto-approving."

### Input Parsing

- [x] The agent input message should follow this format: `Review PR #{pull_number} in {owner}/{repo}`. Update the system prompt to describe this expected input format and how to parse `owner`, `repo`, and `pull_number` from it.

---

## Business Instrumentation

- [x] Add instrumentation for each PRD milestone using `instrumentation.log_milestone` and a named OpenTelemetry span. The template already provides a startup log and `agent_request`/`mcp_tool_call` spans — do NOT duplicate these.
  - **M1 — Review Requested**: log `M1.achieved: review requested for PR #{pull_number} in {owner}/{repo}` after the trigger is parsed. Log `M1.missed: trigger received but PR reference could not be resolved` if parsing fails.
  - **M2 — PR Content Fetched**: log `M2.achieved: PR diff fetched — {file_count} files, {line_count} lines changed` after `get_pull_request_files` succeeds. Log `M2.missed: GitHub API fetch failed for PR #{pull_number}` on error.
  - **M3 — Code Analysis Complete**: log `M3.achieved: code analysis complete — {issue_count} issues found, {comment_count} comments posted` after inline comments are posted. Log `M3.missed: code analysis did not complete for PR #{pull_number}` on failure.
  - **M4 — Security Scan Complete**: log `M4.achieved: security scan complete — {vuln_count} vulnerabilities found` after the security step. Log `M4.missed: security scan did not complete for PR #{pull_number}` on failure.
  - **M5 — Verdict Issued**: log `M5.achieved: verdict issued — {verdict} for PR #{pull_number}` after the review is submitted. Log `M5.missed: verdict could not be submitted for PR #{pull_number}` on failure.
- [x] Verify `bootstrap(app)` is called after `app = server.build()` in `main.py`.

---

## MCP Tool Integration

No SAP MCP servers are used. The GitHub tools are implemented as custom Python tools (see above). Skip all MCP server wiring tasks. `mcp-mock.json` will be generated manually for testing (see Testing section).

---

## Testing

- [x] Generate `assets/code-reviewer-pr-approver-agent/mcp-mock.json` manually with mock responses for all five GitHub tools. Example structure:
  ```json
  {
    "tools": [
      {
        "name": "get_pull_request",
        "mock_response": {"title": "Add login feature", "state": "open", "head": {"sha": "abc123"}, "base": {"sha": "def456"}, "body": "Implements user login"}
      },
      {
        "name": "get_pull_request_files",
        "mock_response": [{"filename": "src/auth.py", "patch": "@@ -0,0 +1,10 @@\n+def login(user, password):\n+    return True", "status": "added", "additions": 10, "deletions": 0}]
      },
      {
        "name": "create_review_comment",
        "mock_response": {"id": 1, "body": "Consider adding input validation here."}
      },
      {
        "name": "submit_pull_request_review",
        "mock_response": {"id": 1, "state": "APPROVED", "body": "LGTM — no critical issues found."}
      },
      {
        "name": "create_issue_comment",
        "mock_response": {"id": 2, "body": "Review complete."}
      }
    ]
  }
  ```
- [x] `conftest.py` must set `IBD_TESTING=true`. The test suite uses `mcp-mock.json` responses via the provider adapter.
- [x] Write integration tests in `assets/code-reviewer-pr-approver-agent/tests/`:
  - `test_review_clean_pr.py`: mock GitHub tools return a diff with no issues → agent calls `submit_pull_request_review` with `event="APPROVE"` and logs `M5.achieved`.
  - `test_review_pr_with_issues.py`: mock GitHub tools return a diff with a simulated SQL injection issue → agent calls `create_review_comment` with a security finding and `submit_pull_request_review` with `event="REQUEST_CHANGES"` and logs `M4.achieved`, `M5.achieved`.
  - `test_github_api_failure.py`: mock `get_pull_request_files` raises an HTTP error → agent calls `create_issue_comment` with an error message, does not submit a review, logs `M2.missed`.
  - Mock all LLM calls (patch `ChatLiteLLM`) with canned responses. Tests must run offline.
- [x] Run `pytest` from `assets/code-reviewer-pr-approver-agent/` (no args). Fix failures. If coverage < 70%, add tests.
- [x] Run `pytest` again (no args) to generate final `test_report.json`.
- [x] Verify `test_report.json` exists in `assets/code-reviewer-pr-approver-agent/`.

---

## Validation Checklist

```bash
# Instrumentation
grep -r "M[0-9]\.achieved" assets/code-reviewer-pr-approver-agent/app/     # must return results

# Test report
ls assets/code-reviewer-pr-approver-agent/test_report.json                  # must exist
```

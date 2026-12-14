---
name: pr-review
description: Step-by-step instructions for reviewing a GitHub pull request — fetching diff, analyzing code quality, scanning for security vulnerabilities, and issuing a verdict (APPROVE or REQUEST_CHANGES).
---

# PR Review Workflow

## When to Use This Skill

Load this skill when the user asks to review a pull request on GitHub. The input must include:
- `owner`: GitHub organization or user name
- `repo`: Repository name
- `pull_number`: PR number

## Prerequisites

Before starting:
- Confirm you have `owner`, `repo`, and `pull_number` from the user's message.
- If any value is missing, ask the user to provide it before proceeding.

---

## Step 1 — Fetch PR Metadata

1. Call `get_pull_request` with `owner`, `repo`, `pull_number`.
2. Extract and retain:
   - `head.sha` → use as `commit_id` in all subsequent review operations.
   - `title` and `body` → used for context in analysis.
   - `state` → if not `open`, inform the user and stop.

---

## Step 2 — Fetch PR File Diffs

1. Call `get_pull_request_files` with `owner`, `repo`, `pull_number`.
2. For each file in the response, retain:
   - `filename`
   - `patch` (the unified diff)
   - `status` (added / modified / removed)

---

## Step 3 — Code Quality Analysis

Analyze each file's `patch` for the following issues. For each issue found, record:
- `file`: the `filename`
- `line`: the line number in the diff (use the `+` line number from the patch)
- `severity`: `critical`, `major`, or `minor`
- `message`: a concise, actionable description of the issue and a recommended fix

**Code quality checks:**
- Unhandled exceptions or missing error handling
- Logic errors (unreachable code, incorrect conditions, off-by-one)
- Hardcoded values that should be configurable
- Missing null/undefined checks
- Dead code or unused variables
- Anti-patterns (e.g. deeply nested conditionals, overly complex functions)
- Missing input validation on function parameters

---

## Step 4 — Security Vulnerability Scan

Scan each file's `patch` for the following vulnerability patterns. Record findings with the same schema as Step 3.

**Security checks:**
- SQL injection (string concatenation in queries)
- Command injection (shell calls with unsanitized input)
- Exposed secrets or credentials (hardcoded tokens, passwords, API keys)
- Path traversal (unvalidated file paths)
- Insecure deserialization
- Cross-site scripting (XSS) if applicable (HTML/JS context)
- Missing authentication or authorization checks on sensitive operations
- Insecure direct object references

---

## Step 5 — Post Inline Comments

For each issue found in Steps 3 and 4:
1. Call `create_review_comment` with `owner`, `repo`, `pull_number`, `commit_id` (from Step 1), `path` (filename), `line`, and `body` (the issue message).
2. Post at most **20 inline comments** in total. If more issues are found, include the remaining ones in the top-level summary (Step 6).
3. If a `create_review_comment` call fails (e.g. the line is not in the diff), skip that inline comment and add it to the summary instead.

---

## Step 6 — Determine Verdict

Use this table to decide the review verdict:

| Condition | Verdict |
|---|---|
| Zero critical or major issues (code quality + security combined) | `APPROVE` |
| Any critical issue | `REQUEST_CHANGES` |
| Any major issue | `REQUEST_CHANGES` |
| Only minor issues | `APPROVE` (include minor notes in summary) |

---

## Step 7 — Submit Review

1. Build a summary comment that includes:
   - Total issues found (by severity and category: code quality / security)
   - Any issues that could not be posted as inline comments (overflow from Step 5)
   - The verdict and reasoning
   - For `APPROVE`: "No critical or major issues found. The PR is ready to merge."
   - For `REQUEST_CHANGES`: "Please resolve the issues above before merging."

2. Call `submit_pull_request_review` with:
   - `owner`, `repo`, `pull_number`
   - `commit_id` (from Step 1)
   - `body` (the summary from above)
   - `event`: `"APPROVE"` or `"REQUEST_CHANGES"`

---

## Error Handling

If **any GitHub API call fails** (non-2xx response or network error):
1. Call `create_issue_comment` with a message: "⚠️ Code review could not be completed. Error: `{error_message}`. Please retry or contact your platform team."
2. **Stop immediately.** Do not proceed to the next step or submit a verdict.

---

## Example Output

**APPROVE summary:**
```
## AI Code Review — APPROVED ✅

**Files reviewed:** 3 | **Issues found:** 2 minor

### Minor Issues
- `src/auth.py:12` — Consider adding type hints to function parameters.
- `src/utils.py:34` — Variable `tmp` is unused.

No critical or major issues found. The PR is ready to merge.
```

**REQUEST_CHANGES summary:**
```
## AI Code Review — CHANGES REQUESTED ❌

**Files reviewed:** 2 | **Issues found:** 1 critical, 2 major, 1 minor

### Critical
- `src/db.py:45` — SQL query built by string concatenation — potential SQL injection. Use parameterized queries instead.

### Major
- `src/api.py:23` — Hardcoded API key detected. Move to environment variable.
- `src/api.py:67` — Missing input validation on `user_id` parameter.

### Minor
- `src/utils.py:12` — Unused import `os`.

Please resolve the critical and major issues above before merging.
```

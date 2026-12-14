"""
Integration test: agent reviews a clean PR (no issues) → APPROVE verdict.
All LLM and GitHub API calls are mocked.
"""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage


CLEAN_PR_META = {
    "number": 10,
    "title": "Fix typo in README",
    "body": "Minor documentation fix.",
    "state": "open",
    "head": {"sha": "clean001"},
    "base": {"sha": "base001"},
    "user": {"login": "dev"},
}

CLEAN_PR_FILES = [
    {
        "filename": "README.md",
        "status": "modified",
        "additions": 1,
        "deletions": 1,
        "patch": "@@ -1 +1 @@\n-Hello Wrold\n+Hello World",
    }
]

APPROVE_REVIEW = {
    "id": 1,
    "state": "APPROVED",
    "body": "LGTM — no critical or major issues found.",
    "submitted_at": "2026-12-14T10:00:00Z",
}


@pytest.fixture(autouse=True)
def _add_app_to_path(add_agent_to_path):
    """Ensure app/ is on sys.path for all tests in this module."""


@pytest.fixture
def mock_tools():
    """Return mock LangChain tools with canned responses."""
    tools = []
    for name, response in [
        ("get_pull_request", CLEAN_PR_META),
        ("get_pull_request_files", CLEAN_PR_FILES),
        ("submit_pull_request_review", APPROVE_REVIEW),
        ("create_issue_comment", {"id": 1, "body": "done"}),
    ]:
        t = MagicMock()
        t.name = name
        t.description = f"Mock {name}"
        t.args_schema = None
        tools.append(t)
    return tools


@pytest.mark.asyncio
async def test_review_clean_pr_approves():
    """Agent should call submit_pull_request_review with APPROVE for a clean PR."""
    from agent import SampleAgent

    agent = SampleAgent()

    # Build a fake final message that simulates the agent having called the tool
    tool_msg = ToolMessage(
        content=json.dumps(APPROVE_REVIEW),
        tool_call_id="call_1",
        name="submit_pull_request_review",
    )
    ai_final = AIMessage(content="## AI Code Review — APPROVED ✅\n\nNo critical issues found.")

    fake_result = {
        "messages": [
            HumanMessage(content="Review PR #10 in myorg/myrepo"),
            tool_msg,
            ai_final,
        ]
    }

    with patch.object(agent, "_invoke", new=AsyncMock(return_value=fake_result)):
        response = await agent.invoke(
            query="Review PR #10 in myorg/myrepo",
            context_id="test-clean-pr",
            tools=[],
        )

    assert response.status == "completed"
    assert "APPROVED" in response.message or "approved" in response.message.lower()


@pytest.mark.asyncio
async def test_m5_milestone_logged_on_approve(caplog):
    """M5.achieved should be logged when submit_pull_request_review is called."""
    import logging

    from agent import SampleAgent

    agent = SampleAgent()

    tool_msg = ToolMessage(
        content=json.dumps(APPROVE_REVIEW),
        tool_call_id="call_1",
        name="submit_pull_request_review",
    )
    ai_final = AIMessage(content="APPROVED")
    fake_result = {
        "messages": [
            HumanMessage(content="Review PR #10 in myorg/myrepo"),
            tool_msg,
            ai_final,
        ]
    }

    with patch.object(agent, "_invoke", new=AsyncMock(return_value=fake_result)):
        with caplog.at_level(logging.INFO):
            await agent.invoke(
                query="Review PR #10 in myorg/myrepo",
                context_id="test-milestone",
                tools=[],
            )

    milestone_logs = [r.message for r in caplog.records if "M5" in r.message]
    assert any("achieved" in log for log in milestone_logs), (
        f"Expected M5.achieved log, got: {milestone_logs}"
    )

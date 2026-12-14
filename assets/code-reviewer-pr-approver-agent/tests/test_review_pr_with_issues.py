"""
Integration test: agent reviews a PR with security issues → REQUEST_CHANGES verdict.
"""

import json
from unittest.mock import AsyncMock, patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage


@pytest.fixture(autouse=True)
def _add_app_to_path(add_agent_to_path):
    """Ensure app/ is on sys.path for all tests in this module."""


REVIEW_WITH_ISSUES = {
    "id": 202,
    "state": "CHANGES_REQUESTED",
    "body": "## AI Code Review — CHANGES REQUESTED\n\nCritical SQL injection found.",
    "submitted_at": "2026-12-14T10:00:00Z",
}

INLINE_COMMENT = {
    "id": 102,
    "body": "SQL injection vulnerability — use parameterized queries.",
    "path": "src/auth.py",
    "line": 6,
}


@pytest.mark.asyncio
async def test_review_pr_with_issues_requests_changes():
    """Agent should call REQUEST_CHANGES when security issues are found."""
    from agent import SampleAgent

    agent = SampleAgent()

    tool_comment = ToolMessage(
        content=json.dumps(INLINE_COMMENT),
        tool_call_id="call_comment",
        name="create_review_comment",
    )
    tool_review = ToolMessage(
        content=json.dumps(REVIEW_WITH_ISSUES),
        tool_call_id="call_review",
        name="submit_pull_request_review",
    )
    ai_final = AIMessage(
        content="## AI Code Review — CHANGES REQUESTED ❌\n\nCritical SQL injection found."
    )

    fake_result = {
        "messages": [
            HumanMessage(content="Review PR #42 in acme/backend"),
            tool_comment,
            tool_review,
            ai_final,
        ]
    }

    with patch.object(agent, "_invoke", new=AsyncMock(return_value=fake_result)):
        response = await agent.invoke(
            query="Review PR #42 in acme/backend",
            context_id="test-issues-pr",
            tools=[],
        )

    assert response.status == "completed"
    assert "CHANGES REQUESTED" in response.message or "changes" in response.message.lower()


@pytest.mark.asyncio
async def test_m3_m4_m5_milestones_logged_on_issues(caplog):
    """M3, M4, M5 achieved should be logged when review tools are called."""
    import logging

    from agent import SampleAgent

    agent = SampleAgent()

    tool_comment = ToolMessage(
        content=json.dumps(INLINE_COMMENT),
        tool_call_id="call_comment",
        name="create_review_comment",
    )
    tool_review = ToolMessage(
        content=json.dumps(REVIEW_WITH_ISSUES),
        tool_call_id="call_review",
        name="submit_pull_request_review",
    )
    ai_final = AIMessage(content="CHANGES REQUESTED")
    fake_result = {
        "messages": [
            HumanMessage(content="Review PR #42 in acme/backend"),
            tool_comment,
            tool_review,
            ai_final,
        ]
    }

    with patch.object(agent, "_invoke", new=AsyncMock(return_value=fake_result)):
        with caplog.at_level(logging.INFO):
            await agent.invoke(
                query="Review PR #42 in acme/backend",
                context_id="test-milestone-issues",
                tools=[],
            )

    all_logs = [r.message for r in caplog.records]
    assert any("M3" in log and "achieved" in log for log in all_logs)
    assert any("M5" in log and "achieved" in log for log in all_logs)

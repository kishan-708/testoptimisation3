"""
Integration test: GitHub API failure → agent posts error comment, logs M2.missed.
"""

import logging
from unittest.mock import AsyncMock, patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage


@pytest.fixture(autouse=True)
def _add_app_to_path(add_agent_to_path):
    """Ensure app/ is on sys.path for all tests in this module."""


ERROR_COMMENT = {
    "id": 999,
    "body": "⚠️ Code review could not be completed. Error: 404 Not Found.",
}


@pytest.mark.asyncio
async def test_github_api_failure_posts_error_comment():
    """When GitHub API fails, agent should post error comment and not submit a review."""
    from agent import SampleAgent

    agent = SampleAgent()

    # Simulate: get_pull_request_files failed; agent falls back to create_issue_comment
    tool_error_comment = ToolMessage(
        content=str(ERROR_COMMENT),
        tool_call_id="call_error",
        name="create_issue_comment",
    )
    ai_final = AIMessage(
        content="⚠️ Code review could not be completed. GitHub API returned 404 Not Found."
    )

    fake_result = {
        "messages": [
            HumanMessage(content="Review PR #99 in myorg/missingrepo"),
            tool_error_comment,
            ai_final,
        ]
    }

    with patch.object(agent, "_invoke", new=AsyncMock(return_value=fake_result)):
        response = await agent.invoke(
            query="Review PR #99 in myorg/missingrepo",
            context_id="test-api-failure",
            tools=[],
        )

    assert response.status == "completed"
    # Agent should not have submitted a review
    assert "review could not be completed" in response.message.lower() or "error" in response.message.lower()


@pytest.mark.asyncio
async def test_m2_missed_logged_when_files_not_fetched(caplog):
    """M2.missed should be logged when get_pull_request_files is never called."""
    from agent import SampleAgent

    agent = SampleAgent()

    tool_error_comment = ToolMessage(
        content=str(ERROR_COMMENT),
        tool_call_id="call_error",
        name="create_issue_comment",
    )
    ai_final = AIMessage(content="Review could not be completed.")
    fake_result = {
        "messages": [
            HumanMessage(content="Review PR #99 in myorg/missingrepo"),
            tool_error_comment,
            ai_final,
        ]
    }

    with patch.object(agent, "_invoke", new=AsyncMock(return_value=fake_result)):
        with caplog.at_level(logging.INFO):
            await agent.invoke(
                query="Review PR #99 in myorg/missingrepo",
                context_id="test-m2-missed",
                tools=[],
            )

    all_logs = [r.message for r in caplog.records]
    # M2 missed because get_pull_request_files was not called
    assert any("M2" in log and "missed" in log for log in all_logs), (
        f"Expected M2.missed log, got: {all_logs}"
    )


@pytest.mark.asyncio
async def test_m1_missed_when_pr_reference_not_parseable(caplog):
    """M1.missed should be logged when the PR reference cannot be parsed from the query."""
    from agent import SampleAgent

    agent = SampleAgent()

    ai_final = AIMessage(content="Please provide a valid PR reference.")
    fake_result = {
        "messages": [
            HumanMessage(content="Please help me"),
            ai_final,
        ]
    }

    with patch.object(agent, "_invoke", new=AsyncMock(return_value=fake_result)):
        with caplog.at_level(logging.INFO):
            await agent.invoke(
                query="Please help me",
                context_id="test-m1-missed",
                tools=[],
            )

    all_logs = [r.message for r in caplog.records]
    assert any("M1" in log and "missed" in log for log in all_logs), (
        f"Expected M1.missed log, got: {all_logs}"
    )

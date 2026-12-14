"""
GitHub REST API tools for the Code Reviewer & PR Approver Agent.
All interactions with the GitHub API go through these LangChain StructuredTools.
Authentication uses the GITHUB_TOKEN environment variable.
"""

import os
from typing import Any

import httpx
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field


GITHUB_API_BASE = "https://api.github.com"


def _get_headers() -> dict[str, str]:
    token = os.environ.get("GITHUB_TOKEN", "")
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


# --- Input schemas ---

class GetPullRequestInput(BaseModel):
    owner: str = Field(description="GitHub repository owner (user or organization)")
    repo: str = Field(description="GitHub repository name")
    pull_number: int = Field(description="Pull request number")


class GetPullRequestFilesInput(BaseModel):
    owner: str = Field(description="GitHub repository owner")
    repo: str = Field(description="GitHub repository name")
    pull_number: int = Field(description="Pull request number")


class CreateReviewCommentInput(BaseModel):
    owner: str = Field(description="GitHub repository owner")
    repo: str = Field(description="GitHub repository name")
    pull_number: int = Field(description="Pull request number")
    commit_id: str = Field(description="SHA of the commit to comment on")
    path: str = Field(description="Relative path of the file to comment on")
    line: int = Field(description="Line number in the file to attach the comment to")
    body: str = Field(description="The comment text")


class SubmitPullRequestReviewInput(BaseModel):
    owner: str = Field(description="GitHub repository owner")
    repo: str = Field(description="GitHub repository name")
    pull_number: int = Field(description="Pull request number")
    commit_id: str = Field(description="SHA of the latest commit in the PR")
    body: str = Field(description="Top-level review summary comment")
    event: str = Field(description="Review action: 'APPROVE' or 'REQUEST_CHANGES'")


class CreateIssueCommentInput(BaseModel):
    owner: str = Field(description="GitHub repository owner")
    repo: str = Field(description="GitHub repository name")
    issue_number: int = Field(description="Issue or pull request number")
    body: str = Field(description="The comment text")


# --- Tool implementations ---

async def _get_pull_request(owner: str, repo: str, pull_number: int) -> dict[str, Any]:
    """Fetch PR metadata including title, body, state, and head/base SHAs."""
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}/pulls/{pull_number}",
            headers=_get_headers(),
            timeout=30.0,
        )
        response.raise_for_status()
        return response.json()


async def _get_pull_request_files(owner: str, repo: str, pull_number: int) -> list[dict[str, Any]]:
    """Fetch the list of files changed in a PR, including their diffs (patch)."""
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}/pulls/{pull_number}/files",
            headers=_get_headers(),
            params={"per_page": 100},
            timeout=30.0,
        )
        response.raise_for_status()
        return response.json()


async def _create_review_comment(
    owner: str,
    repo: str,
    pull_number: int,
    commit_id: str,
    path: str,
    line: int,
    body: str,
) -> dict[str, Any]:
    """Post an inline review comment on a specific file and line in a PR."""
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}/pulls/{pull_number}/comments",
            headers=_get_headers(),
            json={
                "body": body,
                "commit_id": commit_id,
                "path": path,
                "line": line,
                "side": "RIGHT",
            },
            timeout=30.0,
        )
        response.raise_for_status()
        return response.json()


async def _submit_pull_request_review(
    owner: str,
    repo: str,
    pull_number: int,
    commit_id: str,
    body: str,
    event: str,
) -> dict[str, Any]:
    """Submit a PR review verdict: APPROVE or REQUEST_CHANGES, with a summary comment."""
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}/pulls/{pull_number}/reviews",
            headers=_get_headers(),
            json={
                "commit_id": commit_id,
                "body": body,
                "event": event,
            },
            timeout=30.0,
        )
        response.raise_for_status()
        return response.json()


async def _create_issue_comment(
    owner: str,
    repo: str,
    issue_number: int,
    body: str,
) -> dict[str, Any]:
    """Post a plain comment on a PR or issue (used for error messages and summaries)."""
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}/issues/{issue_number}/comments",
            headers=_get_headers(),
            json={"body": body},
            timeout=30.0,
        )
        response.raise_for_status()
        return response.json()


# --- LangChain StructuredTool wrappers ---

get_pull_request = StructuredTool.from_function(
    coroutine=_get_pull_request,
    name="get_pull_request",
    description=(
        "Fetch pull request metadata from GitHub including title, body, state, "
        "head SHA, base SHA, and author. Use this first to get the commit ID needed "
        "for other review operations."
    ),
    args_schema=GetPullRequestInput,
)

get_pull_request_files = StructuredTool.from_function(
    coroutine=_get_pull_request_files,
    name="get_pull_request_files",
    description=(
        "Fetch the list of files changed in a pull request, including their diffs "
        "(patch). Returns filename, patch, status, additions, and deletions per file. "
        "Use this to analyze the code changes."
    ),
    args_schema=GetPullRequestFilesInput,
)

create_review_comment = StructuredTool.from_function(
    coroutine=_create_review_comment,
    name="create_review_comment",
    description=(
        "Post an inline review comment on a specific file and line in a pull request. "
        "Use this to annotate code quality issues or security findings directly on the "
        "relevant line."
    ),
    args_schema=CreateReviewCommentInput,
)

submit_pull_request_review = StructuredTool.from_function(
    coroutine=_submit_pull_request_review,
    name="submit_pull_request_review",
    description=(
        "Submit the final review verdict for a pull request. Use event='APPROVE' when "
        "no critical or major issues were found. Use event='REQUEST_CHANGES' when issues "
        "must be resolved before merging. Include a summary in the body."
    ),
    args_schema=SubmitPullRequestReviewInput,
)

create_issue_comment = StructuredTool.from_function(
    coroutine=_create_issue_comment,
    name="create_issue_comment",
    description=(
        "Post a plain comment on a pull request or issue. Use this for error messages "
        "when the review cannot be completed, or for review summaries that do not require "
        "inline placement."
    ),
    args_schema=CreateIssueCommentInput,
)


def get_github_tools() -> list:
    """Return all GitHub tools for registration with the agent."""
    return [
        get_pull_request,
        get_pull_request_files,
        create_review_comment,
        submit_pull_request_review,
        create_issue_comment,
    ]

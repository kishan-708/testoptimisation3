from sap_cloud_sdk.aicore import set_aicore_config

set_aicore_config()

import logging
import os

import click
import uvicorn
from a2a.server.apps import A2AStarletteApplication
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentSkill
from agent_executor import AgentExecutor
from instrumentation import StartupEventLoggingMiddleware
from mcp_providers.agw import reset_user_token, set_user_token
from sap_cloud_sdk import bootstrap
from starlette.middleware.base import BaseHTTPMiddleware

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "5000"))


@click.command()
@click.option("--host", default=HOST)
@click.option("--port", default=PORT)
def main(host: str, port: int):
    skill = AgentSkill(
        id="code-reviewer-pr-approver-agent",
        name="code-reviewer-pr-approver-agent",
        description="Reviews GitHub pull requests on demand — analyzes code quality, scans for security vulnerabilities, posts inline comments, and auto-approves or flags PRs for human review.",
        tags=["code", "review", "pr", "approver", "github", "security"],
        examples=["Review PR #42 in myorg/myrepo", "Review PR #17 in acme/backend-service"],
    )
    agent_card = AgentCard(
        name="code-reviewer-pr-approver-agent",
        description="Reviews GitHub pull requests on demand — analyzes code quality, scans for security vulnerabilities, posts inline comments, and auto-approves or flags PRs for human review.",
        url=os.environ.get("AGENT_PUBLIC_URL", f"http://{host}:{port}/"),
        version="1.0.0",
        default_input_modes=["text", "text/plain"],
        default_output_modes=["text", "text/plain"],
        capabilities=AgentCapabilities(streaming=True, push_notifications=False),
        skills=[skill],
    )
    server = A2AStarletteApplication(
        agent_card=agent_card,
        http_handler=DefaultRequestHandler(
            agent_executor=AgentExecutor(),
            task_store=InMemoryTaskStore(),
        ),
    )
    app = server.build()

    class JWTContextMiddleware(BaseHTTPMiddleware):
        """Extracts JWT token from Authorization header and sets it in context."""

        async def dispatch(self, request, call_next):
            auth_header = request.headers.get("authorization", "")
            token = (
                auth_header[7:] if auth_header.lower().startswith("bearer ") else None
            )
            token_ctx = set_user_token(token)
            try:
                return await call_next(request)
            finally:
                reset_user_token(token_ctx)

    app.add_middleware(JWTContextMiddleware)
    app.add_middleware(StartupEventLoggingMiddleware)

    bootstrap(app)

    logger.info(f"Starting A2A server at http://{host}:{port}")
    uvicorn.run(
        app,
        host=host,
        port=port,
        http="h11",
        h11_max_incomplete_event_size=65536,
    )


if __name__ == "__main__":
    main()  # pylint: disable=no-value-for-parameter  # type: ignore[call-arg]

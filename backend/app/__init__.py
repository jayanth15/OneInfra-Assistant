from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from fastapi import Request, Response, status

from app.api.router import api_router
from app.api.routes.webhooks import gupshup_webhook, whatsapp_inbound, whatsapp_verify
from app.core.config import settings
from app.core.database import init_db
from app.core.lifespan import lifespan
from app.core.logging import configure_logging
from app.mcp_server import mcp_http_app


def create_app() -> FastAPI:
    configure_logging()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="OneInfra WhatsApp assistant for construction material prices, delivery coverage, enquiries, and complaints.",
        debug=settings.debug,
        lifespan=lifespan,
    )

    init_db()
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    @application.middleware("http")
    async def mcp_token_guard(request: Request, call_next):
        path = request.url.path
        if path == "/mcp" or path.startswith("/mcp/"):
            expected = settings.mcp_api_token.strip()
            if expected:
                auth_header = request.headers.get("authorization", "")
                supplied = auth_header.removeprefix("Bearer ").strip()
                if not supplied:
                    supplied = request.headers.get("x-api-key", "").strip()
                if supplied != expected:
                    return Response(
                        content="Unauthorized MCP token",
                        status_code=status.HTTP_401_UNAUTHORIZED,
                    )
        return await call_next(request)

    application.include_router(api_router, prefix=settings.api_prefix)
    # Bare paths for WhatsApp webhooks configured without the /api/v1 prefix.
    # Gupshup POSTs here; Meta Cloud API needs GET (verify) + POST (events).
    application.add_api_route("/webhook/gupshup", gupshup_webhook, methods=["POST"], include_in_schema=False)
    application.add_api_route("/webhook/whatsapp", whatsapp_verify, methods=["GET"], include_in_schema=False)
    application.add_api_route("/webhook/whatsapp", whatsapp_inbound, methods=["POST"], include_in_schema=False)

    @application.get("/", tags=["service"])
    async def service_info() -> dict[str, Any]:
        return {
            "name": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "api": settings.api_prefix,
        }

    # OneInfra Assistant MCP (Streamable HTTP) endpoint at /mcp.
    # Mounted last so normal API/docs/root routes take precedence.
    application.mount("/", mcp_http_app)

    return application


app = create_app()

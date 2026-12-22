from fastapi import APIRouter, Depends, Request

from app.core.auth import get_current_user
from app.core.config import settings
from app.mcp_server import MCP_TOOL_NAMES
from app.models.user import User

router = APIRouter(prefix="/mcp", tags=["mcp"])


@router.get("/info")
def get_mcp_info(request: Request, current_user: User = Depends(get_current_user)):
    """Connection details for the OneInfra Assistant MCP server."""
    base_url = str(request.base_url).rstrip("/")
    return {
        "server_name": "oneinfra-assistant",
        "http_endpoint": f"{base_url}/mcp",
        "transport": "streamable-http",
        "auth_required": bool(settings.mcp_api_token.strip()),
        "stdio_command": "python",
        "stdio_args": ["-m", "app.mcp_server"],
        "tools": MCP_TOOL_NAMES,
    }

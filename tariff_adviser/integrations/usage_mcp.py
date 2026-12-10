"""ADK ``McpToolset`` helpers for connecting to ``uk-energy-usage-mcp``."""

from __future__ import annotations

import sys
from typing import Any

from google.adk.tools.mcp_tool import (
    McpToolset,
    StdioConnectionParams,
    StreamableHTTPConnectionParams,
)
from mcp import StdioServerParameters


def build_usage_mcp_toolset(
    *,
    url: str | None = None,
    command: str | None = None,
    args: list[str] | None = None,
    tool_filter: list[str] | None = None,
    tool_name_prefix: str | None = None,
) -> McpToolset:
    """Create an ADK ``McpToolset`` connected to ``uk-energy-usage-mcp``.

    Uses Streamable HTTP when ``url`` is provided, otherwise spawns the local
    FastMCP server over stdio via ``python -m tariff_adviser.mcp.server``.
    """
    connection_params: Any
    if url is not None:
        connection_params = StreamableHTTPConnectionParams(url=url)
    else:
        connection_params = StdioConnectionParams(
            server_params=StdioServerParameters(
                command=command or sys.executable,
                args=args or ["-m", "tariff_adviser.mcp.server", "--transport", "stdio"],
            )
        )
    return McpToolset(
        connection_params=connection_params,
        tool_filter=tool_filter,
        tool_name_prefix=tool_name_prefix,
    )

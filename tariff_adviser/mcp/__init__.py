"""FastMCP server exposing UK domestic energy usage data (DESNZ, Ofgem, synthetic meters)."""

from .server import create_server, main, mcp

__all__ = ["create_server", "main", "mcp"]

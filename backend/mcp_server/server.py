"""Compatibility exports. Only the snapshot registry remains."""
from .snapshot import server as mcp


def get_mcp_app(path: str = "/mcp"):
    raise RuntimeError("HTTP MCP is disabled. Use backend.mcp_server.snapshot over stdio.")


def main() -> None:
    get_mcp_app()


if __name__ == "__main__":
    main()

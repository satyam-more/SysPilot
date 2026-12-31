"""List tools and ping a local SysPilot server without requesting system changes."""

import argparse
import asyncio
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters


async def main(snapshot: bool) -> None:
    if not snapshot:
        raise SystemExit("HTTP MCP disabled. Use --snapshot.")
    target = (
        StdioServerParameters(
            command=sys.executable,
            args=["-m", "backend.mcp_server.snapshot"],
            cwd=Path(__file__).resolve().parents[1],
        )
    )
    async with Client(target, read_timeout_seconds=15) as client:
        names = {tool.name for tool in (await client.list_tools()).tools}
        expected = {"ping", "get_system_health"}
        if not expected <= names or (snapshot and names != expected):
            raise RuntimeError("Unexpected SysPilot tool list")
        reply = await client.call_tool("ping")
        if reply.is_error or not any(
            getattr(part, "text", None) == "pong" for part in reply.content
        ):
            raise RuntimeError("Unexpected response from ping")
        print(f"SysPilot responded to ping. Found {len(names)} tools.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--snapshot",
        action="store_true",
        help="Start and test the minimal stdio server",
    )
    asyncio.run(main(parser.parse_args().snapshot))

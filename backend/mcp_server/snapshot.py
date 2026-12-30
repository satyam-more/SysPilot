"""Minimal stdio server for MCP clients that need only aggregate health metrics."""

import asyncio
import time

import psutil
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

# Separate registry by design. Never import or mount the full action server here.
server = MCPServer(name="SysPilot snapshot")
READ_ONLY = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, openWorldHint=False
)


@server.tool(annotations=READ_ONLY)
def ping() -> str:
    """Check connectivity without sampling the system."""
    return "pong"


@server.tool(annotations=READ_ONLY)
async def get_system_health() -> dict[str, float]:
    """Read CPU, memory and root disk usage in percent, and uptime in hours."""
    cpu = await asyncio.to_thread(psutil.cpu_percent, interval=0.5)
    return {
        "cpu_percent": cpu,
        "memory_percent": psutil.virtual_memory().percent,
        "root_disk_percent": psutil.disk_usage("/").percent,
        "uptime_hours": round(max(0.0, time.time() - psutil.boot_time()) / 3600, 1),
    }


if __name__ == "__main__":
    server.run(transport="stdio")

"""Keep the stdio profile small even when the full MCP server is also imported."""

from types import SimpleNamespace

from mcp import Client

from backend.mcp_server import snapshot


async def test_only_snapshot_tools_are_registered():
    async with Client(snapshot.server) as client:
        tools = (await client.list_tools()).tools
        assert {tool.name for tool in tools} == {"get_system_health", "ping"}
        assert all(tool.annotations.read_only_hint for tool in tools)
        assert (await client.call_tool("ping")).content[0].text == "pong"


async def test_returns_only_aggregate_readings(monkeypatch):
    def disk_usage(path):
        assert path == "/"
        return SimpleNamespace(percent=60, device="private")

    monkeypatch.setattr(
        snapshot,
        "psutil",
        SimpleNamespace(
            cpu_percent=lambda interval: 10,
            virtual_memory=lambda: SimpleNamespace(percent=25),
            disk_usage=disk_usage,
            boot_time=lambda: 3600,
        ),
    )
    monkeypatch.setattr(snapshot, "time", SimpleNamespace(time=lambda: 9000))
    async with Client(snapshot.server) as client:
        response = await client.call_tool("get_system_health")
        assert not response.is_error
        assert response.structured_content == {
            "cpu_percent": 10,
            "memory_percent": 25,
            "root_disk_percent": 60,
            "uptime_hours": 1.5,
        }

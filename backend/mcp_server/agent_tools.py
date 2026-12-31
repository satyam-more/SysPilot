"""Chat registry extends the standalone diagnostic catalogue."""
from copy import deepcopy
from typing import Any

from backend.mcp_server import actions, fixes, diagnostic_tools
from backend.mcp_server.diagnostic_tools import _LOCAL_TOOLS, diagnostics

_EXTRA = {
    "propose_file_write": {
        "fn": lambda path="", content="", mode="create", **k: actions.propose_file_write(str(path), str(content), str(mode)),
        "description": "Disabled. File staging and writes unavailable in this profile.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path (in home folder)"},
                "content": {"type": "string", "description": "File contents"},
                "mode": {"type": "string", "enum": ["create", "overwrite", "append"]},
            },
            "required": ["path", "content"],
        },
    },
    "generate_fix_guide": {
        "fn": lambda problem="", **k: fixes.generate_fix_guide(str(problem)),
        "description": "Numbered step-by-step guide to fix a described problem.",
        "parameters": {
            "type": "object",
            "properties": {"problem": {"type": "string", "description": "The problem to fix"}},
            "required": ["problem"],
        },
    },
    "propose_action": {
        "fn": lambda command="", explanation="", **k: actions.propose_action(str(command), str(explanation)),
        "description": "Disabled. Command staging and execution unavailable in this profile.",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string"},
                "explanation": {"type": "string"},
            },
            "required": ["command"],
        },
    },
}

diagnostic_tools.configure(_EXTRA)
_TOOLS = diagnostic_tools._TOOLS | _EXTRA


def validate(name: str, args: dict) -> None:
    diagnostic_tools.validate(name, args, _TOOLS)


def tool_schemas() -> list[dict]:
    """OpenAI function-calling tool schemas for the system agent."""
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": spec["description"],
                "parameters": deepcopy(spec["parameters"]),
            },
        }
        for name, spec in _TOOLS.items()
    ]


def execute(name: str, args: dict) -> Any:
    """Run a tool by name with kwargs. Returns a JSON-serialisable result."""
    if type(name) is str and name in _LOCAL_TOOLS and (type(args) is not dict or args):
        return {"error": "Expected an empty object"}
    try:
        validate(name, args)
        return _TOOLS[name]["fn"](**args)
    except Exception:
        return {"error": "Tool unavailable"}

"""Start the MCP server and call its tools like an AI agent would.

Run:  python scripts/demo_client.py
"""

import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

ROOT = Path(__file__).resolve().parents[1]

SERVER = StdioServerParameters(
    command=sys.executable,
    args=["-m", "product_kg.server"],
    env={"PYTHONPATH": str(ROOT / "src")},
    cwd=str(ROOT),
)

CALLS = [
    ("find_products", {"category": "Pump"}),
    ("get_article", {"article_number": "AL-300-04"}),
    ("check_article_conflicts", {}),
    ("check_compatibility", {"article_number": "AL-200-04", "machine_id": "CoolingUnitA"}),
    ("check_compatibility", {"article_number": "AL-300-04", "machine_id": "PumpStationC"}),
]


async def main() -> None:
    async with stdio_client(SERVER) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("Tools offered by the server:")
            for t in tools.tools:
                print(f"  - {t.name}")

            for name, args in CALLS:
                result = await session.call_tool(name, args)
                print(f"\n>>> {name}({args})")
                payload = result.structured_content
                if payload is None:  # plain dict results arrive as JSON text
                    payload = json.loads(result.content[0].text)
                print(json.dumps(payload, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())

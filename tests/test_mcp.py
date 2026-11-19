import asyncio
from fastmcp import Client
from src.mcp_server import mcp


async def main():
    async with Client(mcp) as c:
        tools = await c.list_tools()
        print("Outils :", [t.name for t in tools])
        for tool, args in [("load_dataset", {"path": "data/irve.csv"}), ("profile_data", {}),
                           ("clean_data", {}), ("run_sql", {"sql": "SELECT COUNT(*) AS n FROM data"}),
                           ("run_sql", {"sql": "DROP TABLE data"})]:
            res = await c.call_tool(tool, args)
            content = getattr(res, "content", res)
            print(tool, "->", content[0].text[:300])

asyncio.run(main())
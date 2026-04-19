import asyncio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def test_mcp():
    server_params = StdioServerParameters(
        command="python",
        args=["mcp_servers/filesystem_server.py"],
    )
    
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            
            tools_result = await session.list_tools()
            print("Available tools:", [t.name for t in tools_result.tools])
            
            # Test read_file
            result = await session.call_tool("read_file", arguments={"path": "orchestrator.py"})
            content = result.content[0].text
            lines = content.splitlines()[:5]
            print("\nFirst 5 lines of orchestrator.py:")
            for line in lines:
                print(line)

if __name__ == "__main__":
    asyncio.run(test_mcp())
import os
import asyncio
from mcp.server import Server
import mcp.server.stdio
import mcp.types as types

# Create the server instance
server = Server("filesystem-server")

@server.list_tools()
async def handle_list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="read_file",
            description="Read the contents of a file",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path to the file"}
                },
                "required": ["path"],
            },
        ),
        types.Tool(
            name="write_file",
            description="Write content to a file",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path to the file"},
                    "content": {"type": "string", "description": "Content to write"}
                },
                "required": ["path", "content"],
            },
        ),
        types.Tool(
            name="list_directory",
            description="List contents of a directory",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Directory path"}
                },
                "required": ["path"],
            },
        ),
    ]

@server.call_tool()
async def handle_call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    if name == "read_file":
        path = arguments["path"]
        if not os.path.exists(path):
            return [types.TextContent(type="text", text=f"Error: File {path} not found")]
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        return [types.TextContent(type="text", text=content)]
    elif name == "write_file":
        path = arguments["path"]
        content = arguments["content"]
        # Ensure directory exists
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return [types.TextContent(type="text", text=f"Successfully wrote to {path}")]
    elif name == "list_directory":
        path = arguments["path"]
        if not os.path.exists(path):
            return [types.TextContent(type="text", text=f"Error: Directory {path} not found")]
        items = os.listdir(path)
        return [types.TextContent(type="text", text="\n".join(items))]
    else:
        raise ValueError(f"Unknown tool: {name}")

async def main():
    async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
        # Use create_initialization_options to automatically include required 'capabilities'
        init_options = server.create_initialization_options()
        await server.run(read_stream, write_stream, init_options)

if __name__ == "__main__":
    asyncio.run(main())
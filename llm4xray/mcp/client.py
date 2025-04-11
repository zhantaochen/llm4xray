import asyncio
import os
import sys
from pathlib import Path
from mcp.client.stdio import StdioServerParameters
from mirascope.mcp import stdio_client
from dotenv import load_dotenv

# Load environment variables from a .env file
load_dotenv(Path(__file__).parent.parent / ".env")

async def main():
    # Define the path to your server script
    server_script = Path(__file__).parent / "interpreter_server_librechat.py"
    
    # Define server parameters
    server_params = StdioServerParameters(
        command="python",
        args=[str(server_script)],
        env=None
    )
    
    print(f"Connecting to MCP server: {server_script}")
    
    # Connect to the MCP server
    async with stdio_client(server_params) as client:
        # List available tools
        tools = await client.list_tools()
        print(f"Available tools ({len(tools)}):")
        for tool in tools:
            print(f"  - {tool.__name__}")
        
        # Create a session using tool directly through the client
        print("\nCreating a new session...")
        session_result = await client._session.call_tool("create_session", {})
        print(f"Session result: {session_result}")

if __name__ == "__main__":
    asyncio.run(main())
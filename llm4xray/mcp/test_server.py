from mcp.server.fastmcp import FastMCP
import uvicorn
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route, Mount
from mcp.server.sse import SseServerTransport

# Create the MCP server
mcp = FastMCP("Simplified Test")

# Add a simple tool
@mcp.tool()
def hello_world() -> str:
    """A simple hello world tool."""
    return "Hello from MCP!"

# Add a simple handler for the root path
async def root_handler(request):
    return PlainTextResponse("MCP Server is running. Connect to /sse for SSE endpoint.")

def create_starlette_app(mcp_server, *, debug: bool = False) -> Starlette:
    """Create a Starlette application that can serve the provided mcp server with SSE."""
    sse = SseServerTransport("/messages")  # Remove trailing slash

    async def handle_sse(request):
        print("SSE connection request received")
        try:
            async with sse.connect_sse(
                request.scope,
                request.receive,
                request._send,
            ) as (read_stream, write_stream):
                print("SSE connection established, running MCP server")
                await mcp_server.run(
                    read_stream,
                    write_stream,
                    mcp_server.create_initialization_options(),
                )
        except Exception as e:
            print(f"Error in SSE handler: {e}")
            raise

    return Starlette(
        debug=debug,
        routes=[
            Route("/", endpoint=root_handler),
            Route("/sse", endpoint=handle_sse),
            Mount("/messages", app=sse.handle_post_message),  # Remove trailing slash
        ],
    )

if __name__ == "__main__":
    # Get the internal MCP server from FastMCP
    mcp_server = mcp._mcp_server
    
    # Create the Starlette app with SSE support
    starlette_app = create_starlette_app(mcp_server, debug=True)
    
    print(f"Starting MCP server on http://0.0.0.0:3001")
    print(f"SSE endpoint available at http://0.0.0.0:3001/sse")
    uvicorn.run(starlette_app, host="0.0.0.0", port=3001, log_level="debug")
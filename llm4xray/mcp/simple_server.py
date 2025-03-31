from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Python Interpreter")

@mcp.tool()
def hello() -> str:
    """Say hello"""
    return "Hello, world!"

if __name__ == "__main__":
    mcp.run()
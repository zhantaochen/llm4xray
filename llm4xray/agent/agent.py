import asyncio
import os
import json
import re
from pathlib import Path
from mcp.client.stdio import StdioServerParameters
from mirascope.mcp import stdio_client
from dotenv import load_dotenv
from anthropic import Anthropic

# Load environment variables with updated path
load_dotenv(Path(__file__).parent.parent.parent / ".env")

# Define tool descriptions for the LLM
TOOL_DESCRIPTIONS = {
    "create_session": {
        "description": "Creates a new session for interaction",
        "parameters": {},
        "returns": "Session information including session ID"
    },
    "list_functions": {
        "description": "Lists all available functions in the current session",
        "parameters": {},
        "returns": "List of available functions"
    },
    "execute_function": {
        "description": "Executes a function in the current session",
        "parameters": {
            "function_name": "Name of the function to execute",
            "args": "Arguments to pass to the function (optional)",
            "kwargs": "Keyword arguments to pass to the function (optional)"
        },
        "returns": "Result of the function execution"
    }
    # Add other tools as needed
}

# Helper function to extract text content from tool result
def extract_tool_result_content(result):
    """Extract user-friendly content from a CallToolResult object."""
    try:
        # Check if the result has content attribute
        if hasattr(result, 'content') and result.content:
            # Extract text from TextContent objects
            texts = []
            for item in result.content:
                if hasattr(item, 'text'):
                    texts.append(item.text)
            
            if texts:
                return " ".join(texts)
        
        # If we couldn't extract text content, return a string representation
        return str(result)
    except Exception as e:
        return f"Error extracting result content: {str(e)}"

async def main():
    # Setup MCP server connection
    server_script = Path(__file__).parent.parent / "mcp/interpreter_server_librechat.py"
    server_params = StdioServerParameters(
        command="python",
        args=[str(server_script)],
        env=None
    )
    
    print(f"Connecting to MCP server: {server_script}")
    
    # Get API key from environment
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise ValueError("ANTHROPIC_API_KEY environment variable is not set")
    
    # Initialize Anthropic client
    anthropic = Anthropic(api_key=api_key)
    
    CLIENT = stdio_client(server_params)
    async with CLIENT as client:
        # Get available tools
        tools = await client.list_tools()
        tool_names = [tool.__name__ for tool in tools]
        print(f"Available tools ({len(tools)}): {', '.join(tool_names)}")
        
        # Create system prompt that instructs the LLM how to use tools
        system_prompt = f"""
        You are an AI assistant with access to external tools through a Model Context Protocol (MCP).
        
        Available tools:
        {json.dumps(TOOL_DESCRIPTIONS, indent=2)}
        
        When you need to use a tool, output exactly one JSON object in the following format inside <tool_call></tool_call> tags:
        
        <tool_call>
        {{
            "tool": "tool_name",
            "parameters": {{}}
        }}
        </tool_call>
        
        After receiving tool results, you should interpret them and continue the conversation.
        Start by creating a session before using other tools.
        """
        
        # Start conversation loop
        user_input = "I need to start working with some tools. Can you create a session for me?"
        conversation_history = []
        
        while True:
            # Add user message to history
            conversation_history.append({"role": "user", "content": user_input})
            
            # Get LLM response
            response = anthropic.messages.create(
                model="claude-3-opus-20240229",
                system=system_prompt,
                messages=conversation_history,
                max_tokens=1000
            )
            
            llm_response = response.content[0].text
            print(f"\nAssistant: {llm_response}")
            
            # Extract tool calls using regex
            tool_call_pattern = r"<tool_call>(.*?)</tool_call>"
            tool_calls = re.findall(tool_call_pattern, llm_response, re.DOTALL)
            
            # Process any tool calls found
            tool_results = []
            modified_response = llm_response
            
            for tool_call_str in tool_calls:
                try:
                    # Parse the tool call JSON
                    tool_call = json.loads(tool_call_str.strip())
                    tool_name = tool_call["tool"]
                    parameters = tool_call["parameters"]
                    
                    print(f"\nExecuting tool: {tool_name}")
                    print(f"Parameters: {parameters}")
                    
                    # Call the actual tool
                    result = await client._session.call_tool(tool_name, parameters)
                    
                    # Extract human-readable content from the result
                    result_content = extract_tool_result_content(result)
                    print(f"Tool result: {result_content}")
                    
                    # Store result for conversation history
                    tool_results.append({
                        "tool_name": tool_name,
                        "parameters": parameters,
                        "result": result_content
                    })
                    
                    # Replace tool call with result in the response for display purposes
                    tool_call_with_tags = f"<tool_call>{tool_call_str}</tool_call>"
                    result_text = f"[Tool '{tool_name}' was called and returned: {result_content}]"
                    modified_response = modified_response.replace(tool_call_with_tags, result_text)
                    
                except json.JSONDecodeError:
                    print(f"Failed to parse tool call JSON: {tool_call_str}")
                except Exception as e:
                    print(f"Error executing tool: {str(e)}")
                    import traceback
                    traceback.print_exc()
            
            # Print the modified response with tool results
            if tool_results:
                print(f"\nModified response with tool results:\n{modified_response}")
                
                # Add assistant response and tool results to history
                conversation_history.append({"role": "assistant", "content": llm_response})
                
                # Add tool results to history
                tool_results_message = "Tool results:\n"
                for result in tool_results:
                    tool_results_message += f"Tool '{result['tool_name']}' returned: {result['result']}\n"
                
                conversation_history.append({"role": "user", "content": tool_results_message})
                
                # Get LLM interpretation of tool results
                response = anthropic.messages.create(
                    model="claude-3-opus-20240229",
                    system=system_prompt,
                    messages=conversation_history,
                    max_tokens=1000
                )
                
                interpretation = response.content[0].text
                print(f"\nAssistant's interpretation of results: {interpretation}")
                conversation_history.append({"role": "assistant", "content": interpretation})
            else:
                # No tool calls, just add response to history
                conversation_history.append({"role": "assistant", "content": llm_response})
            
            # Get next user input
            user_input = input("\nYou: ")
            if user_input.lower() in ["exit", "quit"]:
                break

if __name__ == "__main__":
    asyncio.run(main())
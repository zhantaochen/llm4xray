import asyncio
import os
import json
import re
import logging
import datetime
from pathlib import Path
from mcp.client.stdio import StdioServerParameters
from mirascope.mcp import stdio_client
from dotenv import load_dotenv

from llm4xray.agent.provider import AnthropicProvider, GeminiProvider, save_conversation_to_json

# Load environment variables with updated path
load_dotenv(Path(__file__).parent.parent.parent / ".env")

# Setup logging
log_dir = Path(__file__).parent / "logs"
log_dir.mkdir(exist_ok=True)
timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
log_file = log_dir / f"conversation_{timestamp}.log"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("agent")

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
    # Parse command line arguments
    import argparse
    parser = argparse.ArgumentParser(description="Run the agent with different LLM providers")
    parser.add_argument("--provider", choices=["anthropic", "gemini"], default="anthropic", 
                      help="LLM provider to use (default: anthropic)")
    parser.add_argument("--model", default=None, 
                      help="Specific model to use (defaults to provider's default)")
    parser.add_argument("--save", action="store_true", 
                      help="Save conversation history to JSON")
    args = parser.parse_args()
    
    # Setup MCP server connection
    server_script = Path(__file__).parent.parent / "mcp/interpreter_server_librechat.py"
    server_params = StdioServerParameters(
        command="python",
        args=[str(server_script)],
        env=None
    )
    
    logger.info(f"Connecting to MCP server: {server_script}")
    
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
    
    # Initialize the appropriate LLM provider
    if args.provider == "anthropic":
        model = args.model if args.model else "claude-3-opus-20240229"
        llm_provider = AnthropicProvider(system_prompt, model)
        logger.info(f"Using Anthropic provider with model: {model}")
    elif args.provider == "gemini":
        model = args.model if args.model else "gemini-2.0-flash"
        llm_provider = GeminiProvider(system_prompt, model)
        logger.info(f"Using Gemini provider with model: {model}")
    else:
        raise ValueError(f"Unsupported provider: {args.provider}")
    
    CLIENT = stdio_client(server_params)
    async with CLIENT as client:
        # Get available tools
        tools = await client.list_tools()
        tool_names = [tool.__name__ for tool in tools]
        logger.info(f"Available tools ({len(tools)}): {', '.join(tool_names)}")
        
        # Start conversation loop
        user_input = "I need to start working with some tools. Can you create a session for me?"
        conversation_history = []
        
        try:
            while True:
                # Add user message to history
                conversation_history.append({"role": "user", "content": user_input})
                logger.info(f"User: {user_input}")
                
                # Get LLM response
                llm_response = await llm_provider.generate_response(conversation_history)
                logger.info(f"Assistant: {llm_response}")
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
                        
                        logger.info(f"Executing tool: {tool_name}")
                        logger.info(f"Parameters: {parameters}")
                        print(f"\nExecuting tool: {tool_name}")
                        print(f"Parameters: {parameters}")
                        
                        # Call the actual tool
                        result = await client._session.call_tool(tool_name, parameters)
                        
                        # Extract human-readable content from the result
                        result_content = extract_tool_result_content(result)
                        logger.info(f"Tool result: {result_content}")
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
                        error_msg = f"Failed to parse tool call JSON: {tool_call_str}"
                        logger.error(error_msg)
                        print(error_msg)
                    except Exception as e:
                        error_msg = f"Error executing tool: {str(e)}"
                        logger.error(error_msg)
                        import traceback
                        traceback.print_exc()
                        logger.error(traceback.format_exc())
                
                # Print the modified response with tool results
                if tool_results:
                    logger.info(f"Modified response with tool results: {modified_response}")
                    print(f"\nModified response with tool results:\n{modified_response}")
                    
                    # Add assistant response and tool results to history
                    conversation_history.append({"role": "assistant", "content": llm_response})
                    
                    # Add tool results to history
                    tool_results_message = "Tool results:\n"
                    for result in tool_results:
                        tool_results_message += f"Tool '{result['tool_name']}' returned: {result['result']}\n"
                    
                    logger.info(f"Tool results: {tool_results_message}")
                    conversation_history.append({"role": "user_tool", "content": tool_results_message})
                    
                    # Get LLM interpretation of tool results
                    interpretation = await llm_provider.generate_response(conversation_history)
                    logger.info(f"Assistant's interpretation of results: {interpretation}")
                    print(f"\nAssistant's interpretation of results: {interpretation}")
                    conversation_history.append({"role": "assistant", "content": interpretation})
                else:
                    # No tool calls, just add response to history
                    conversation_history.append({"role": "assistant", "content": llm_response})
                
                # Get next user input
                user_input = input("\nYou: ")
                if user_input.lower() in ["exit", "quit"]:
                    break
                
        except KeyboardInterrupt:
            logger.info("Session terminated by user (KeyboardInterrupt)")
            print("\nSession terminated.")
        except Exception as e:
            logger.error(f"Error in conversation loop: {str(e)}")
            import traceback
            logger.error(traceback.format_exc())
        finally:
            # Save conversation history if requested
            if args.save:
                save_path = save_conversation_to_json(conversation_history)
                print(f"\nConversation saved to: {save_path}")
            else:
                print("\nUse --save flag to save the conversation to a JSON file.")

if __name__ == "__main__":
    asyncio.run(main())
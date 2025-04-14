"""
Main agent runner script with LLM integration and tool execution.
"""

import asyncio
import argparse
from pathlib import Path
from mcp.client.stdio import StdioServerParameters
from mirascope.mcp import stdio_client
from dotenv import load_dotenv

# Import from relative paths
from llm4xray.agent.provider import AnthropicProvider, GeminiProvider
from llm4xray.agent.logging_utils import setup_logging, get_logger
from llm4xray.agent.helpers import (
    extract_tool_result_content, 
    load_tool_descriptions,
    load_system_prompt,
    extract_tool_calls,
    save_conversation_to_json
)

# Load environment variables
load_dotenv(Path(__file__).parent.parent.parent / ".env")

# Set up logging
setup_logging()
logger = get_logger(__name__)

def parse_args():
    """Parse command line arguments"""
    parser = argparse.ArgumentParser(description="Run the agent with different LLM providers")
    parser.add_argument("--provider", choices=["anthropic", "gemini"], default="anthropic", 
                      help="LLM provider to use (default: anthropic)")
    parser.add_argument("--model", default=None, 
                      help="Specific model to use (defaults to provider's default)")
    parser.add_argument("--save", action="store_true", 
                      help="Save conversation history to JSON")
    parser.add_argument("--prompt", default=None,
                      help="Path to a file containing the system prompt")
    parser.add_argument("--tool-descriptions", default=None,
                      help="Path to a JSON file containing tool descriptions")
    parser.add_argument("--log-file", default=None,
                      help="Path to a custom log file")
    return parser.parse_args()

async def main():
    # Parse command line arguments
    args = parse_args()
    
    # Update logging if custom log file provided
    if args.log_file:
        setup_logging(log_file=args.log_file)
    
    # Setup MCP server connection
    server_script = Path(__file__).parent.parent / "mcp/interpreter_server_librechat.py"
    server_params = StdioServerParameters(
        command="python",
        args=[str(server_script)],
        env=None
    )
    
    logger.info(f"Connecting to MCP server: {server_script}")
    
    # Load tool descriptions and system prompt
    tool_descriptions = load_tool_descriptions(args.tool_descriptions)
    system_prompt = load_system_prompt(args.prompt, tool_descriptions)
    
    # Initialize the appropriate LLM provider
    if args.provider == "anthropic":
        model = args.model if args.model else "claude-3-5-haiku-20241022"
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
        user_input = "Could you follow the Test Workflow to check whether you can finish a complete exemplary experiment? Please make sure you only call one MCP tool at a time in each of your response."
        conversation_history = []
        
        try:
            while True:
                # Add user message to history
                conversation_history.append({"role": "user", "content": user_input})
                logger.info(f"User: {user_input}")
                
                # Get LLM response
                llm_response = await llm_provider.generate_response(conversation_history)
                logger.info(f"Assistant: {llm_response}")
                # print(f"\nAssistant: {llm_response}")
                
                # Extract tool calls
                tool_calls = extract_tool_calls(llm_response)
                
                # Process any tool calls found
                tool_results = []
                modified_response = llm_response

                for tool_call in tool_calls:
                    try:
                        tool_name = tool_call["tool"]
                        parameters = tool_call["parameters"]
                        
                        logger.info(f"Executing tool: {tool_name}")
                        logger.info(f"Parameters: {parameters}")
                        
                        # Call the actual tool
                        result = await client._session.call_tool(tool_name, parameters)
                        
                        # Extract human-readable content from the result
                        result_content = extract_tool_result_content(result)
                        logger.info(f"Tool result: {result_content}")
                        
                        # Check if this is an image result
                        is_image_result = "[Image saved to" in result_content
                        
                        # Store result for conversation history - with special handling for images
                        tool_result = {
                            "tool_name": tool_name,
                            "parameters": parameters,
                            "result": result_content
                        }
                        
                        # For image results, add additional metadata if available
                        if is_image_result:
                            # Extract path from result content
                            import re
                            path_match = re.search(r"\[Image saved to ([^\]]+)", result_content)
                            if path_match:
                                image_path = path_match.group(1).strip()
                                if Path(image_path).exists():
                                    # Add image analysis to the tool result
                                    from llm4xray.agent.helpers import analyze_image_content
                                    analysis = analyze_image_content(image_path)
                                    tool_result["image_metadata"] = analysis
                        
                        tool_results.append(tool_result)
                        
                        # Replace tool call with result in the response for display purposes
                        tool_call_json = tool_call
                        tool_call_str = str(tool_call_json).replace("'", '"')
                        tool_call_with_tags = f"<tool_call>{tool_call_str}</tool_call>"
                        
                        # Create a token-efficient result message
                        if is_image_result:
                            result_text = f"[Tool '{tool_name}' was called and returned an image]"
                        else:
                            # For non-image results, include the full result content
                            result_text = f"[Tool '{tool_name}' was called and returned: {result_content}]"
                            
                        modified_response = modified_response.replace(tool_call_with_tags, result_text)
                        
                    except Exception as e:
                        error_msg = f"Error executing tool: {str(e)}"
                        logger.error(error_msg)
                        import traceback
                        traceback.print_exc()
                        logger.error(traceback.format_exc())

                # Print the modified response with tool results
                if tool_results:
                    logger.info(f"Modified response with tool results: {modified_response}")
                    
                    # Add assistant response and tool results to history
                    conversation_history.append({"role": "assistant", "content": llm_response})
                    
                    # Add tool results to history - with efficient handling of images
                    tool_results_message = "Tool results:\n"
                    for result in tool_results:
                        # Check if this is an image result
                        is_image_result = "[Image saved to" in result["result"]
                        
                        if is_image_result and "image_metadata" in result:
                            # Use a token-efficient description instead of raw image data
                            metadata = result["image_metadata"]
                            tool_results_message += (
                                f"Tool '{result['tool_name']}' returned an image: "
                                f"{metadata.get('description', 'Image data')}. "
                                f"Dimensions: {metadata.get('dimensions', 'unknown')}. "
                                f"Format: {metadata.get('format', 'unknown')}.\n"
                            )
                        else:
                            # For non-image results, include the full result
                            tool_results_message += f"Tool '{result['tool_name']}' returned: {result['result']}\n"
                    
                    logger.info(f"Tool results: {tool_results_message}")
                    conversation_history.append({"role": "user", "content": tool_results_message})
                    
                    # Get LLM interpretation of tool results
                    interpretation = await llm_provider.generate_response(conversation_history)
                    logger.info(f"Assistant's interpretation of results: {interpretation}")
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

# Only run main if this file is executed directly, not imported
if __name__ == "__main__":
    asyncio.run(main())
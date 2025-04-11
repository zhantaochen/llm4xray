#!/usr/bin/env python
"""
Agent that connects to an already-running MCP server.
This assumes the server is already running in a separate terminal.

Usage:
    python agent.py --port 8000 --prompt "Your experiment instructions"
"""

import asyncio
import json
import logging
import os
import sys
import time
import aiohttp
from pathlib import Path
from typing import Dict, List, Any, Optional

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("agent.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("agent")

class ExternalMCPAgent:
    """Agent that communicates with an already-running MCP server."""
    
    def __init__(self, server_url: str, max_iterations: int = 15):
        """Initialize the agent with the URL of the MCP server."""
        self.server_url = server_url
        self.max_iterations = max_iterations
        self.session = None
        self.session_id = None
        self.conversation_history = []
    
    async def connect(self):
        """Connect to the MCP server."""
        self.session = aiohttp.ClientSession()
        logger.info(f"Created HTTP session for server at {self.server_url}")
        print(f"Connected to server at {self.server_url}")
        return self
    
    async def send_command(self, command: Dict[str, Any]) -> Dict[str, Any]:
        """Send a command to the MCP server and get the response."""
        if not self.session:
            raise RuntimeError("Not connected to server")
            
        try:
            logger.debug(f"Sending command: {json.dumps(command)}")
            print(f"\nSending to server: {json.dumps(command)}")
            
            # Send the command to the server
            async with self.session.post(
                self.server_url,
                json=command,
                timeout=aiohttp.ClientTimeout(total=60)
            ) as response:
                # Check response status
                if response.status != 200:
                    error_text = await response.text()
                    error_msg = f"Server returned error status {response.status}: {error_text}"
                    logger.error(error_msg)
                    print(error_msg)
                    return {"error": error_msg}
                
                # Parse response
                try:
                    result = await response.json()
                    logger.debug(f"Received response: {json.dumps(result)}")
                    print(f"Received from server: {json.dumps(result)[:200]}...")
                    return result
                except json.JSONDecodeError as e:
                    response_text = await response.text()
                    error_msg = f"Failed to parse response as JSON: {response_text}"
                    logger.error(error_msg)
                    print(error_msg)
                    return {"error": error_msg}
                    
        except aiohttp.ClientError as e:
            error_msg = f"HTTP error: {str(e)}"
            logger.error(error_msg)
            print(error_msg)
            return {"error": error_msg}
        except asyncio.TimeoutError:
            error_msg = "Request timed out"
            logger.error(error_msg)
            print(error_msg)
            return {"error": error_msg}
        except Exception as e:
            error_msg = f"Error communicating with server: {str(e)}"
            logger.error(error_msg)
            print(error_msg)
            return {"error": error_msg}
    
    async def create_session(self) -> Dict[str, Any]:
        """Create a new session with the MCP server."""
        try:
            # Format command based on MCP protocol
            command = {
                "jsonrpc": "2.0",
                "id": "create_session",
                "method": "tools/call",
                "params": {
                    "name": "create_session",
                    "arguments": {}
                }
            }
            
            logger.info("Creating session...")
            print("Creating session...")
            response = await self.send_command(command)
            
            # Extract session ID from response
            if "result" in response:
                self.session_id = response["result"].get("session_id")
                logger.info(f"Session created with ID: {self.session_id}")
                print(f"Session created with ID: {self.session_id}")
            else:
                logger.error(f"Failed to create session: {response}")
                print(f"Failed to create session: {response}")
                
            return response
            
        except Exception as e:
            logger.error(f"Error creating session: {e}")
            print(f"Error creating session: {e}")
            return {"error": str(e)}
    
    async def send_message(self, content: str) -> Dict[str, Any]:
        """Send a message to the LLM."""
        if not self.session_id:
            logger.error("No active session")
            print("No active session")
            return {"error": "No active session"}
            
        try:
            # Add user message to history
            self.conversation_history.append({"role": "user", "content": content})
            
            # Format command
            command = {
                "jsonrpc": "2.0",
                "id": "send_message",
                "method": "tools/call",
                "params": {
                    "name": "send_message",
                    "arguments": {
                        "session_id": self.session_id,
                        "message": {"role": "user", "content": content}
                    }
                }
            }
            
            logger.info(f"Sending message to LLM: {content[:50]}...")
            print(f"Sending message to LLM: {content[:50]}...")
            response = await self.send_command(command)
            
            # Extract assistant message from response
            if "result" in response and "message" in response["result"]:
                assistant_message = response["result"]["message"]
                self.conversation_history.append(assistant_message)
                message_preview = assistant_message.get('content', '')[:100]
                logger.info(f"Received response: {message_preview}...")
                print(f"Received response: {message_preview}...")
                
                # Check for tool calls
                tool_calls = assistant_message.get("tool_calls", [])
                if tool_calls:
                    logger.info(f"Response contains {len(tool_calls)} tool call(s)")
                    print(f"Response contains {len(tool_calls)} tool call(s)")
                    for i, call in enumerate(tool_calls):
                        logger.info(f"Tool call {i+1}: {call.get('name', 'Unknown')}")
                        print(f"Tool call {i+1}: {call.get('name', 'Unknown')}")
            else:
                logger.error(f"Failed to send message: {response}")
                print(f"Failed to send message: {response}")
                
            return response
            
        except Exception as e:
            logger.error(f"Error sending message: {e}")
            print(f"Error sending message: {e}")
            return {"error": str(e)}
    
    async def execute_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a tool with the given name and arguments."""
        try:
            # Format command
            command = {
                "jsonrpc": "2.0",
                "id": tool_name,
                "method": "tools/call",
                "params": {
                    "name": tool_name,
                    "arguments": arguments
                }
            }
            
            logger.info(f"Executing tool: {tool_name}")
            print(f"Executing tool: {tool_name}")
            logger.debug(f"Tool arguments: {arguments}")
            
            response = await self.send_command(command)
            
            if "result" in response:
                result_preview = str(response['result'])[:100]
                logger.info(f"Tool execution successful: {result_preview}...")
                print(f"Tool execution successful: {result_preview}...")
            else:
                logger.error(f"Tool execution failed: {response}")
                print(f"Tool execution failed: {response}")
                
            return response
            
        except Exception as e:
            logger.error(f"Error executing tool: {e}")
            print(f"Error executing tool: {e}")
            return {"error": str(e)}
    
    async def continue_conversation(self) -> Dict[str, Any]:
        """Continue the conversation after tool calls."""
        if not self.session_id:
            logger.error("No active session")
            print("No active session")
            return {"error": "No active session"}
            
        try:
            # Format command
            command = {
                "jsonrpc": "2.0",
                "id": "continue_conversation",
                "method": "tools/call",
                "params": {
                    "name": "continue_conversation",
                    "arguments": {
                        "session_id": self.session_id
                    }
                }
            }
            
            logger.info("Continuing conversation...")
            print("Continuing conversation...")
            response = await self.send_command(command)
            
            # Extract assistant message from response
            if "result" in response and "message" in response["result"]:
                assistant_message = response["result"]["message"]
                self.conversation_history.append(assistant_message)
                message_preview = assistant_message.get('content', '')[:100]
                logger.info(f"Received response: {message_preview}...")
                print(f"Received response: {message_preview}...")
                
                # Check for tool calls
                tool_calls = assistant_message.get("tool_calls", [])
                if tool_calls:
                    logger.info(f"Response contains {len(tool_calls)} tool call(s)")
                    print(f"Response contains {len(tool_calls)} tool call(s)")
            else:
                logger.error(f"Failed to continue conversation: {response}")
                print(f"Failed to continue conversation: {response}")
                
            return response
            
        except Exception as e:
            logger.error(f"Error continuing conversation: {e}")
            print(f"Error continuing conversation: {e}")
            return {"error": str(e)}
        
    async def get_tool_list(self) -> List[str]:
        """Get the list of available tools from the MCP server."""
        try:
            # Format command
            command = {
                "jsonrpc": "2.0",
                "id": "list_tools",
                "method": "tools/list",
                "params": {}
            }
            
            logger.info("Getting list of tools...")
            print("Getting list of tools...")
            response = await self.send_command(command)
            print(f"Response from server: {response}")

            if "result" in response:
                tools = response["result"].get("tools", [])
                logger.info(f"Available tools: {tools}")
                print(f"Available tools: {tools}")
                return tools
            else:
                logger.error(f"Failed to get tool list: {response}")
                print(f"Failed to get tool list: {response}")
                return []
                
        except Exception as e:
            logger.error(f"Error getting tool list: {e}")
            print(f"Error getting tool list: {e}")
            return []
    
    async def run_workflow(self, initial_prompt: str, goal_check_function=None):
        """Run the agent workflow with an initial prompt."""
        logger.info(f"Starting workflow with prompt: {initial_prompt[:50]}...")
        print(f"Starting workflow with prompt: {initial_prompt[:50]}...")
        
        # Create session
        create_session_response = await self.create_session()
        if "error" in create_session_response or not self.session_id:
            logger.error("Failed to create session, cannot continue workflow")
            print("Failed to create session, cannot continue workflow")
            return {
                "success": False,
                "error": "Failed to create session",
                "conversation": self.conversation_history
            }
        
        # Send initial prompt
        response = await self.send_message(initial_prompt)
        if "error" in response:
            logger.error(f"Failed to send initial prompt: {response}")
            print(f"Failed to send initial prompt: {response}")
            return {
                "success": False,
                "error": "Failed to send initial prompt",
                "conversation": self.conversation_history
            }
        
        iteration_count = 0
        while iteration_count < self.max_iterations:
            iteration_count += 1
            logger.info(f"Iteration {iteration_count}/{self.max_iterations}")
            print(f"Iteration {iteration_count}/{self.max_iterations}")
            
            # Check if there are tool calls in the response
            assistant_message = self.conversation_history[-1] if self.conversation_history else {}
            tool_calls = assistant_message.get("tool_calls", [])
            
            if not tool_calls:
                logger.info("No tool calls in response, checking if goal is achieved")
                print("No tool calls in response, checking if goal is achieved")
                
                # Check if goal is achieved
                if goal_check_function and goal_check_function(self.conversation_history):
                    logger.info("Goal achieved, ending workflow")
                    print("Goal achieved, ending workflow")
                    return {
                        "success": True,
                        "iterations": iteration_count,
                        "conversation": self.conversation_history
                    }
                
                # No tool calls and goal not achieved
                logger.info("No tool calls and goal not achieved, workflow paused")
                print("No tool calls and goal not achieved, workflow paused")
                
                # Ask user if they want to continue
                user_input = input("Continue workflow? (y/n): ")
                if user_input.lower() != 'y':
                    logger.info("User chose to end workflow")
                    print("Ending workflow")
                    break
                
                # Get user message
                user_message = input("Enter message to continue: ")
                response = await self.send_message(user_message)
                if "error" in response:
                    logger.error(f"Failed to send user message: {response}")
                    print(f"Failed to send user message: {response}")
                    break
                
                continue
            
            # Process each tool call
            for tool_call in tool_calls:
                tool_name = tool_call.get("name")
                arguments = tool_call.get("arguments", {})
                tool_call_id = tool_call.get("id")
                
                # Execute the tool
                tool_result = await self.execute_tool(tool_name, arguments)
                
                # Format tool result as a message
                if "result" in tool_result:
                    tool_result_content = json.dumps(tool_result["result"])
                else:
                    tool_result_content = json.dumps({"error": "Tool execution failed"})
                
                tool_result_message = {
                    "role": "tool",
                    "tool_call_id": tool_call_id,
                    "name": tool_name,
                    "content": tool_result_content
                }
                
                # Add tool result to history
                self.conversation_history.append(tool_result_message)
            
            # Continue conversation with tool results
            response = await self.continue_conversation()
            if "error" in response:
                logger.error(f"Failed to continue conversation: {response}")
                print(f"Failed to continue conversation: {response}")
                return {
                    "success": False,
                    "error": "Failed to continue conversation",
                    "iterations": iteration_count,
                    "conversation": self.conversation_history
                }
            
            # Check if goal is achieved
            if goal_check_function and goal_check_function(self.conversation_history):
                logger.info("Goal achieved, ending workflow")
                print("Goal achieved, ending workflow")
                return {
                    "success": True,
                    "iterations": iteration_count,
                    "conversation": self.conversation_history
                }
        
        # Max iterations reached
        if iteration_count >= self.max_iterations:
            logger.info("Maximum iterations reached, ending workflow")
            print("Maximum iterations reached, ending workflow")
        else:
            logger.info("Workflow completed")
            print("Workflow completed")
            
        return {
            "success": True,
            "iterations": iteration_count,
            "conversation": self.conversation_history
        }
    
    async def close(self):
        """Close the connection to the MCP server."""
        if self.session:
            await self.session.close()
            logger.info("Closed HTTP session")
            print("Closed HTTP session")

async def main():
    """Main function to run the agent."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Run an LLM agent with external MCP server")
    parser.add_argument("--server-url", type=str, default="http://localhost:8000/",
                        help="URL of the MCP server (default: http://localhost:8000/)")
    parser.add_argument("--prompt", type=str, 
                        default="Run an X-ray diffraction experiment on the sample in beamline B.",
                        help="Initial prompt for the workflow")
    parser.add_argument("--output", type=str, default="experiment_results.json",
                        help="Path to save the workflow results")
    parser.add_argument("--max-iterations", type=int, default=15,
                        help="Maximum number of iterations")
    args = parser.parse_args()
    
    # Create and connect the agent
    agent = await ExternalMCPAgent(args.server_url, args.max_iterations).connect()

    try:
        # Example goal check function
        def goal_achieved(conversation):
            # Example: Check if the last few messages contain keywords indicating completion
            last_messages = conversation[-3:] if len(conversation) >= 3 else conversation
            completion_indicators = ["experiment complete", "analysis finished", "results obtained", "experiment is complete"]
            
            for msg in last_messages:
                content = msg.get("content", "").lower() if isinstance(msg, dict) else ""
                if any(indicator in content for indicator in completion_indicators):
                    return True
            return False
        
        # Run the workflow
        # result = await agent.run_workflow(args.prompt, goal_achieved)
        result = await agent.get_tool_list()
        
        # # Save the results
        # with open(args.output, "w") as f:
        #     json.dump(result, f, indent=2)
            
        # print(f"Workflow completed. Results saved to {args.output}")
        
    except Exception as e:
        logger.error(f"Error running workflow: {e}", exc_info=True)
        print(f"Error running workflow: {e}")
    finally:
        # Close the agent
        await agent.close()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nWorkflow interrupted by user")
    except Exception as e:
        print(f"Unhandled exception: {e}")
        import traceback
        traceback.print_exc()
"""
Helper functions for the agent implementation.
"""
import os
import json
import re
from pathlib import Path
import datetime

# Import the shared logger
from llm4xray.agent.logging_utils import get_logger

# Create a logger for this module
logger = get_logger(__name__)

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
        logger.error(f"Error extracting result content: {str(e)}")
        return f"Error extracting result content: {str(e)}"

def load_tool_descriptions(custom_path=None):
    """
    Load tool descriptions from a JSON file.
    Returns a dictionary of tool descriptions.
    
    Args:
        custom_path (str or Path, optional): Custom path to tool descriptions file
    
    Returns:
        dict: Dictionary of tool descriptions
    """
    # First check the custom path if provided
    if custom_path:
        custom_path = Path(custom_path)
        if custom_path.exists():
            try:
                logger.info(f"Loading tool descriptions from custom path: {custom_path}")
                with open(custom_path, 'r') as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Error loading tool descriptions from {custom_path}: {e}")
    
    # Look for the tool descriptions in several possible locations
    possible_paths = [
        Path(__file__).parent / "tool_descriptions.json",  # Same directory
        Path(__file__).parent.parent / "mcp/tool_descriptions.json",  # MCP directory
        Path(__file__).parent.parent / "tool_descriptions.json",  # Project root
    ]
    
    for path in possible_paths:
        if path.exists():
            try:
                logger.info(f"Loading tool descriptions from {path}")
                with open(path, 'r') as f:
                    return json.load(f)
            except json.JSONDecodeError as e:
                logger.error(f"Error parsing tool descriptions from {path}: {e}")
                break
            except Exception as e:
                logger.error(f"Error loading tool descriptions from {path}: {e}")
                break
    
    # Fallback to default tool descriptions if file not found or error occurred
    logger.warning("Using default tool descriptions")
    return {
        "create_session": {
            "description": "Creates a new session for interaction",
            "parameters": {},
            "returns": "Session information including session ID"
        }
    }

def load_system_prompt(prompt_path=None, tool_descriptions=None):
    """
    Load system prompt from a file or use the default.
    
    Args:
        prompt_path (str or Path, optional): Path to a custom prompt file
        tool_descriptions (dict, optional): Pre-loaded tool descriptions
                                           (will be loaded if None)
    
    Returns:
        str: Formatted system prompt
    """
    # Load tool descriptions if not provided
    if tool_descriptions is None:
        tool_descriptions = load_tool_descriptions()
    
    # Handle prompt path
    if prompt_path and Path(prompt_path).exists():
        logger.info(f"Loading system prompt from {prompt_path}")
        prompt_path = Path(prompt_path)
    else:
        # Use default prompt
        default_path = Path(__file__).parent / "default_prompt.md"
        if Path(default_path).exists():
            logger.info(f"Using default prompt from {default_path}")
            prompt_path = default_path
        else:
            logger.info("Default prompt file not found, using built-in prompt")
            # Return the built-in prompt
            return f"""
            You are an AI assistant with access to external tools through a Model Context Protocol (MCP).
            
            Available tools:
            {json.dumps(tool_descriptions, indent=2)}
            
            When you need to use a tool, output exactly one JSON object in the following format inside <tool_call></tool_call> tags:
            
            ```json
            <tool_call>
            {{
                "tool": "tool_name",
                "parameters": {{}}
            }}
            </tool_call>
            ```
            
            After receiving tool results, you should interpret them and continue the conversation.
            Start by creating a session before using other tools.
            """
    
    # Read the prompt content
    with open(prompt_path, 'r') as f:
        prompt_content = f.read()
            
    # Format the prompt with tool descriptions
    if "{tool_descriptions}" in prompt_content:
        prompt_content = prompt_content.replace("{tool_descriptions}", json.dumps(tool_descriptions, indent=2))
    
    return prompt_content

def extract_tool_calls(response_text):
    """
    Extract tool calls from response text using regex.
    
    Args:
        response_text (str): The response text from the LLM
        
    Returns:
        list: List of dicts containing tool calls
    """
    tool_calls = []
    tool_call_pattern = r"<tool_call>(.*?)</tool_call>"
    matches = re.findall(tool_call_pattern, response_text, re.DOTALL)
    
    for match in matches:
        try:
            tool_call = json.loads(match.strip())
            tool_calls.append(tool_call)
        except json.JSONDecodeError:
            logger.error(f"Failed to parse tool call JSON: {match}")
    
    return tool_calls

def save_conversation_to_json(conversation_history, file_path=None):
    """
    Save the conversation history to a JSON file.
    
    Args:
        conversation_history (list): List of conversation messages
        file_path (str or Path, optional): Custom file path
        
    Returns:
        Path: Path where conversation was saved
    """
    if file_path is None:
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        conversation_dir = Path(__file__).parent / "conversations"
        conversation_dir.mkdir(exist_ok=True)
        file_path = conversation_dir / f"conversation_{timestamp}.json"
    
    file_path = Path(file_path)
    
    with open(file_path, 'w') as f:
        json.dump(conversation_history, f, indent=2)
    
    logger.info(f"Conversation saved to {file_path}")
    return file_path

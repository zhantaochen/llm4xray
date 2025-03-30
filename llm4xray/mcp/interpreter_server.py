import importlib.util
import os
import sys
from typing import Any, Dict, List, Optional
import inspect
import ast
import argparse

from mcp.server.fastmcp import FastMCP, Context

# Create the MCP server
mcp = FastMCP("Python Interpreter")

# Import a module from a file path
def import_module_from_path(module_name: str, module_path: str):
    """Import a module from a file path with a custom name."""
    try:
        spec = importlib.util.spec_from_file_location(module_name, module_path)
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        return module
    except Exception as e:
        print(f"Error importing module from {module_path}: {e}")
        return None

# Function to get all callable functions from a module
def get_module_functions(module):
    """Extract all functions from a module."""
    functions = {}
    if module:
        for name, obj in inspect.getmembers(module):
            if inspect.isfunction(obj) and not name.startswith('_'):
                functions[name] = obj
    return functions

# Tool to list available functions
@mcp.tool()
def list_functions(ctx: Context) -> str:
    """List all available functions in the loaded module."""
    module_name = os.environ.get("MODULE_NAME", "custom_module")
    module_path = os.environ.get("MODULE_PATH")
    
    if not module_path:
        return "MODULE_PATH environment variable not set. Please set it to the path of your Python file."
    
    module = import_module_from_path(module_name, module_path)
    
    if not module:
        return f"Failed to import module from {module_path}."
    
    functions = get_module_functions(module)
    
    if not functions:
        return "No functions found in the module."
    
    result = f"Available functions in {module_path}:\n\n"
    for name, func in functions.items():
        signature = inspect.signature(func)
        doc = func.__doc__ or "No documentation available."
        result += f"## {name}{signature}\n{doc}\n\n"
    
    return result

# Tool to execute a function
@mcp.tool()
def execute_function(function_name: str, arguments: str = "", ctx: Context = None) -> str:
    """
    Execute a function from the loaded module.
    
    Args:
        function_name: The name of the function to execute
        arguments: A string representing the arguments to pass to the function in Python syntax
                  (e.g., '1, 2' or 'x=1, y=2' or '[1, 2, 3]'). Can be empty for functions with no arguments.
    """
    module_name = os.environ.get("MODULE_NAME", "custom_module")
    module_path = os.environ.get("MODULE_PATH")
    
    if not module_path:
        return "MODULE_PATH environment variable not set. Please set it to the path of your Python file."
    
    module = import_module_from_path(module_name, module_path)
    
    if not module:
        return f"Failed to import module from {module_path}."
    
    functions = get_module_functions(module)
    
    if function_name not in functions:
        available = ", ".join(functions.keys())
        return f"Function '{function_name}' not found. Available functions: {available}"
    
    func = functions[function_name]
    
    try:
        # Parse the arguments string into actual Python objects
        if arguments.strip():
            args_code = f"[{arguments}]"
            args_list = ast.literal_eval(args_code)
            result = func(*args_list)
        else:
            result = func()
        
        # Convert the result to a string
        return f"Result: {result}"
    except Exception as e:
        return f"Error executing function: {e}"

# Tool to execute Python code
@mcp.tool()
def execute_code(code: str, ctx: Context) -> str:
    """
    Execute arbitrary Python code with access to the loaded module.
    
    Args:
        code: Python code to execute
            ```
            result = add(1,2)
            print(f"Summation result: {result}")
            ```
    """
    module_name = os.environ.get("MODULE_NAME", "custom_module")
    module_path = os.environ.get("MODULE_PATH")
    
    if not module_path:
        return "MODULE_PATH environment variable not set. Please set it to the path of your Python file."
    
    module = import_module_from_path(module_name, module_path)
    
    if not module:
        return f"Failed to import module from {module_path}."
    
    # Create a dictionary with the module's globals
    globals_dict = {}
    if module:
        globals_dict.update(module.__dict__)
    
    try:
        # Create a string buffer to capture print statements
        import io
        from contextlib import redirect_stdout
        
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            # Execute the code
            exec(code, globals_dict)
            
        output = buffer.getvalue()
        if output:
            return f"Output:\n{output}"
        else:
            return "Code executed successfully (no output)."
    except Exception as e:
        return f"Error executing code: {e}"

def main():
    parser = argparse.ArgumentParser(description="Python Interpreter MCP Server")
    parser.add_argument("--module-path", "-path", type=str, default="functions.py",
                        help="Path to the Python module to load")
    parser.add_argument("--module-name", "-name", type=str, default="custom_module", 
                        help="Name to assign to the loaded module (default: custom_module)")
    
    args, unknown = parser.parse_known_args()
    
    if args.module_path:
        os.environ["MODULE_PATH"] = args.module_path
    if args.module_name:
        os.environ["MODULE_NAME"] = args.module_name
    
    # Check if MODULE_PATH is set
    if "MODULE_PATH" not in os.environ:
        print("Warning: MODULE_PATH not set. Please use --module-path option or set MODULE_PATH environment variable.")
    
    # Run the MCP server
    mcp.run()

if __name__ == "__main__":
    main()
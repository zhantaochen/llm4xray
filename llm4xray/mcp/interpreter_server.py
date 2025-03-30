# interpreter_server.py
import importlib.util
import os
import sys
from typing import Any, Dict, List, Optional
import inspect
import ast

from mcp.server.fastmcp import FastMCP, Context

# Create the MCP server
mcp = FastMCP("Python Interpreter")

# Import the functions module
def import_functions(module_path: str):
    """Import a module from a file path."""
    try:
        spec = importlib.util.spec_from_file_location("functions", module_path)
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        sys.modules["functions"] = module
        spec.loader.exec_module(module)
        return module
    except Exception as e:
        print(f"Error importing functions module: {e}")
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
    """List all available functions in the functions module."""
    functions_path = os.environ.get("FUNCTIONS_PATH", "functions.py")
    module = import_functions(functions_path)
    
    if not module:
        return "Failed to import functions module."
    
    functions = get_module_functions(module)
    
    if not functions:
        return "No functions found in the module."
    
    result = "Available functions:\n\n"
    for name, func in functions.items():
        signature = inspect.signature(func)
        doc = func.__doc__ or "No documentation available."
        result += f"## {name}{signature}\n{doc}\n\n"
    
    return result

# Tool to execute a function
@mcp.tool()
def execute_function(function_name: str, arguments: str, ctx: Context) -> str:
    """
    Execute a function from the functions module.
    
    Args:
        function_name: The name of the function to execute
        arguments: A string representing the arguments to pass to the function in Python syntax
                  (e.g., '1, 2' or 'x=1, y=2' or '[1, 2, 3]')
    """
    functions_path = os.environ.get("FUNCTIONS_PATH", "functions.py")
    module = import_functions(functions_path)
    
    if not module:
        return "Failed to import functions module."
    
    functions = get_module_functions(module)
    
    if function_name not in functions:
        available = ", ".join(functions.keys())
        return f"Function '{function_name}' not found. Available functions: {available}"
    
    func = functions[function_name]
    
    try:
        # Parse the arguments string into actual Python objects
        args_code = f"[{arguments}]"
        args_list = ast.literal_eval(args_code)
        
        # Execute the function with the provided arguments
        result = func(*args_list)
        
        # Convert the result to a string
        return f"Result: {result}"
    except Exception as e:
        return f"Error executing function: {e}"

# Tool to execute Python code
@mcp.tool()
def execute_code(code: str, ctx: Context) -> str:
    """
    Execute arbitrary Python code with access to the functions module.
    
    Args:
        code: Python code to execute
            ```
            result = add(1,2)
            print(f"Summation result: {result}")
            ```
    """
    functions_path = os.environ.get("FUNCTIONS_PATH", "functions.py")
    module = import_functions(functions_path)
    
    if not module:
        return "Failed to import functions module."
    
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

if __name__ == "__main__":
    mcp.run()
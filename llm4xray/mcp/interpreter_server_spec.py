'''
Model context protocol (MCP) created by Claude-3.7
'''

import importlib.util
import os
import sys
from typing import Any, Dict, List, Optional
import inspect
import ast
import argparse
import uuid

import io
import matplotlib.pyplot as plt
from matplotlib import cm
import numpy as np

from mcp.server.fastmcp import FastMCP, Context, Image
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route, Mount
from mcp.server.sse import SseServerTransport
import uvicorn

# Add the directory containing xrayexpt.py to the Python path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# Create the MCP server
mcp = FastMCP("Python Interpreter")

# Global state to store user sessions and objects
sessions = {}

# Import a module from a file path
def import_module_from_path(module_name: str, module_path: str):
    """Import a module from a file path with a custom name."""
    import importlib.util
    import sys
    
    try:
        # Handle the case where module_path might be a string from the previous implementation
        if isinstance(module_path, str) and not os.path.exists(module_path):
            # If the path doesn't exist, try constructing it from the current directory
            module_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "xrayexpt.py")
        
        # Now import the module from the file path
        spec = importlib.util.spec_from_file_location(module_name, module_path)
        if spec is None or spec.loader is None:
            print(f"Failed to create spec for module {module_name} from {module_path}")
            return None
            
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        print(f"Successfully imported {module_name} from {module_path}")
        return module
    except Exception as e:
        print(f"Error importing module from {module_path}: {e}")
        # Return None on error, not a string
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

@mcp.tool()
def load_env(env_file: str, ctx: Context = None) -> dict:
    """
    Load environment variables from the specified .env file.
    
    Args:
        env_file (str): Path to the .env file to load
        ctx (Context): MCP tool context
    
    Returns:
        dict: A dictionary of loaded environment variables
    """
    import os
    from dotenv import load_dotenv

    # Ensure the file exists before attempting to load
    if not os.path.exists(env_file):
        raise FileNotFoundError(f"Environment file not found: {env_file}")

    # Load the environment variables
    load_dotenv(env_file, override=True)

    # Collect and return the loaded variables
    loaded_vars = {
        key: value 
        for key, value in os.environ.items() 
        if any(key.startswith(prefix) for prefix in ['PROJECT_', 'MCP_', 'XRAY_'])  # Optional: filter relevant vars
    }

    return loaded_vars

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

# Tool to create a new session
@mcp.tool()
def create_session(ctx: Context = None) -> str:
    """
    Create a new session with its own global state.
    
    Returns:
        A session ID that can be used to reference this session in other calls.
    """
    session_id = str(uuid.uuid4())
    sessions[session_id] = {
        "globals": {},
        "objects": {},
        "current_object": None
    }
    
    # Import the module into this session's globals
    module_name = os.environ.get("MODULE_NAME", "custom_module")
    module_path = os.environ.get("MODULE_PATH")
    
    print(f"Creating session {session_id} with MODULE_PATH={module_path}")
    
    if not module_path:
        return f"Warning: MODULE_PATH not set. Created session {session_id} with empty environment."
    
    module = import_module_from_path(module_name, module_path)
    
    if module:
        sessions[session_id]["globals"].update(module.__dict__)
        return f"Created new session with ID: {session_id}"
    else:
        return f"Created session {session_id}, but failed to import module from {module_path}."

# Tool to close an existing session
@mcp.tool()
def close_session(session_id: str = None, ctx: Context = None) -> str:
    """
    Close an existing session and clean up its resources.
    
    Args:
        session_id: The ID of the session to close. If not provided, 
                   will attempt to close the current session.
    
    Returns:
        A message indicating whether the session was successfully closed.
    """
    if session_id is None:
        return "Error: No session_id provided. Please specify a session to close."
    
    if session_id not in sessions:
        return f"Error: Session {session_id} not found."
    
    try:
        # Perform any cleanup needed for session objects
        session_objects = sessions[session_id].get("objects", {})
        for obj_name, obj in session_objects.items():
            # Close any resources that need explicit closing
            if hasattr(obj, "close") and callable(getattr(obj, "close")):
                try:
                    obj.close()
                except Exception as e:
                    print(f"Warning: Failed to close object {obj_name}: {str(e)}")
        
        # Remove the session from the sessions dictionary
        del sessions[session_id]
        return f"Successfully closed session with ID: {session_id}"
    
    except Exception as e:
        return f"Error closing session {session_id}: {str(e)}"

# Tool to execute a function and store the result
@mcp.tool()
def execute_function(function_name: str, arguments: str = "", session_id: str = None, store_as: str = None, ctx: Context = None) -> str:
    """
    Execute a function from the loaded module and optionally store the result.
    
    Args:
        function_name: The name of the function to execute
        arguments: A string representing the arguments to pass to the function in Python syntax
                  (e.g., '1, 2' or 'x=1, y=2' or '[1, 2, 3]'). Can be empty for functions with no arguments.
        session_id: The session ID to use. If not provided, a new session will be created.
        store_as: If provided, the result will be stored with this name in the session for later use.
    """
    # Create a new session if none provided
    if not session_id:
        session_id = str(uuid.uuid4())
        sessions[session_id] = {
            "globals": {},
            "objects": {},
            "current_object": None
        }
        print(f"Created new session {session_id}")
    elif session_id not in sessions:
        return f"Session {session_id} not found. Please create a new session or provide a valid session ID."
    
    session = sessions[session_id]
    print(f"Using session {session_id} with {len(session['objects'])} objects")
    
    # Import the module if not already in this session
    if not session["globals"]:
        module_name = os.environ.get("MODULE_NAME", "custom_module")
        module_path = os.environ.get("MODULE_PATH")
        
        if not module_path:
            return "MODULE_PATH environment variable not set. Please set it to the path of your Python file."
        
        module = import_module_from_path(module_name, module_path)
        
        if module:
            session["globals"].update(module.__dict__)
        else:
            return f"Failed to import module from {module_path}."
    
    # Look for the function in the session's globals
    func = None
    if function_name in session["globals"]:
        func = session["globals"][function_name]
        if not callable(func):
            return f"{function_name} is not a callable function."
    else:
        # Try to get it from the module again
        module_name = os.environ.get("MODULE_NAME", "custom_module")
        module_path = os.environ.get("MODULE_PATH")
        
        if module_path:
            module = import_module_from_path(module_name, module_path)
            if module:
                functions = get_module_functions(module)
                if function_name in functions:
                    func = functions[function_name]
                    # Add it to the session's globals
                    session["globals"][function_name] = func
    
    if not func:
        return f"Function '{function_name}' not found in session {session_id}."
    
    # try:
        # Parse the arguments string into actual Python objects
        # if arguments.strip():
        #     args_code = f"[{arguments}]"
        #     args_list = ast.literal_eval(args_code)
        #     result = func(*args_list)
        # else:
        #     result = func()

#         args = []
#         kwargs = {}
        
#         if arguments.strip():
#             # Simple approach: Execute a wrapper function that parses the arguments directly
#             code_to_execute = f"""
# def execute_with_args(**kwargs_temp):
#     # Any positional args will be in kwargs_temp['args']
#     # Any keyword args will be properly collected
#     return kwargs_temp
# result = execute_with_args({arguments})
# """
#             local_vars = {'result': None}
#             exec(code_to_execute, {}, local_vars)
            
#             # Get the result from our execution
#             result_dict = local_vars.get('result', {})
            
#             # Check if 'args' is in the dict - if so, these are positional arguments
#             if 'args' in result_dict:
#                 args = result_dict.pop('args')
#                 if not isinstance(args, (list, tuple)):
#                     args = [args]  # Convert single value to list
            
#             # Everything else is a keyword argument
#             kwargs = {k: v for k, v in result_dict.items()}
            
#             print(f"Parsed arguments: args={args}, kwargs={kwargs}")
        
#         # Call the method with the appropriate arguments
#         print(f"Calling {func} with args={args}, kwargs={kwargs}")
#         result = func(*args, **kwargs)

    try:
        # Parse and process the arguments
        code_to_execute = f"""
def execute_with_args(**kwargs_temp):
    return kwargs_temp
result = execute_with_args({arguments})
"""
        local_vars = {'result': None}
        exec(code_to_execute, {}, local_vars)
        result_dict = local_vars.get('result', {})
        
        # Replace object name references with actual objects from the session
        args = []
        kwargs = {}
        
        if 'args' in result_dict:
            args = result_dict.pop('args')
            if not isinstance(args, (list, tuple)):
                args = [args]
        
        # Process each keyword argument
        for key, value in result_dict.items():
            # Check if the value is a string that matches an object name in the session
            if isinstance(value, str) and value in session["objects"]:
                kwargs[key] = session["objects"][value]
            else:
                kwargs[key] = value
        
        # Execute the function
        result = func(*args, **kwargs)
        
        # Store the result if requested
        if store_as:
            print(f"Storing result as '{store_as}' in session {session_id}")
            session["objects"][store_as] = result
            session["current_object"] = store_as
            print(f"Session {session_id} now has {len(session['objects'])} objects")
            return f"Stored result as '{store_as}' in session {session_id}. Result: {result}"
        
        # Convert the result to a string
        return f"Result in session {session_id}: {result}"
    except Exception as e:
        import traceback
        error_traceback = traceback.format_exc()
        return f"Error executing function in session {session_id}: {e}\n\nTraceback:\n{error_traceback}"

# Tool to execute Python code within a session
@mcp.tool()
def execute_code(code: str, session_id: str = None, store_as: str = None, ctx: Context = None) -> str:
    """
    Execute arbitrary Python code within a session.
    
    Args:
        code: Python code to execute
            ```
            result = add(1,2)
            print(f"Summation result: {result}")
            ```
        session_id: The session ID to use. If not provided, a new session will be created.
        store_as: If provided, the last expression result will be stored with this name
                 in the session for later use.
    """
    # Create a new session if none provided
    if not session_id:
        session_id = str(uuid.uuid4())
        sessions[session_id] = {
            "globals": {},
            "objects": {},
            "current_object": None
        }
    elif session_id not in sessions:
        return f"Session {session_id} not found. Please create a new session or provide a valid session ID."
    
    session = sessions[session_id]
    
    # Import the module if not already in this session
    if not session["globals"]:
        module_name = os.environ.get("MODULE_NAME", "custom_module")
        module_path = os.environ.get("MODULE_PATH")
        
        if not module_path:
            return "MODULE_PATH environment variable not set. Please set it to the path of your Python file."
        
        module = import_module_from_path(module_name, module_path)
        
        if module:
            session["globals"].update(module.__dict__)
        else:
            return f"Failed to import module from {module_path}."
    
    # Add the session objects to the globals
    for name, obj in session["objects"].items():
        session["globals"][name] = obj
    
    try:
        # Create a string buffer to capture print statements
        import io
        from contextlib import redirect_stdout
        
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            # If we need to capture the last expression value
            if store_as is not None:
                # Wrap the code in a function that returns the last expression value
                code_lines = code.split('\n')
                last_line = code_lines[-1]
                
                # If the last line looks like an expression (not an assignment, etc.)
                if not (last_line.strip().startswith(('if', 'for', 'while', 'def', 'class', 'return')) or 
                        '=' in last_line and not last_line.strip().startswith('assert')):
                    # Replace the last line with a return statement
                    code_lines[-1] = f"__result = {last_line}"
                    modified_code = '\n'.join(code_lines)
                    # Execute and get the result
                    exec(modified_code, session["globals"])
                    if "__result" in session["globals"]:
                        result = session["globals"]["__result"]
                        session["objects"][store_as] = result
                        session["current_object"] = store_as
                else:
                    # Just execute the code normally
                    exec(code, session["globals"])
            else:
                # Execute the code normally
                exec(code, session["globals"])
            
        output = buffer.getvalue()
        
        if store_as is not None and "__result" in session["globals"]:
            del session["globals"]["__result"]  # Clean up
            return f"Stored result as '{store_as}' in session {session_id}.\nOutput:\n{output if output else '(No output)'}"
        elif store_as is not None:
            return f"Code executed in session {session_id} but no value was stored in '{store_as}' (last line was not an expression).\nOutput:\n{output if output else '(No output)'}"
        elif output:
            return f"Output from session {session_id}:\n{output}"
        else:
            return f"Code executed successfully in session {session_id} (no output)."
    except Exception as e:
        return f"Error executing code in session {session_id}: {e}"

# Tool to call a method on a stored object
@mcp.tool()
def call_method(object_name: str, method_name: str, arguments: str = "", session_id: str = None, store_as: str = None, ctx: Context = None) -> str:
    """
    Call a method on a previously stored object.
    
    Args:
        object_name: The name of the stored object
        method_name: The method to call on the object
        arguments: A string representing the arguments to pass to the method.
                  - For positional args: '1, 2, "text"'
                  - For keyword args: 'mu=20, omega=30'
                  - For mixed: '1, 2, key="value"'
        session_id: The session ID to use. If not provided, a new session will be created.
        store_as: If provided, the result will be stored with this name in the session for later use.
    """
    # Validate session
    if not session_id:
        return "Session ID is required to call a method on a stored object."
    if session_id not in sessions:
        return f"Session {session_id} not found. Please create a new session first."
    
    session = sessions[session_id]
    
    # Check if the object exists
    if object_name not in session["objects"]:
        available = ", ".join(session["objects"].keys())
        return f"Object '{object_name}' not found in session {session_id}. Available objects: {available if available else 'none'}"
    
    obj = session["objects"][object_name]
    
    # Check if the method exists
    if not hasattr(obj, method_name):
        methods = [name for name in dir(obj) if callable(getattr(obj, method_name)) and not name.startswith('_')]
        return f"Method '{method_name}' not found on object '{object_name}'. Available methods: {', '.join(methods)}"
    
    method = getattr(obj, method_name)
    
    try:
        args = []
        kwargs = {}
        
        if arguments.strip():
            # Simple approach: Execute a wrapper function that parses the arguments directly
            code_to_execute = f"""
def execute_with_args(**kwargs_temp):
    # Any positional args will be in kwargs_temp['args']
    # Any keyword args will be properly collected
    return kwargs_temp
result = execute_with_args({arguments})
"""
            local_vars = {'result': None}
            exec(code_to_execute, {}, local_vars)
            
            # Get the result from our execution
            result_dict = local_vars.get('result', {})
            
            # Check if 'args' is in the dict - if so, these are positional arguments
            if 'args' in result_dict:
                args = result_dict.pop('args')
                if not isinstance(args, (list, tuple)):
                    args = [args]  # Convert single value to list
            
            # Everything else is a keyword argument
            kwargs = {k: v for k, v in result_dict.items()}
            
            print(f"Parsed arguments: args={args}, kwargs={kwargs}")
        
        # Call the method with the appropriate arguments
        print(f"Calling {object_name}.{method_name} with args={args}, kwargs={kwargs}")
        result = method(*args, **kwargs)
        
        # Store the result if requested
        if store_as:
            session["objects"][store_as] = result
            session["current_object"] = store_as
            return f"Stored result as '{store_as}' in session {session_id}. Result: {result}"
        
        # Convert the result to a string
        return f"Result of {object_name}.{method_name}() in session {session_id}: {result}"
    except Exception as e:
        import traceback
        error_traceback = traceback.format_exc()
        return f"Error calling method {object_name}.{method_name}() in session {session_id}: {e}\n\nTraceback:\n{error_traceback}"

# Tool to execute terminal-like commands on experiment objects
@mcp.tool()
def execute_command(command: str, object_name: str, session_id: str = None, ctx: Context = None):
    """
    Execute a terminal-like command on an experiment object.
    
    Args:
        command: The command to execute (e.g., "mv mu 10.5", "dscan eta -1 1 20", "pstart 2.0")
        object_name: The name of the stored experiment object to operate on
        session_id: The session ID to use
    
    Supported Commands:
        - mv [motor] [pos]: Move a motor to the specified position
        - mvr [motor] [pos]: Move a motor by a relative amount
        - dscan [motor] [start] [finish] [intervals] [time]: Perform a scan
        - pstart [time]: Collect detector image with specified exposure time
        - ca [H] [K] [L]: Calculate motor positions for specified HKL
        - freeze [motor] [angle]: Freeze a motor value for motor position calculation
        - setlat [a] [b] [c] [alpha] [beta] [gamma]: Set lattice parameters
        - or0 [H] [K] [L]: Set current position as primary orientation reflection
        - or1 [H] [K] [L]: Set current position as secondary orientation reflection
        - ubr [H] [K] [L]: Move to HKL while updating screen
        - wa: Show positions of all motors
        - wh: Show motor angles and reciprocal space coordinates
        - help: List available commands
    """
    # Validate session
    if not session_id:
        return "Session ID is required to execute a command."
    if session_id not in sessions:
        return f"Session {session_id} not found. Please create a new session first."
    
    session = sessions[session_id]
    
    # Check if the object exists
    if object_name not in session["objects"]:
        available = ", ".join(session["objects"].keys())
        return f"Object '{object_name}' not found in session {session_id}. Available objects: {available if available else 'none'}"
    
    obj = session["objects"][object_name]
    
    # Parse the command
    parts = command.strip().split()
    if not parts:
        return "No command provided. Type 'help' to see available commands."
    
    cmd = parts[0].lower()
    args = parts[1:]
    
    try:
        # Handle different command types
        if cmd == "help":
            # List available commands
            return """
Available commands:
- mv [motor] [pos]: Move a motor to the specified position
- mvr [motor] [pos]: Move a motor by a relative amount
- dscan [motor] [start] [finish] [intervals] [time]: Perform a scan
- pstart [time]: Collect detector image with specified exposure time
- ca [H] [K] [L]: Calculate motor positions for specified HKL
- freeze [motor] [angle]: Freeze a motor value for motor position calculation
- setlat [a] [b] [c] [alpha] [beta] [gamma]: Set lattice parameters
- or0 [H] [K] [L]: Set current position as primary orientation reflection
- or1 [H] [K] [L]: Set current position as secondary orientation reflection
- ubr [H] [K] [L]: Move to HKL while updating screen
- wh: Show motor angles and reciprocal space coordinates
- help: Show this help message

Example usage:
- mv eta 10.5
- dscan phi -1 1 20 0.5
- pstart 2.0
- ca 1 0 1
- setlat 5.431 5.431 5.431 90 90 90
"""
        
        elif cmd == "mv":
            # Move a motor: mv motor_name value
            if len(args) != 2:
                return f"Usage: mv [motor] [pos]"
            
            motor = args[0]
            try:
                pos = float(args[1])
            except ValueError:
                return f"Error: Motor position must be a number, got '{args[1]}'"
            
            if hasattr(obj, "mv"):
                method = getattr(obj, "mv")
                result = method(motor, pos)
                return f"Moved {motor} to {pos}"
            else:
                return f"Error: Method 'mv' not found on object '{object_name}'"
        
        elif cmd == "mvr":
            # Move a motor relatively: mvr motor_name value
            if len(args) != 2:
                return f"Usage: mvr [motor] [pos]"
            
            motor = args[0]
            try:
                pos = float(args[1])
            except ValueError:
                return f"Error: Motor position must be a number, got '{args[1]}'"
            
            if hasattr(obj, "mvr"):
                method = getattr(obj, "mvr")
                result = method(motor, pos)
                return f"Moved {motor} by {pos} (relative)"
            else:
                return f"Error: Method 'mvr' not found on object '{object_name}'"
        
        elif cmd == "pstart":
            # Collect detector image: pstart [time=1.0]
            exposure_time = 1.0  # Default value
            if len(args) >= 1:
                try:
                    exposure_time = float(args[0])
                except ValueError:
                    return f"Error: Exposure time must be a number, got '{args[0]}'"
            
            # Optional save path if provided
            save_path = None
            if len(args) >= 2 and args[1].startswith("save="):
                save_path = args[1].split("=")[1]
            
            if hasattr(obj, "pstart"):
                result = obj.pstart(time=exposure_time, save_path=save_path)
                
                # If the result is a dictionary with an image
                if isinstance(result, dict) and "image" in result:
                    return result  # Return the entire result including the image
                return f"Collected image with exposure time {exposure_time}s"
            else:
                return f"Error: Method 'pstart' not found on object '{object_name}'"
        
        elif cmd == "dscan":
            # Perform a scan: dscan motor start finish intervals time
            if len(args) < 4:
                return f"Usage: dscan [motor] [start] [finish] [intervals] [time=1.0]"
            
            motor = args[0]
            
            try:
                start = float(args[1])
                finish = float(args[2])
                intervals = int(args[3])
            except ValueError:
                return f"Error: Invalid parameters. Start and finish must be numbers, intervals must be an integer."
            
            # Optional time parameter
            exposure_time = 1.0
            if len(args) >= 5:
                try:
                    exposure_time = float(args[4])
                except ValueError:
                    return f"Error: Exposure time must be a number, got '{args[4]}'"
            
            # Optional fit_type parameter
            fit_type = None
            if len(args) >= 6 and args[5].startswith("fit="):
                fit_type = args[5].split("=")[1]
            
            if hasattr(obj, "dscan"):
                method = getattr(obj, "dscan")
                result = method(motor, start, finish, intervals=intervals, time=exposure_time, fit_type=fit_type)
                
                # If the result is a dictionary with an image
                if isinstance(result, dict) and "image" in result:
                    return result  # Return the entire result including the image
                return f"Completed scan of {motor} from {start} to {finish} with {intervals} intervals"
            else:
                return f"Error: Method 'dscan' not found on object '{object_name}'"
        
        elif cmd == "ca":
            # Calculate motor positions: ca H K L
            if len(args) != 3:
                return f"Usage: ca [H] [K] [L]"
            
            try:
                h = float(args[0])
                k = float(args[1])
                l = float(args[2])
            except ValueError:
                return f"Error: H, K, L must be numbers"
            
            if hasattr(obj, "ca"):
                method = getattr(obj, "ca")
                result = method(h, k, l)
                
                # Format the result based on its type
                if isinstance(result, dict):
                    return "\n".join([f"{motor} = {value}" for motor, value in result.items()])
                return f"Calculated motor positions for HKL({h}, {k}, {l}): {result}"
            else:
                return f"Error: Method 'ca' not found on object '{object_name}'"
        
        elif cmd == "freeze":
            # Freeze a motor value: freeze motor angle
            if len(args) != 2:
                return f"Usage: freeze [motor] [angle]"
            
            motor = args[0]
            try:
                angle = float(args[1])
            except ValueError:
                return f"Error: Angle must be a number, got '{args[1]}'"
            
            if hasattr(obj, "freeze"):
                method = getattr(obj, "freeze")
                result = method(motor, angle)
                return f"Froze {motor} at {angle}"
            else:
                return f"Error: Method 'freeze' not found on object '{object_name}'"
        
        elif cmd == "setlat":
            # Set lattice parameters: setlat a b c alpha beta gamma
            if len(args) != 6:
                return f"Usage: setlat [a] [b] [c] [alpha] [beta] [gamma]"
            
            try:
                a = float(args[0])
                b = float(args[1])
                c = float(args[2])
                alpha = float(args[3])
                beta = float(args[4])
                gamma = float(args[5])
            except ValueError:
                return f"Error: Lattice parameters must be numbers"
            
            if hasattr(obj, "setlat"):
                method = getattr(obj, "setlat")
                result = method(a, b, c, alpha, beta, gamma)
                return f"Set lattice parameters: a={a}, b={b}, c={c}, α={alpha}°, β={beta}°, γ={gamma}°"
            else:
                return f"Error: Method 'setlat' not found on object '{object_name}'"
        
        elif cmd == "or0":
            # Set primary orientation reflection: or0 H K L
            if len(args) != 3:
                return f"Usage: or0 [H] [K] [L]"
            
            try:
                h = float(args[0])
                k = float(args[1])
                l = float(args[2])
            except ValueError:
                return f"Error: H, K, L must be numbers"
            
            if hasattr(obj, "or0"):
                method = getattr(obj, "or0")
                result = method(h, k, l)
                return f"Set current position as primary orientation reflection for HKL({h}, {k}, {l})"
            else:
                return f"Error: Method 'or0' not found on object '{object_name}'"
        
        elif cmd == "or1":
            # Set secondary orientation reflection: or1 H K L
            if len(args) != 3:
                return f"Usage: or1 [H] [K] [L]"
            
            try:
                h = float(args[0])
                k = float(args[1])
                l = float(args[2])
            except ValueError:
                return f"Error: H, K, L must be numbers"
            
            if hasattr(obj, "or1"):
                method = getattr(obj, "or1")
                result = method(h, k, l)
                return f"Set current position as secondary orientation reflection for HKL({h}, {k}, {l})"
            else:
                return f"Error: Method 'or1' not found on object '{object_name}'"
        
        elif cmd == "ubr":
            # Move to HKL while updating screen: ubr H K L
            if len(args) != 3:
                return f"Usage: ubr [H] [K] [L]"
            
            try:
                h = float(args[0])
                k = float(args[1])
                l = float(args[2])
            except ValueError:
                return f"Error: H, K, L must be numbers"
            
            if hasattr(obj, "ubr"):
                method = getattr(obj, "ubr")
                result = method(h, k, l)
                return f"Moved to HKL({h}, {k}, {l})"
            else:
                return f"Error: Method 'ubr' not found on object '{object_name}'"
        
        elif cmd == "wh":
            # Show motor angles and reciprocal space coordinates
            if hasattr(obj, "wh"):
                method = getattr(obj, "wh")
                result = method()
                
                # Format the result based on its type
                if isinstance(result, dict):
                    return "\n".join([f"{param} = {value}" for param, value in result.items()])
                return str(result)
            else:
                return f"Error: Method 'wh' not found on object '{object_name}'"
        
        else:
            # Try to handle as a generic method call if it matches an existing method
            if hasattr(obj, cmd):
                method = getattr(obj, cmd)
                
                # Convert all arguments to the appropriate type if possible
                converted_args = []
                for arg in args:
                    try:
                        # Try to convert to int or float if it looks like a number
                        if arg.isdigit():
                            converted_args.append(int(arg))
                        elif arg.replace('.', '', 1).isdigit() and arg.count('.') <= 1:
                            converted_args.append(float(arg))
                        else:
                            converted_args.append(arg)
                    except:
                        converted_args.append(arg)
                
                result = method(*converted_args)
                return f"Executed {cmd} with result: {result}"
            else:
                return f"Unknown command: {cmd}. Type 'help' to see available commands."
    
    except Exception as e:
        import traceback
        error_traceback = traceback.format_exc()
        return f"Error executing command '{command}' on object '{object_name}': {e}\n\nTraceback:\n{error_traceback}"


# Tool to get object information
@mcp.tool()
def get_object_info(object_name: str = None, session_id: str = None, ctx: Context = None) -> str:
    """
    Get information about stored objects in a session.
    
    Args:
        object_name: The name of the object to get information about. If not provided,
                     lists all objects in the session.
        session_id: The session ID to use.
    """
    # Validate session
    if not session_id:
        return "Session ID is required to get object information."
    if session_id not in sessions:
        return f"Session {session_id} not found. Please create a new session first."
    
    session = sessions[session_id]
    
    # List all objects if no specific object requested
    if not object_name:
        if not session["objects"]:
            return f"No objects stored in session {session_id}."
        
        result = f"Objects in session {session_id}:\n\n"
        for name, obj in session["objects"].items():
            result += f"- {name}: {type(obj).__name__}\n"
        return result
    
    # Check if the specific object exists
    if object_name not in session["objects"]:
        available = ", ".join(session["objects"].keys())
        return f"Object '{object_name}' not found in session {session_id}. Available objects: {available if available else 'none'}"
    
    obj = session["objects"][object_name]
    
    # Get object information
    obj_type = type(obj).__name__
    
    # Get methods
    methods = [name for name in dir(obj) if callable(getattr(obj, name)) and not name.startswith('_')]
    
    # Get attributes
    attrs = [name for name in dir(obj) if not callable(getattr(obj, name)) and not name.startswith('_')]
    
    result = f"Information for object '{object_name}' in session {session_id}:\n\n"
    result += f"Type: {obj_type}\n\n"
    
    if attrs:
        result += "Attributes:\n"
        for attr in attrs:
            try:
                value = getattr(obj, attr)
                # Truncate long values
                value_str = str(value)
                if len(value_str) > 100:
                    value_str = value_str[:97] + "..."
                result += f"- {attr}: {value_str}\n"
            except Exception as e:
                result += f"- {attr}: [Error accessing: {e}]\n"
        result += "\n"
    
    if methods:
        result += "Methods:\n"
        for method in methods:
            result += f"- {method}()\n"
    
    return result

# Tool to list sessions
@mcp.tool()
def list_sessions(ctx: Context = None) -> str:
    """
    List all active sessions.
    """
    if not sessions:
        return "No active sessions."
    
    result = "Active sessions:\n\n"
    for session_id, session in sessions.items():
        objects_count = len(session["objects"])
        current = session["current_object"]
        result += f"- Session ID: {session_id}\n"
        result += f"  Objects: {objects_count}\n"
        if objects_count > 0:
            result += f"  Object names: {', '.join(session['objects'].keys())}\n"
        result += f"  Current object: {current if current else 'None'}\n\n"
    
    return result

# Add a simple handler for the root path
async def root_handler(request):
    return PlainTextResponse("X-Ray MCP Server is running. Connect to /sse for SSE endpoint.")

def create_starlette_app(mcp_server, *, debug: bool = False) -> Starlette:
    """Create a Starlette application that can serve the provided mcp server with SSE."""
    sse = SseServerTransport("/messages")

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
            import traceback
            traceback.print_exc()
            raise

    return Starlette(
        debug=debug,
        routes=[
            Route("/", endpoint=root_handler),
            Route("/sse", endpoint=handle_sse),
            Mount("/messages", app=sse.handle_post_message),
        ],
    )

def main():
    parser = argparse.ArgumentParser(description="Python Interpreter MCP Server")
    parser.add_argument("--module-path", "-path", type=str, default="xrayexpt.py",
                      help="Path to the Python module to load")
    parser.add_argument("--module-name", "-name", type=str, default="custom_module", 
                      help="Name to assign to the loaded module (default: custom_module)")
    parser.add_argument("--sse", action="store_true", 
                      help="Run in SSE mode instead of stdio")
    parser.add_argument("--port", type=int, default=3001,
                      help="Port to use for SSE mode (default: 3001)")
    parser.add_argument("--host", type=str, default="0.0.0.0",
                      help="Host to bind to for SSE mode (default: 0.0.0.0)")
    
    args, unknown = parser.parse_known_args()
    
    if args.module_path:
        os.environ["MODULE_PATH"] = args.module_path
    if args.module_name:
        os.environ["MODULE_NAME"] = args.module_name
    
    # Check if MODULE_PATH is set
    if "MODULE_PATH" not in os.environ:
        print("Warning: MODULE_PATH not set. Please use --module-path option or set MODULE_PATH environment variable.")
    
    # Run the MCP server in the appropriate mode
    if args.sse:
        print(f"Starting MCP server in SSE mode on {args.host}:{args.port}")
        # Get the internal MCP server from FastMCP
        mcp_server = mcp._mcp_server  # Access internal server
        
        # Create the Starlette app with SSE support
        starlette_app = create_starlette_app(mcp_server, debug=True)
        
        # Run the server with verbose logging
        print(f"SSE endpoint available at http://{args.host}:{args.port}/sse")
        uvicorn.run(starlette_app, host=args.host, port=args.port, log_level="debug")
    else:
        print("Starting MCP server in stdio mode")
        # Run in stdio mode (original behavior)
        mcp.run()

if __name__ == "__main__":
    main()
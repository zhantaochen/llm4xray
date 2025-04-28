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

# Tool to get detector image
@mcp.tool()
def get_detector_image(session_id: str, object_name: str = None, method_name: str = None, arguments: str = "", 
                       colormap: str = "viridis", store_as: str = None, save_path: str = None, ctx: Context = None):
    """
    Get a detector image from an experiment object and return it as an image.
    
    Args:
        session_id: The session ID to use
        object_name: The name of the experiment object
        method_name: Optional method to call to get the image (if not provided, assumes object is the image)
        arguments: Optional arguments for the method
        colormap: Matplotlib colormap to use for the image
        store_as: If provided, the image will be stored with this name in the session
        save_path: If provided, the image will be saved to this file path (e.g., "/path/to/image.png")
    """
    
    response = {"success": False}
    
    # Validate session
    if not session_id:
        response["error"] = "Session ID is required to get an image"
        return response
        
    if session_id not in sessions:
        response["error"] = f"Session {session_id} not found. Please create a new session first."
        return response
    
    session = sessions[session_id]
    
    # Check if the object exists
    if object_name not in session["objects"]:
        available = ", ".join(session["objects"].keys())
        response["error"] = f"Object '{object_name}' not found in session {session_id}. Available objects: {available if available else 'none'}"
        return response
    
    obj = session["objects"][object_name]
    
    # Get the image data
    image_data = None
    save_message = ""
    
    try:
        if method_name:
            # Get the method
            if not hasattr(obj, method_name):
                methods = [name for name in dir(obj) if callable(getattr(obj, method_name)) and not name.startswith('_')]
                response["error"] = f"Method '{method_name}' not found on object '{object_name}'. Available methods: {', '.join(methods)}"
                return response
            
            method = getattr(obj, method_name)
            
            # Parse arguments
            args = []
            kwargs = {}
            
            if arguments.strip():
                try:
                    code_to_execute = f"""
def execute_with_args(**kwargs_temp):
    return kwargs_temp
result = execute_with_args({arguments})
"""
                    local_vars = {'result': None}
                    exec(code_to_execute, {}, local_vars)
                    
                    result_dict = local_vars.get('result', {})
                    
                    if 'args' in result_dict:
                        args = result_dict.pop('args')
                        if not isinstance(args, (list, tuple)):
                            args = [args]
                    
                    kwargs = result_dict
                except Exception as arg_error:
                    response["error"] = f"Error parsing arguments: {str(arg_error)}"
                    return response
            
            # Call the method
            try:
                image_data = method(*args, **kwargs)
            except Exception as method_error:
                response["error"] = f"Error calling method: {str(method_error)}"
                return response
        else:
            # Use the object directly
            image_data = obj
        
        # Convert the image data to an image
        if image_data is not None:
            # Check if it's a numpy array
            if hasattr(np, 'ndarray') and isinstance(image_data, np.ndarray):
                
                # Create a figure with the right size
                height, width = image_data.shape
                figsize = (8, 8)  # Standard size for better visibility
                
                # Create the plot
                fig, ax = plt.subplots(figsize=figsize)
                im = ax.imshow(image_data, cmap=cm.get_cmap(colormap))
                if hasattr(obj, 'roi'):
                    ax.vlines([obj.roi.roi_z_min, obj.roi.roi_z_max], obj.roi.roi_x_min, obj.roi.roi_x_max, colors='r', linestyles='dashed')
                    ax.hlines([obj.roi.roi_x_min, obj.roi.roi_x_max], obj.roi.roi_z_min, obj.roi.roi_z_max, colors='r', linestyles='dashed')
                
                # Remove axis labels and ticks for cleaner look
                ax.set_xticks([])
                ax.set_yticks([])
                
                # Save to file if requested
                if save_path:
                    try:
                        # Ensure the directory exists
                        save_dir = os.path.dirname(save_path)
                        if save_dir and not os.path.exists(save_dir):
                            os.makedirs(save_dir)
                            
                        # Save the figure
                        fig.savefig(save_path, bbox_inches='tight', dpi=150)
                        save_message = f"Image saved to: {save_path}"
                    except Exception as save_error:
                        save_message = f"Failed to save image: {str(save_error)}"
                
                # Convert to PNG for returning
                buf = io.BytesIO()
                fig.savefig(buf, format='png', bbox_inches='tight')
                plt.close(fig)
                buf.seek(0)
                
                # Get the PNG data
                png_data = buf.getvalue()
                
                # Store the raw data if requested
                if store_as:
                    session["objects"][store_as] = image_data
                
                # Return the image with save information
                response["success"] = True
                response["image"] = Image(data=png_data, format="png")
                if save_message:
                    response["message"] = save_message
                return response
            else:
                response["error"] = f"Unsupported image data type: {type(image_data).__name__}"
                return response
        else:
            response["error"] = "No image data returned"
            return response
    except Exception as e:
        import traceback
        error_traceback = traceback.format_exc()
        response["error"] = f"Error getting image: {str(e)}"
        return response

# Tool to get scan data image with optional fitting
@mcp.tool()
def get_scan_data_image(
    session_id: str, 
    object_name: str, 
    fit_type: str = "none",
    store_as: str = None, 
    save_path: str = None, 
    min_snr: float = 2.0,  # Minimum signal-to-noise ratio to consider fit valid
    ctx: Context = None
    ) -> Image:
    """
    Get scan data from an experiment object and return it as a plot image with optional curve fitting.
    
    Args:
        session_id: The session ID to use
        object_name: The name of the experiment object containing scan data
        fit_type: Type of curve fitting to apply ('none', 'gaussian', or 'lorentzian')
        store_as: If provided, the fitted parameters will be stored with this name in the session
        save_path: If provided, the image will be saved to this file path (e.g., "/path/to/image.png")
        min_snr: Minimum signal-to-noise ratio for valid peak detection (default: 2.0)
    """
    try:
        import numpy as np
        import matplotlib.pyplot as plt
        from matplotlib import cm
        from scipy.optimize import curve_fit
    except ImportError as e:
        return {
            "error": f"Required packages not available: {e}. Please install numpy, matplotlib, and scipy.",
            "fit_performed": False
        }
    
    # Define fitting functions
    def gaussian(x, a, x0, sigma, offset=0):
        return a * np.exp(-(x - x0)**2 / (2 * sigma**2)) + offset

    def lorentzian(x, a, x0, gamma, offset=0):
        return a * gamma**2 / ((x - x0)**2 + gamma**2) + offset

    def fit_curve_func(x, y, curve_type='gaussian'):
        # Get noise level estimate from the lowest 10% of data points
        sorted_y = np.sort(y)
        noise_level = np.mean(sorted_y[:max(1, int(len(sorted_y) * 0.1))])
        noise_std = np.std(sorted_y[:max(1, int(len(sorted_y) * 0.1))])
        
        # Get signal level from peak
        signal_level = np.max(y) - noise_level
        
        # Calculate SNR
        snr = signal_level / (noise_std if noise_std > 0 else 1e-10)
        
        # Check if SNR is too low
        if snr < min_snr:
            raise ValueError(f"Signal-to-noise ratio too low: {snr:.2f} < {min_snr}")
        
        # Subtract baseline for better fitting
        y_corrected = y - noise_level
        
        # Set initial parameters more carefully
        max_idx = np.argmax(y_corrected)
        max_val = y_corrected[max_idx]
        peak_x = x[max_idx]
        
        # Get width estimate by finding half-maximum points
        half_max_val = max_val / 2
        above_half_max = y_corrected > half_max_val
        if np.sum(above_half_max) > 1:
            # Find indices where signal crosses half-maximum
            indices = np.where(above_half_max)[0]
            width_est = x[indices[-1]] - x[indices[0]]
            # Ensure width is positive and reasonable
            width_est = max(width_est, (max(x) - min(x)) / 20)
        else:
            # Default width if we can't estimate
            width_est = (max(x) - min(x)) / 10
        
        try:
            if curve_type == 'gaussian':
                popt, pcov = curve_fit(
                    gaussian, x, y, 
                    p0=[max_val, peak_x, width_est/2.355, noise_level],  # 2.355 converts FWHM to sigma
                    bounds=([0, min(x), 0, 0], [np.inf, max(x), (max(x)-min(x)), np.inf])
                )
            elif curve_type == 'lorentzian':
                popt, pcov = curve_fit(
                    lorentzian, x, y, 
                    p0=[max_val, peak_x, width_est/2, noise_level],  # Width parameter is half-width at half-maximum
                    bounds=([0, min(x), 0, 0], [np.inf, max(x), (max(x)-min(x)), np.inf])
                )
            else:
                raise ValueError("curve_type must be 'gaussian' or 'lorentzian'")
            
            # Calculate fit quality
            perr = np.sqrt(np.diag(pcov))
            relative_errors = np.abs(perr / popt)
            
            # Check for suspicious fit parameters
            if relative_errors[1] > 0.5:  # Center position error > 50%
                raise ValueError(f"Center position uncertainty too high: {relative_errors[1]:.2f}")
            
            if curve_type == 'gaussian':
                result = {
                    'a': float(popt[0]),
                    'x0': float(popt[1]),
                    'sigma': float(popt[2]),
                    'offset': float(popt[3]),
                    'snr': float(snr),
                    'rel_errors': [float(re) for re in relative_errors]
                }
            elif curve_type == 'lorentzian':
                result = {
                    'a': float(popt[0]),
                    'x0': float(popt[1]),
                    'gamma': float(popt[2]),
                    'offset': float(popt[3]),
                    'snr': float(snr),
                    'rel_errors': [float(re) for re in relative_errors]
                }
            
            return result
            
        except Exception as e:
            print(f"Fit failed with error: {e}")
            raise e
    
    # For error returns, make sure to use a consistent dictionary format:
    if not session_id:
        return {"error": "Session ID is required to get scan data", "fit_performed": False}
    if session_id not in sessions:
        return {"error": f"Session {session_id} not found. Please create a new session first.", "fit_performed": False}
    
    session = sessions[session_id]
    
    # Check if the object exists
    if object_name not in session["objects"]:
        available = ", ".join(session["objects"].keys())
        return {"error": f"Object '{object_name}' not found in session {session_id}. Available objects: {available if available else 'none'}", "fit_performed": False}
    
    obj = session["objects"][object_name]
    
    # Verify fit_type is valid
    if fit_type not in ["none", "gaussian", "lorentzian"]:
        return {"error": f"Invalid fit_type: {fit_type}. Must be 'none', 'gaussian', or 'lorentzian'.", "fit_performed": False}
    
    try:
        # Extract scan data from experiment object
        if not hasattr(obj, 'last_scan'):
            return {"error": f"Object '{object_name}' does not have 'last_scan' attribute", "fit_performed": False}
        
        last_scan = obj.last_scan
        if not isinstance(last_scan, dict):
            return {"error": f"'last_scan' attribute is not a dictionary", "fit_performed": False}
        
        # Extract required scan data
        param_name = last_scan.get('param_name')
        scan_params = last_scan.get('scan_params')
        scan_results = last_scan.get('scan_results')
        
        if param_name is None or scan_params is None or scan_results is None:
            return {"error": f"Missing required data in last_scan: expected 'param_name', 'scan_params', and 'scan_results'", "fit_performed": False}
        
        # Convert data to numpy arrays for plotting and fitting
        x_data = np.array(scan_params)
        y_data = np.array(scan_results)
        
        # Create figure for plotting
        plt.figure(figsize=(6.4, 4.8))
        
        # Plot the data points
        plt.scatter(x_data, y_data, color='blue', label='Data points')
        
        # Fit curve if requested
        fit_params = None
        fit_quality_message = ""
        if fit_type in ['gaussian', 'lorentzian']:
            try:
                fit_params = fit_curve_func(x_data, y_data, curve_type=fit_type)
                
                # Create smooth curve for plotting the fit
                x_smooth = np.linspace(min(x_data), max(x_data), 500)
                
                if fit_type == 'gaussian':
                    y_fit = gaussian(x_smooth, fit_params['a'], fit_params['x0'], 
                                    fit_params['sigma'], fit_params['offset'])
                    fit_quality_message = f"SNR: {fit_params['snr']:.2f}, Center error: {fit_params['rel_errors'][1]:.2%}"
                    plt.plot(x_smooth, y_fit, 'r-', label=f'Gaussian fit (center={fit_params["x0"]:.4f})')
                else:  # lorentzian
                    y_fit = lorentzian(x_smooth, fit_params['a'], fit_params['x0'], 
                                      fit_params['gamma'], fit_params['offset'])
                    fit_quality_message = f"SNR: {fit_params['snr']:.2f}, Center error: {fit_params['rel_errors'][1]:.2%}"
                    plt.plot(x_smooth, y_fit, 'r-', label=f'Lorentzian fit (center={fit_params["x0"]:.4f})')
                
                # Add peak position indicator
                plt.axvline(x=fit_params['x0'], color='green', linestyle='--', alpha=0.7)
                
                # Add fit quality info
                plt.text(0.02, 0.95, fit_quality_message, 
                        horizontalalignment='left', transform=plt.gca().transAxes, 
                        color='darkgreen', bbox=dict(facecolor='white', alpha=0.8))
                
            except Exception as fit_error:
                fit_message = f"Fit error: {str(fit_error)}"
                plt.text(0.5, 0.95, fit_message, 
                        horizontalalignment='center', transform=plt.gca().transAxes, 
                        color='red', bbox=dict(facecolor='white', alpha=0.8))
                print(f"Error during curve fitting: {fit_error}")
        
        # Set plot labels and title
        plt.xlabel(param_name)
        plt.ylabel('Intensity')
        plt.title(f'Scan Results: Intensity vs {param_name}')
        plt.grid(True, alpha=0.3)
        plt.legend()
        
        # Save to file if requested
        if save_path:
            try:
                # Ensure the directory exists
                save_dir = os.path.dirname(save_path)
                if save_dir and not os.path.exists(save_dir):
                    os.makedirs(save_dir)
                    
                # Save the figure
                plt.savefig(save_path, bbox_inches='tight', dpi=150)
                save_message = f"Image saved to: {save_path}"
                print(save_message)
            except Exception as save_error:
                save_message = f"Failed to save image: {save_error}"
                print(save_message)
        
        # Convert to PNG for returning
        buf = io.BytesIO()
        plt.savefig(buf, format='png', bbox_inches='tight')
        plt.close()
        buf.seek(0)
        
        # Get the PNG data
        png_data = buf.getvalue()
        
        # Store the fit params if requested and available
        if store_as and fit_params:
            session["objects"][store_as] = fit_params
            print(f"Stored fit parameters as '{store_as}' in session {session_id}")
            if 'x0' in fit_params:
                print(f"Peak center: {fit_params['x0']}")
        
        if fit_params is None:
            # Return just the image in a dictionary
            return {
                "image": Image(data=png_data, format="png"),
                "fit_performed": False
            }
        else:
            # Return the image with fit parameters
            return {
                "image": Image(data=png_data, format="png"),
                "fit_performed": True,
                "center": float(fit_params['x0']),
                "snr": float(fit_params['snr']),
                "amplitude": float(fit_params['a']),
                "offset": float(fit_params['offset']),
                "width": float(fit_params['sigma'] if fit_type == 'gaussian' else fit_params['gamma'])
            }
        
    except Exception as e:
        import traceback
        error_traceback = traceback.format_exc()
        return {
            "error": f"Error processing scan data: {e}\n\nTraceback:\n{error_traceback}",
            "fit_performed": False
        }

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
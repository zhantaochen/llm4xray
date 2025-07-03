'''
Model context protocol (MCP) created by Claude-3.7
'''

import importlib.util
import os
import sys
from typing import Any, Dict, List, Optional, Tuple, Union
import inspect
import ast
import argparse
import uuid

import io
import matplotlib.pyplot as plt
from matplotlib import cm
import numpy as np
from pymatgen.core import Lattice
from scipy.optimize import minimize_scalar

from mcp.server.fastmcp import FastMCP, Context, Image
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route, Mount
from mcp.server.sse import SseServerTransport
import uvicorn

from llm4xray.mcp.log_helpers import read_log_lines
from llm4xray.mcp.mcp_helpers import (
    list_directory_contents,
    format_directory_report,
    find_recent_files
)

# Add the directory containing xrayexpt_spec.py to the Python path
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
            module_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "xrayexpt_spec.py")
        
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
def explore_directory(
    directory_path: Optional[str] = None,
    max_depth: int = 2,
    include_hidden: bool = False,
    sort_by: str = 'name',
    file_pattern: Optional[str] = None,
    show_recent: bool = True,
    ctx: Context = None
) -> str:
    """
    A user-friendly tool to explore directory contents with file metadata.
    
    Args:
        directory_path (str, optional): Path to directory to explore. Default is PROJECT_ROOT.
        max_depth (int): How deep to go into subdirectories (default: 2).
        include_hidden (bool): Whether to show hidden files/directories (default: False).
        sort_by (str): Sort files by: 'name', 'size', 'time', or 'type' (default: 'name').
        file_pattern (str, optional): Only show files matching this pattern (e.g., '*.raw').
        show_recent (bool): Whether to include a section showing the most recent files (default: True).
        ctx (Context): MCP tool context
    
    Returns:
        str: Formatted report of directory contents.
    """
    # Determine the directory path
    if directory_path is None:
        directory_path = os.environ.get('PROJECT_ROOT')
        if directory_path is None:
            return "ERROR: PROJECT_ROOT environment variable not set and no directory path provided"
    else:
        # Expand environment variables in the provided path
        directory_path = os.path.expandvars(directory_path)
    
    # Validate that the directory exists
    if not os.path.exists(directory_path):
        return f"ERROR: Directory {directory_path} does not exist"
    
    if not os.path.isdir(directory_path):
        return f"ERROR: {directory_path} is not a directory"
    
    # Validate the sort_by parameter
    valid_sort_options = ['name', 'size', 'time', 'type']
    if sort_by not in valid_sort_options:
        return f"ERROR: Invalid sort_by value. Must be one of: {', '.join(valid_sort_options)}"
    
    try:
        result = list_directory_contents(
            directory_path=directory_path,
            max_depth=max_depth,
            include_hidden=include_hidden,
            sort_by=sort_by,
            file_pattern=file_pattern
        )
        
        report = format_directory_report(result)
        
        # Add recent files section if requested
        if show_recent and "error" not in result:
            report += "\n\n" + "=" * 40 + " RECENT FILES " + "=" * 40 + "\n"
            
            # Add common file types that might be of interest
            for pattern in ["*.log", "*.raw", "*.spec", "*.yaml", "*.cif"]:
                if file_pattern is None or file_pattern == pattern:
                    report += "\n" + find_recent_files(
                        directory=directory_path,
                        pattern=pattern
                    )
        
        return report
        
    except Exception as e:
        return f"ERROR: An unexpected error occurred: {str(e)}"
    
@mcp.tool()
def read_and_plot_image(
    image_path: str,
    figsize: Tuple[float, float] = (14, 3),
    dpi: int = 150,
    remove_axes: bool = True,
    ctx: Context = None
) -> Dict[str, Any]:
    """
    Read an image file and create a matplotlib plot.
    
    Args:
        image_path (str): Path to the image file
        colormap (str): Matplotlib colormap name (default: 'viridis')
        figsize (tuple): Figure size as (width, height) in inches (default: (14, 3))
        dpi (int): DPI for the output image (default: 150)
        remove_axes (bool): Whether to remove axis ticks and labels (default: True)
        ctx (Context): MCP tool context
    
    Returns:
        dict: Dictionary containing plot data, metadata, and base64-encoded PNG
    """
    dpi=150
    try:
        # Validate image file exists
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Image file not found: {image_path}")
        
        # Read the image
        image_data = _read_image_file(image_path)

        colormap = 'turbo'  # Default colormap
        
        # Get image dimensions
        if len(image_data.shape) == 2:
            height, width = image_data.shape
        elif len(image_data.shape) == 3:
            height, width, channels = image_data.shape
            # Convert to grayscale for plotting if RGB
            if channels == 3:
                image_data = np.mean(image_data, axis=2)
                height, width = image_data.shape
        else:
            raise ValueError(f"Unsupported image shape: {image_data.shape}")
        
        # Create the plot
        fig, ax = plt.subplots()
        
        # Display the image
        val_max = np.percentile(image_data, 99.0)
        val_min = np.percentile(image_data, 0.1)
        # plt.imshow(img, vmax=val_max, vmin=val_min, cmap='turbo')
        im = ax.imshow(image_data, cmap=plt.get_cmap(colormap), vmin=val_min, vmax=val_max)
        
        # Plot a rectangle from x=79 to x=479 and y=1 to y=193
        rect_center = plt.Rectangle((79, 1), 479 - 79, 193 - 1, edgecolor='white', facecolor='none', linewidth=0.25, linestyle='--')
        ax.add_patch(rect_center)

        rect_h = plt.Rectangle((179, 96), 379 - 179, 98 - 96, edgecolor='white', facecolor='none', linewidth=0.25, linestyle='--')
        ax.add_patch(rect_h)

        rect_v = plt.Rectangle((277, 7), 279 - 277, 187 - 7, edgecolor='white', facecolor='none', linewidth=0.25, linestyle='--')
        ax.add_patch(rect_v)

        # Add crosshairs
        # center_x = width // 2
        # center_y = height // 2
        # ax.axvline(center_x, color='white', linestyle='--', alpha=0.8, linewidth=1)
        # ax.axhline(center_y, color='white', linestyle='--', alpha=0.8, linewidth=1)

        # Force axis limits to image bounds (removes white space)
        ax.set_xlim(0, width-1)
        ax.set_ylim(height-1, 0)  # Note: reversed for image coordinates
        
        # Configure axes
        if remove_axes:
            ax.set_xticks([])
            ax.set_yticks([])
        else:
            ax.set_xlabel('X (pixels)')
            ax.set_ylabel('Y (pixels)')
            
        plt.tight_layout()
        # Convert to PNG for returning
        buf = io.BytesIO()
        fig.savefig(buf, format='png', bbox_inches='tight', dpi=dpi)
        plt.close(fig)
        buf.seek(0)
        
        # Get the PNG data and encode as base64
        png_data = buf.getvalue()
        result = Image(data=png_data, format="png")
        
        return result
        
    except Exception as e:
        return {
            "status": "error",
            "image_path": image_path,
            "error": str(e),
            "error_type": type(e).__name__,
            "message": f"Failed to read and plot image: {str(e)}"
        }


def _read_image_file(image_path, shape=(195, 1475), dtype='int32', header_skip=4096, flip=False, rotation=0) -> np.ndarray:
    """
    Read an image file and return as numpy array.
    Supports various formats including raw files.
    """
    if isinstance(image_path, str):
        from pathlib import Path
        image_path = Path(image_path)
    
    try:
        with open(image_path, 'rb') as im:
            if image_path.suffix in ['tif', 'tiff']:
                im.seek(header_skip)
            arr = np.frombuffer(im.read(), dtype=dtype)
            arr = arr.reshape(shape)
        if flip:
            arr = np.fliplr(arr)
        #return arr.astype(float)
        return np.rot90(arr.astype(float), rotation//90)
    
    except Exception as e:
        raise ValueError(f"Could not read image file {image_path}: {str(e)}")


import pathlib
from llm4xray.mcp.fit_helpers import _gaussian, _lorentzian, _tophat, _fit_curve
@mcp.tool()
def read_and_plot_spec(
    spec_file_path: str,
    scan_number: Union[int, str],
    x_column: str,
    y_columns: Union[str, List[str]] = "pd8",
    fit_type: Optional[str] = None,
    figsize: Tuple[float, float] = (6.4, 4.8),
    dpi: int = 150,
    save_path: Optional[str] = None,
    ctx: Context = None
) -> Dict[str, Any]:
    """
    Read SPEC file data, optionally fit curves, and create plots.
    
    Args:
        spec_file_path (str): Path to the SPEC file
        scan_number (Union[int, str]): Scan number to read (1-indexed for int)
        x_column (str): Name of the x-axis column
        y_columns (Union[str, List[str]]): Name(s) of y-axis column(s) 
        fit_type (str, optional): Type of fit ('gaussian', 'lorentzian', 'tophat', or None)
        figsize (tuple): Figure size as (width, height) in inches
        dpi (int): DPI for the output image
        save_path (str, optional): Path to save the plot
        ctx (Context): MCP tool context
    
    Returns:
        dict: Dictionary containing plot data, fit results, and base64-encoded PNG
    """
    
    dpi=150
    try:
        # Validate SPEC file exists
        if not os.path.exists(spec_file_path):
            raise FileNotFoundError(f"SPEC file not found: {spec_file_path}")
        
        # Ensure y_columns is a list
        if isinstance(y_columns, str):
            y_columns = [y_columns]

        if x_column in ['chi', 'phi', 'del'] and fit_type is None:
            fit_type = 'tophat'

        if x_column in ['chi', 'phi'] and y_columns[0] != 'pd7':
            raise ValueError(
                f"Invalid y_column for {x_column}. For {x_column}, y_column must be 'pd7'."
            )
        
        if x_column in ['del'] and y_columns[0] != 'pd6':
            raise ValueError(
                f"Invalid y_column for {x_column}. For {x_column}, y_column must be 'pd6'."
            )

        # Read data from SPEC file
        spec_data = _get_from_spec_file(
            fname=pathlib.Path(spec_file_path),
            scan_number=int(scan_number),
            cols=[x_column] + y_columns
        )
        
        # Validate that all requested columns were found
        missing_cols = []
        for col in [x_column] + y_columns:
            if col not in spec_data:
                missing_cols.append(col)
        
        if missing_cols:
            raise ValueError(f"Missing columns in SPEC file: {missing_cols}")
        
        # Get x data
        x_data = spec_data[x_column]
        
        # Prepare results storage
        scan_results = {}
        fit_params = {} if fit_type else None
        
        # Process each y column
        for y_col in y_columns:
            y_data = spec_data[y_col]
            scan_results[y_col] = y_data
            
            # Perform fitting if requested
            if fit_type and fit_type.lower() in ['gaussian', 'lorentzian', 'tophat']:
                try:
                    fit_result = _fit_curve(x_data, y_data, fit_type.lower())
                    if fit_params is None:
                        fit_params = {}
                    fit_params[y_col] = fit_result
                except Exception as e:
                    print(f"Fitting failed for {y_col}: {str(e)}")
        
        # Create the plot
        num_rows = len(y_columns)
        fig = plt.figure(figsize=(figsize[0], figsize[1] * num_rows))
        
        if num_rows == 1:
            axes = [fig.add_subplot(1, 1, 1)]
        else:
            axes = fig.subplots(num_rows, 1)
            if not isinstance(axes, (list, np.ndarray)):
                axes = [axes]
        
        # Plot each dataset
        for i, y_col in enumerate(y_columns):
            ax = axes[i]
            y_data = scan_results[y_col]
            
            # Set labels
            ax.set_xlabel(x_column, fontsize=13)
            ax.set_ylabel(y_col, fontsize=13)
            
            # Plot data points
            ax.scatter(x_data, y_data, color=f'C{i}', label='Data points', alpha=0.7)
            
            # Plot fit if available
            if fit_params and y_col in fit_params:
                params = fit_params[y_col]
                
                # Create smooth curve for plotting
                x_smooth = np.linspace(min(x_data), max(x_data), 500)
                
                if fit_type.lower() == 'gaussian':
                    y_fit = _gaussian(x_smooth, 
                                    params['a'], 
                                    params['x0'], 
                                    params['sigma'], 
                                    params['offset'])
                    fit_label = f'Gaussian fit (center={params["x0"]:.4f})'
                    
                elif fit_type.lower() == 'lorentzian':
                    y_fit = _lorentzian(x_smooth, 
                                      params['a'], 
                                      params['x0'], 
                                      params['gamma'], 
                                      params['offset'])
                    fit_label = f'Lorentzian fit (center={params["x0"]:.4f})'
                
                elif fit_type.lower() == 'tophat':
                    y_fit = _tophat(x_smooth, 
                                   params['A'], 
                                   params['x0'], 
                                   params['sigma'], 
                                   params['d'],
                                   params['offset'])
                    fit_label = f'Top-hat fit (center={params["x0"]:.4f}, width={params["d"]:.4f})'
                
                ax.plot(x_smooth, y_fit, color=f'C{i}', linestyle='-', label=fit_label)
                
                # Add peak position indicator
                ax.axvline(x=params['x0'], color=f'C{i}', linestyle='--', alpha=0.7)
                
                # Set title with fit info
                if 'x0_err' in params:
                    if fit_type.lower() == 'tophat':
                        title_text = f'{y_col}: Center = {params["x0"]:.4f} ± {params["x0_err"]:.4f}, Width = {params["d"]:.4f}'
                    else:
                        title_text = f'{y_col}: Center = {params["x0"]:.4f} ± {params["x0_err"]:.4f}'
                else:
                    if fit_type.lower() == 'tophat':
                        title_text = f'{y_col}: Center = {params["x0"]:.4f}, Width = {params["d"]:.4f}'
                    else:
                        title_text = f'{y_col}: Center = {params["x0"]:.4f}'
                
                x_range = x_smooth.max() - x_smooth.min()
                if params["x0"] < x_smooth.min() or params["x0"] > x_smooth.max():
                    title_text += "\n(Warning: Fit center outside data range; wider range suggested.)"
                elif (params["x0"] - x_smooth.min()) < 0.1 * x_range or \
                        (x_smooth.max() - params["x0"]) < 0.1 * x_range:
                    title_text += "\n(Warning: Fit center near data edge; wider range suggested.)"
                
                ax.set_title(title_text, fontsize=13)
            else:
                ax.set_title(f'{y_col}')
            
            # Add legend and grid
            ax.legend()
            ax.grid(True, alpha=0.3)
        
        plt.tight_layout()
        
        # Save to file if requested
        if save_path is not None:
            save_dir = os.path.dirname(save_path)
            if save_dir and not os.path.exists(save_dir):
                os.makedirs(save_dir)
            plt.savefig(save_path, bbox_inches='tight', dpi=dpi)
        
        # Convert to PNG for returning
        buf = io.BytesIO()
        plt.savefig(buf, format='png', bbox_inches='tight', dpi=dpi)
        plt.close(fig)
        buf.seek(0)
        
        # Get the PNG data and encode as base64
        png_data = buf.getvalue()
        result = Image(data=png_data, format="png")
        
        return result
        
    except Exception as e:
        return {
            "status": "error",
            "spec_file_path": spec_file_path,
            "scan_number": scan_number,
            "error": str(e),
            "error_type": type(e).__name__,
            "message": f"Failed to read and plot SPEC data: {str(e)}"
        }


from silx.io.specfile import SpecFile
def _get_from_spec_file(fname, scan_number, cols):
    """Extract data from SPEC file."""
    if isinstance(scan_number, int):
        scan_data = SpecFile(str(fname))[scan_number - 1]
    else:
        scan_data = SpecFile(str(fname))[scan_number]

    spec_data = {}
    for col in cols:
        if col in scan_data.labels:
            spec_data[col] = scan_data.data_column_by_name(col)
        elif col in scan_data.motor_names:
            spec_data[col] = scan_data.motor_position_by_name(col) 
        else:
            print(f'{col} does not exist')
    return spec_data

@mcp.tool()
def read_log(
    log_file_path: Optional[str] = None, 
    lines: int = 10, 
    ctx: Context = None
) -> dict:
    """
    Read the last N lines from a log file in a safe, read-only manner.
    
    Args:
        log_file_path (str, optional): Path to the log file. If not provided, uses PROJECT_ROOT/log/logfile.log
        lines (int): Number of lines to read from the end of the file (default: 10)
        ctx (Context): MCP tool context
    
    Returns:
        dict: Dictionary containing the log lines and metadata
    """
    
    # Determine the log file path
    if log_file_path is None:
        log_file_path = os.path.join(os.environ.get('PROJECT_ROOT'), 'log/logfile.log')
        if log_file_path is None:
            raise ValueError(
                "No log file path provided and PROJECT_ROOT/log/logfile.log environment variable is not set"
            )
    else:
        # Expand environment variables in the provided path
        log_file_path = os.path.expandvars(log_file_path)
    
    # Validate that the file exists
    if not os.path.exists(log_file_path):
        raise FileNotFoundError(f"Log file not found: {log_file_path}")
    
    # Validate lines parameter
    if not isinstance(lines, int) or lines <= 0:
        raise ValueError("Lines parameter must be a positive integer")
    
    try:
        # Read the log lines
        log_lines = read_log_lines(log_file_path, lines)
        
        # Get file metadata
        file_stat = os.stat(log_file_path)
        file_size = file_stat.st_size
        last_modified = file_stat.st_mtime
        
        return {
            "status": "success",
            "file_path": log_file_path,
            "lines_requested": lines,
            "lines_returned": len(log_lines),
            "log_lines": log_lines,
            "file_size_bytes": file_size,
            "last_modified_timestamp": last_modified,
            "message": f"Successfully read {len(log_lines)} lines from {log_file_path}"
        }
        
    except Exception as e:
        return {
            "status": "error",
            "file_path": log_file_path,
            "lines_requested": lines,
            "error": str(e),
            "error_type": type(e).__name__,
            "message": f"Failed to read log file: {str(e)}"
        }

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
        if any(key.startswith(prefix) for prefix in ['PROJECT_', 'MCP_', 'XRAY_', 'LOG_'])  # Optional: filter relevant vars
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
        - pstart [time] [save;optional] [colormap;optional]: Collect detector image with specified exposure time
        - ca [H] [K] [L]: Calculate motor positions for specified HKL
        - freeze [motor] [angle]: Freeze a motor value for motor position calculation
        - setlat [a] [b] [c] [alpha] [beta] [gamma]: Set lattice parameters
        - or0 [H] [K] [L]: Set current position as primary orientation reflection
        - or1 [H] [K] [L]: Set current position as secondary orientation reflection
        - ubr [H] [K] [L]: Move to HKL while updating screen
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
        # Handle help command separately since it doesn't call any object method
        if cmd == "help":
            # List available commands
            help_text = """
Available commands:
- umv [motor1] [pos1] [motor2] [pos2] ...: Move (a) motor(s) to the specified position(s)
- dscan [motor] [start] [finish] [intervals] [time]: Perform a scan
- pstart [time] [save;optional] [colormap;optional]: Collect detector image with specified exposure time
- ca [H] [K] [L]: Calculate motor positions for specified HKL
- freeze [motor] [angle]: Freeze a motor value for motor position calculation
- unfreeze [motor]: Unfreeze a motor for motor position calculation
- setlat [a] [b] [c] [alpha] [beta] [gamma]: Set lattice parameters
- or0 [H] [K] [L]: Set current position as primary orientation reflection
- or1 [H] [K] [L]: Set current position as secondary orientation reflection
- ubr [H] [K] [L]: Move to HKL while updating screen
- wh: Show motor angles and reciprocal space coordinates
- wm: Show motor limits
- help: Show this help message

Example usage:
- umv eta 10.5
- dscan phi -1 1 20 0.5
- pstart 2.0
- ca 1 0 1
- setlat 5.431 5.431 5.431 90 90 90
"""
            return help_text
        
        # For all other commands, validate arguments and call the corresponding method
        
        # Prepare arguments based on command type
        method_args = []
        method_kwargs = {}
        
        # Parse command-specific arguments
        if cmd == "umv":
            if len(args) < 2 or len(args) % 2 != 0:
                return f"Usage: {cmd} [motor1] [pos1] [motor2] [pos2] ..."
            
            motor_positions = {}
            
            # Process args in pairs (motor, position)
            for i in range(0, len(args), 2):
                motor = args[i]
                
                try:
                    pos = float(args[i+1])
                except ValueError:
                    return f"Error: Motor position must be a number, got '{args[i+1]}'"
                
                motor_positions[motor] = pos
            
            method_kwargs = motor_positions
            
        elif cmd == "pstart":
            # Default parameters
            method_kwargs = {"time": 1.0}
            
            # Join args back and parse more carefully
            full_command = " ".join(args)
            
            # Parse time if provided
            if args and not args[0].startswith("save=") and not args[0].startswith("colormap="):
                try:
                    method_kwargs["time"] = float(args[0])
                    # Remove time from full_command for further parsing
                    full_command = full_command.split(args[0], 1)[1].strip()
                except ValueError:
                    return f"Error: Exposure time must be a number, got '{args[0]}'"
            
            # Parse save path - handle quotes
            import re
            save_match = re.search(r'save="([^"]*)"', full_command)
            if not save_match:
                save_match = re.search(r'save=([^\s]+)', full_command)
            
            # if save_match:
            #     method_kwargs["save_path"] = save_match.group(1)
            save_path = save_match.group(1) if save_match else None
            
            # Parse colormap
            colormap_match = re.search(r'colormap=([^\s]+)', full_command)
            if colormap_match:
                method_kwargs["colormap"] = colormap_match.group(1)
            
        elif cmd == "dscan":
            if len(args) < 4:
                return f"Usage: dscan [motor] [start] [finish] [intervals] [time=1.0] [fit=gaussian|lorentzian;optional] [roi=center_roi|horizontal_roi|vertical_roi] [save=path;optional]"
            
            motor = args[0]
            
            try:
                start = float(args[1])
                finish = float(args[2])
                intervals = int(args[3])
            except ValueError:
                return f"Error: Invalid parameters. Start and finish must be numbers, intervals must be an integer."
            
            # Prepare kwargs with defaults
            method_kwargs = {
                "intervals": intervals,
                "time": 1.0
            }
            
            # Join remaining args to handle spaces in paths properly
            remaining_args = args[4:] if len(args) > 4 else []
            full_remaining = " ".join(remaining_args)
            
            # Parse time parameter (if it's not a named parameter)
            time_set = False
            if remaining_args:
                first_arg = remaining_args[0]
                if not first_arg.startswith("fit=") and not first_arg.startswith("save="):
                    try:
                        method_kwargs["time"] = float(first_arg)
                        time_set = True
                        # Remove time from the string for further parsing
                        if len(remaining_args) > 1:
                            full_remaining = " ".join(remaining_args[1:])
                        else:
                            full_remaining = ""
                    except ValueError:
                        # If it's not a valid float, treat it as a named parameter
                        pass
            
            # Parse named parameters using regex to handle quoted paths
            import re
            
            # Parse fit parameter
            fit_match = re.search(r'fit=([^\s]+)', full_remaining)
            if fit_match:
                method_kwargs["fit"] = fit_match.group(1)
            
            # Parse save parameter - handle both quoted and unquoted paths
            save_match = re.search(r'save="([^"]*)"', full_remaining)
            if not save_match:
                save_match = re.search(r'save=([^\s]+)', full_remaining)
            
            # if save_match:
            #     method_kwargs["save_path"] = save_match.group(1)
            save_path = save_match.group(1) if save_match else None
            
            # Parse roi parameter
            roi_match = re.search(r'roi=([^\s]+)', full_remaining)
            if roi_match:
                method_kwargs["roi_name"] = roi_match.group(1)
            
            # Set positional arguments
            method_args = [motor, start, finish]
            
        elif cmd == "ca" or cmd == "or0" or cmd == "or1" or cmd == "ubr":
            if len(args) != 3:
                return f"Usage: {cmd} [H] [K] [L]"
            
            try:
                h = float(args[0])
                k = float(args[1])
                l = float(args[2])
            except ValueError:
                return f"Error: H, K, L must be numbers"
            
            method_args = [h, k, l]
            
        elif cmd == "freeze":
            if len(args) != 2:
                return f"Usage: freeze [motor] [angle]"
            
            motor = args[0]
            try:
                angle = float(args[1])
            except ValueError:
                return f"Error: Angle must be a number, got '{args[1]}'"
            
            method_args = [motor, angle]
            
        elif cmd == "unfreeze":
            if len(args) != 1:
                return f"Usage: unfreeze [motor]"
            
            motor = args[0]
            
            method_args = [motor]
            
        elif cmd == "setlat":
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
            
            method_args = [a, b, c, alpha, beta, gamma]
            
        elif cmd == "wh" or cmd == "wm":
            # These commands take no arguments
            pass
            
        else:
            # Generic method handling for unrecognized commands
            # Convert all arguments to the appropriate type if possible
            for arg in args:
                try:
                    # Try to convert to int or float if it looks like a number
                    if arg.isdigit():
                        method_args.append(int(arg))
                    elif arg.replace('.', '', 1).isdigit() and arg.count('.') <= 1:
                        method_args.append(float(arg))
                    else:
                        method_args.append(arg)
                except:
                    method_args.append(arg)
        
        # Check if the method exists on the object
        if not hasattr(obj, cmd):
            return f"Unknown command: {cmd}. Type 'help' to see available commands."
        
        # Get the method
        method = getattr(obj, cmd)
        
        # Call the method with the appropriate arguments
        result = method(*method_args, **method_kwargs)
        
        # Process the result based on its type
        if isinstance(result, dict):
            
            # process pstart result to create an image
            if "image" in result:
                image_data = result["image"]
                    
                # Create a figure with the right size
                height, width = image_data.shape
                figsize = (8, 8)  # Standard size for better visibility
                
                # Create the plot
                fig, ax = plt.subplots(figsize=figsize)
                im = ax.imshow(image_data, cmap=cm.get_cmap(method_kwargs.get('colormap', 'viridis')))
                ax.vlines([image_data.shape[1]//2], 0, image_data.shape[1], colors='w', linestyles='dotted')
                ax.hlines([image_data.shape[0]//2], 0, image_data.shape[0], colors='w', linestyles='dotted')
                if hasattr(obj, 'rois'):
                    for i_roi, (roi_name, roi) in enumerate(obj.rois.items()):
                        ax.add_patch(plt.Rectangle((roi.roi_x_min, roi.roi_z_min), 
                                                    roi.roi_x_max - roi.roi_x_min, 
                                                    roi.roi_z_max - roi.roi_z_min, 
                                                    edgecolor=f'C{i_roi}', facecolor='none', linestyle='dashed'))
                    # ax.vlines([obj.roi.roi_z_min, obj.roi.roi_z_max], obj.roi.roi_x_min, obj.roi.roi_x_max, colors='r', linestyles='dashed')
                    # ax.hlines([obj.roi.roi_x_min, obj.roi.roi_x_max], obj.roi.roi_z_min, obj.roi.roi_z_max, colors='r', linestyles='dashed')
                
                # Remove axis labels and ticks for cleaner look
                ax.set_xticks([])
                ax.set_yticks([])
                ax.set_xlim(0, image_data.shape[1]-1)
                ax.set_ylim(0, image_data.shape[0]-1)
                
                # Save to file if requested
                if save_path is not None:
                    # Ensure the directory exists
                    save_dir = os.path.dirname(save_path)
                    if save_dir and not os.path.exists(save_dir):
                        os.makedirs(save_dir)
                        
                    # Save the figure
                    fig.savefig(save_path, bbox_inches='tight', dpi=150)
                
                # Convert to PNG for returning
                buf = io.BytesIO()
                fig.savefig(buf, format='png', bbox_inches='tight')
                plt.close(fig)
                buf.seek(0)
                
                # Get the PNG data
                png_data = buf.getvalue()
                
                result = Image(data=png_data, format="png")

            # process dscan result to create a plot
            elif 'scan_details' in result and result['scan_details'] is not None:
                
                scan_details = result['scan_details']

                # Extract scan data
                scan_params = scan_details.get('scan_params')
                scan_results = scan_details.get('scan_results')
                param_name = scan_details.get('param_name', 'Parameter')
                
                # Check if fitting was performed
                fit_type = scan_details.get('fit_type', None)
                fit_params = scan_details.get('fit_params', None)
                
                num_rows = len(scan_results)
                # Create figure
                fig = plt.figure(figsize=(6.4, 4.8 * num_rows))
                axes = fig.subplots(num_rows, 1)
                for i_roi, roi_name in enumerate(scan_results.keys()):
                    ax = axes[i_roi] if num_rows > 1 else axes
                    # Set plot labels and title
                    ax.set_xlabel(param_name)
                    ax.set_ylabel('Intensity')
                    
                    # plt.grid(True, alpha=0.3)
                    # plt.legend()
                    # Plot data points
                    
                    ax.scatter(scan_params, scan_results[roi_name], 
                                color=f'C{i_roi}', label='Data points')
                    
                    # Plot fit if available
                    if fit_params and fit_type:
                        # Try to import fitting functions
                        try:
                            from llm4xray.xrayexpt.experiment_spec_utils import gaussian, lorentzian
                        except ImportError:
                            # Define locally if import fails
                            def gaussian(x, a, x0, sigma, offset=0):
                                return a * np.exp(-(x - x0)**2 / (2 * sigma**2)) + offset

                            def lorentzian(x, a, x0, gamma, offset=0):
                                return a * gamma**2 / ((x - x0)**2 + gamma**2) + offset

                        # Create smooth curve for plotting
                        x_smooth = np.linspace(min(scan_params), max(scan_params), 500)
                        
                        # Plot appropriate curve based on fit type
                        if fit_type == 'gaussian':
                            y_fit = gaussian(x_smooth, 
                                            fit_params[roi_name]['a'], 
                                            fit_params[roi_name]['x0'], 
                                            fit_params[roi_name]['sigma'], 
                                            fit_params[roi_name]['offset'])
                            ax.plot(x_smooth, y_fit, c=f'C{i_roi}', linestyle='-', 
                                    label=f'Gaussian fit (center={fit_params[roi_name]["x0"]:.4f})')
                        elif fit_type == 'lorentzian':
                            y_fit = lorentzian(x_smooth, 
                                            fit_params[roi_name]['a'], 
                                            fit_params[roi_name]['x0'], 
                                            fit_params[roi_name]['gamma'], 
                                            fit_params[roi_name]['offset'])
                            ax.plot(x_smooth, y_fit, c=f'C{i_roi}', linestyle='-', 
                                    label=f'Lorentzian fit (center={fit_params[roi_name]["x0"]:.4f})')
                        
                        # Add peak position indicator
                        # plt.axvline(x=fit_params[roi_name]['x0'], color=f'C{i_roi}', linestyle='--', alpha=0.7)
                        ax.vlines([fit_params[roi_name]['x0']],
                                  ymin=min(scan_results[roi_name]), 
                                  ymax=max(scan_results[roi_name]), 
                                  colors=f'C{i_roi}', linestyles='--', alpha=0.7)
                        
                        try:
                            ax.set_title(f'ROI: {roi_name}; Center: {fit_params[roi_name]["x0"]:.4f} ± {fit_params[roi_name]["rel_errors"][1]:.4f}')
                        except (KeyError, IndexError):
                            pass
                
                
                # Save to file if requested
                if save_path is not None:
                    save_dir = os.path.dirname(save_path)
                    if save_dir and not os.path.exists(save_dir):
                        os.makedirs(save_dir)
                        
                    plt.savefig(save_path, bbox_inches='tight', dpi=150)
                
                # Convert plot to image format that LLM can understand
                buf = io.BytesIO()
                plt.savefig(buf, format='png', bbox_inches='tight', dpi=150)
                plt.close()
                buf.seek(0)
                
                # Get the PNG data
                png_data = buf.getvalue()
                result = Image(data=png_data, format="png")

        return result
        
    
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


@mcp.tool()
def optimize_lattice_parameter( a: float, b: float, c: float, alpha: float, beta: float, gamma: float, 
                                H: float, K: float, L: float,
                                two_theta_measured: float, 
                                wavelength: float, target_param: str = 'a', 
                                session_id: str = None, store_as: str = None, 
                                ctx: Context = None) -> str:
    """
    Optimize a single lattice parameter based on measured 2θ for a given (H,K,L) reflection.
    
    Args:
        a, b, c: Lattice constants in Angstroms
        alpha, beta, gamma: Lattice angles in degrees
        H, K, L: Miller indices of the reflection to optimize
        two_theta_measured: Measured 2θ angle in degrees
        wavelength: X-ray wavelength in Angstroms
        target_param: Parameter to optimize: 'a', 'b', 'c', 'alpha', 'beta', or 'gamma'
        session_id: The session ID to use. If not provided, a new session will be created.
        store_as: If provided, the result will be stored with this name in the session for later use.
    
    Returns:
        String representation of updated lattice parameters with optimization information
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
    
    try:
        
        # Convert 2θ to d-spacing using Bragg's law
        theta_rad = np.radians(two_theta_measured / 2)
        d_observed = wavelength / (2 * np.sin(theta_rad))
        
        # Original parameters
        params = {'a': a, 'b': b, 'c': c, 'alpha': alpha, 'beta': beta, 'gamma': gamma}
        
        def objective(x):
            """Objective function to minimize: |d_calculated - d_observed|"""
            # Update the target parameter
            test_params = params.copy()
            test_params[target_param] = x
            
            # Create lattice and calculate d-spacing
            try:
                lattice = Lattice.from_parameters(
                    test_params['a'], test_params['b'], test_params['c'],
                    test_params['alpha'], test_params['beta'], test_params['gamma']
                )
                d_calculated = lattice.d_hkl([H, K, L])
                return abs(d_calculated - d_observed)
            except Exception:
                # Return large error if lattice construction fails
                return 1e10
        
        # Set reasonable bounds for optimization
        current_value = params[target_param]
        if target_param in ['a', 'b', 'c']:
            # For lattice constants, search within ±20% of current value
            bounds = (current_value * 0.8, current_value * 1.2)
        else:
            # For angles, set reasonable physical bounds
            if target_param in ['alpha', 'beta', 'gamma']:
                bounds = (60, 120)  # degrees
        
        # Perform optimization
        result = minimize_scalar(objective, bounds=bounds, method='bounded')
        
        if result.success:
            # Update the optimized parameter
            optimized_params = params.copy()
            optimized_params[target_param] = result.x
            
            # Calculate final d-spacing for verification
            final_lattice = Lattice.from_parameters(
                optimized_params['a'], optimized_params['b'], optimized_params['c'],
                optimized_params['alpha'], optimized_params['beta'], optimized_params['gamma']
            )
            d_final = final_lattice.d_hkl([H, K, L])
            
            # Add optimization info
            optimized_params['optimization_info'] = {
                'target_parameter': target_param,
                'original_value': current_value,
                'optimized_value': result.x,
                'change': result.x - current_value,
                'percent_change': 100 * (result.x - current_value) / current_value,
                'd_observed': d_observed,
                'd_calculated': d_final,
                'd_error': abs(d_final - d_observed),
                'success': True
            }
            
            # Store the result if requested
            if store_as:
                print(f"Storing optimized lattice parameters as '{store_as}' in session {session_id}")
                session["objects"][store_as] = optimized_params
                session["current_object"] = store_as
                print(f"Session {session_id} now has {len(session['objects'])} objects")
            
            # Format output
            output = f"""Lattice Parameter Optimization Results (Session: {session_id}):

Original Parameters:
  a = {a:.6f} Å, b = {b:.6f} Å, c = {c:.6f} Å
  α = {alpha:.3f}°, β = {beta:.3f}°, γ = {gamma:.3f}°

Optimized Parameters:
  a = {optimized_params['a']:.6f} Å, b = {optimized_params['b']:.6f} Å, c = {optimized_params['c']:.6f} Å
  α = {optimized_params['alpha']:.3f}°, β = {optimized_params['beta']:.3f}°, γ = {optimized_params['gamma']:.3f}°

Optimization Details:
  Target parameter: {target_param}
  Original value: {current_value:.6f}
  Optimized value: {result.x:.6f}
  Change: {result.x - current_value:.6f} ({100 * (result.x - current_value) / current_value:.2f}%)
  
  Peak: ({H}, {K}, {L})
  Measured 2θ: {two_theta_measured:.3f}°
  d-spacing observed: {d_observed:.6f} Å
  d-spacing calculated: {d_final:.6f} Å
  d-spacing error: {abs(d_final - d_observed):.8f} Å
  
  Optimization successful: {result.success}"""
            
            if store_as:
                output += f"\n\nResult stored as '{store_as}' in session {session_id}"
            
            return output
            
        else:
            # Optimization failed
            error_output = f"""Lattice Parameter Optimization Failed (Session: {session_id}):

Target parameter: {target_param}
Peak: ({H}, {K}, {L})
Measured 2θ: {two_theta_measured:.3f}°
Error: Optimization did not converge

Original parameters unchanged:
  a = {a:.6f} Å, b = {b:.6f} Å, c = {c:.6f} Å
  α = {alpha:.3f}°, β = {beta:.3f}°, γ = {gamma:.3f}°"""
            
            return error_output
    
    except Exception as e:
        import traceback
        error_traceback = traceback.format_exc()
        return f"Error in lattice parameter optimization (Session: {session_id}): {e}\n\nTraceback:\n{error_traceback}"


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
    parser.add_argument("--module-path", "-path", type=str, default="xrayexpt_spec.py",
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
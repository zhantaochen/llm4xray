#!/usr/bin/env python
"""
MCP Server Script Inspector - analyzes your server script to identify potential issues.

Usage:
    python inspect_server_script.py path/to/your/interpreter_server_librechat.py
"""

import ast
import argparse
import importlib.util
import inspect
import os
import sys
from pathlib import Path
import pprint

def print_with_divider(title, content=None):
    """Print a section title with divider and optional content."""
    width = 80
    print("\n" + "=" * width)
    print(f"{title.center(width)}")
    print("=" * width)
    if content is not None:
        print(content)

def analyze_imports(node, file_path):
    """Analyze imports in the AST node."""
    imports = []
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.Import):
            for name in child.names:
                imports.append({"type": "import", "name": name.name, "alias": name.asname})
        elif isinstance(child, ast.ImportFrom):
            module = child.module
            for name in child.names:
                imports.append({
                    "type": "importfrom", 
                    "module": module, 
                    "name": name.name, 
                    "alias": name.asname
                })
    
    # Check for common MCP modules
    mcp_modules = []
    problematic_imports = []
    
    for imp in imports:
        if imp["type"] == "import" and imp["name"] in ["mcp", "mirascope"]:
            mcp_modules.append(imp["name"])
        elif imp["type"] == "importfrom" and imp["module"] in ["mcp", "mirascope"]:
            mcp_modules.append(f"{imp['module']}.{imp['name']}")
        
        # Check for potentially problematic imports
        problematic_modules = ["asyncio", "anyio", "jsonrpc", "socket", "threading"]
        if any(prob in (imp.get("name") or "") for prob in problematic_modules):
            problematic_imports.append(imp)
    
    return {"imports": imports, "mcp_modules": mcp_modules, "problematic": problematic_imports}

def analyze_functions(node):
    """Analyze functions and methods in the AST node."""
    functions = []
    
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.FunctionDef):
            funcs = analyze_function(child)
            functions.extend(funcs)
        elif isinstance(child, ast.ClassDef):
            for method in [n for n in ast.iter_child_nodes(child) if isinstance(n, ast.FunctionDef)]:
                funcs = analyze_function(method, class_name=child.name)
                functions.extend(funcs)
    
    return functions

def analyze_function(node, class_name=None):
    """Analyze a single function or method."""
    functions = []
    
    # Get function name and args
    name = node.name
    args = []
    
    # Check if it's a method in a class
    qualified_name = f"{class_name}.{name}" if class_name else name
    
    # Check for handler methods
    is_handler = False
    tool_related = False
    
    handler_names = ["handle", "handler", "process", "execute", "call", "invoke"]
    tool_names = ["tool", "function", "methods", "commands"]
    
    if any(h in name.lower() for h in handler_names):
        is_handler = True
    if any(t in name.lower() for t in tool_names):
        tool_related = True
    
    # Look for stdin/stdout usage
    uses_stdin = False
    uses_stdout = False
    
    for node_child in ast.walk(node):
        if isinstance(node_child, ast.Name):
            if node_child.id in ["stdin", "stdout", "stderr"]:
                if node_child.id == "stdin":
                    uses_stdin = True
                elif node_child.id == "stdout":
                    uses_stdout = True
    
    functions.append({
        "name": qualified_name,
        "is_handler": is_handler,
        "tool_related": tool_related,
        "uses_stdin": uses_stdin,
        "uses_stdout": uses_stdout
    })
    
    return functions

def analyze_script(file_path):
    """Analyze an MCP server script for potential issues."""
    # Read the script file
    with open(file_path, 'r') as f:
        script_content = f.read()
    
    # Parse into AST
    try:
        module = ast.parse(script_content)
    except SyntaxError as e:
        print(f"Error parsing {file_path}: {e}")
        return None
    
    # Analyze imports
    import_info = analyze_imports(module, file_path)
    
    # Analyze functions
    functions = analyze_functions(module)
    
    # Check for main execution block
    has_main_execution = "__main__" in script_content and "__name__" in script_content
    
    # Look for common MCP patterns
    mcp_patterns = {
        "jsonrpc": "jsonrpc" in script_content.lower(),
        "tools/call": "tools/call" in script_content,
        "tools/list": "tools/list" in script_content,
        "session": "session" in script_content.lower(),
        "server": "server" in script_content.lower(),
        "create_session": "create_session" in script_content,
        "send_message": "send_message" in script_content,
        "tool_call": "tool_call" in script_content or "tool_calls" in script_content,
        "continue_conversation": "continue_conversation" in script_content,
    }
    
    return {
        "file_path": file_path,
        "import_info": import_info,
        "functions": functions,
        "has_main_execution": has_main_execution,
        "mcp_patterns": mcp_patterns
    }

def analyze_potential_issues(analysis):
    """Identify potential issues based on the analysis."""
    issues = []
    
    # Check if key MCP modules are imported
    required_modules = ["mcp"]
    missing_modules = [m for m in required_modules if not any(m in x for x in analysis["import_info"]["mcp_modules"])]
    if missing_modules:
        issues.append(f"Missing key MCP modules: {', '.join(missing_modules)}")
    
    # Check for problematic imports
    if analysis["import_info"]["problematic"]:
        issues.append(f"Potentially problematic imports: {analysis['import_info']['problematic']}")
    
    # Check for stdin/stdout handling
    if not any(f["uses_stdin"] and f["uses_stdout"] for f in analysis["functions"]):
        issues.append("No function seems to be handling both stdin and stdout")
    
    # Check for tool-related functions
    if not any(f["tool_related"] for f in analysis["functions"]):
        issues.append("No tool-related functions found")
    
    # Check for handler functions
    if not any(f["is_handler"] for f in analysis["functions"]):
        issues.append("No handler functions found")
    
    # Check for MCP patterns
    missing_patterns = [k for k, v in analysis["mcp_patterns"].items() if not v]
    if missing_patterns:
        issues.append(f"Missing common MCP patterns: {', '.join(missing_patterns)}")
    
    # Check for main execution block
    if not analysis["has_main_execution"]:
        issues.append("No main execution block found")
    
    return issues

def suggest_modifications(analysis, issues):
    """Suggest modifications to fix potential issues."""
    suggestions = []
    
    # Suggest adding missing imports
    if "Missing key MCP modules" in str(issues):
        suggestions.append("Add necessary MCP imports:\n```python\nimport mcp\nfrom mirascope.mcp import ToolRegistry\n```")
    
    # Suggest adding stdin/stdout handling
    if "No function seems to be handling both stdin and stdout" in str(issues):
        suggestions.append("Add stdin/stdout handling:\n```python\nimport sys\n\ndef process_requests():\n    while True:\n        line = sys.stdin.readline()\n        if not line:\n            break\n        # Process request\n        sys.stdout.write(response)\n        sys.stdout.flush()\n```")
    
    # Suggest adding main execution block
    if "No main execution block found" in str(issues):
        suggestions.append("Add main execution block:\n```python\nif __name__ == \"__main__\":\n    # Initialize your server\n    process_requests()\n```")
    
    # Suggest common MCP patterns
    missing_patterns = [k for k, v in analysis["mcp_patterns"].items() if not v]
    if "create_session" in missing_patterns:
        suggestions.append("Add create_session tool:\n```python\ndef create_session():\n    # Create a new session\n    return {\"session_id\": \"unique_session_id\"}\n```")
    
    if "send_message" in missing_patterns:
        suggestions.append("Add send_message tool:\n```python\ndef send_message(session_id, message):\n    # Process message\n    return {\"message\": {\"role\": \"assistant\", \"content\": \"response\"}}\n```")
    
    return suggestions

def run_server_directly(file_path):
    """Try to run the server script directly to see if it works."""
    print_with_divider("TESTING SERVER EXECUTION")
    
    # Try importing the module
    try:
        module_name = Path(file_path).stem
        spec = importlib.util.spec_from_file_location(module_name, file_path)
        if not spec or not spec.loader:
            print(f"Failed to create module spec for {file_path}")
            return False
            
        module = importlib.util.module_from_spec(spec)
        if not module:
            print(f"Failed to create module from spec for {file_path}")
            return False
            
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        
        print(f"Successfully imported {module_name} module")
        
        # Look for MCP-related functions
        mcp_functions = []
        for name, obj in inspect.getmembers(module):
            if inspect.isfunction(obj) and any(x in name.lower() for x in ["tool", "session", "message", "handle"]):
                mcp_functions.append(name)
        
        if mcp_functions:
            print(f"Found MCP-related functions: {', '.join(mcp_functions)}")
        else:
            print("No MCP-related functions found in the module")
        
        return True
    except Exception as e:
        print(f"Error importing module: {e}")
        return False

def inspect_script(file_path):
    """Inspect an MCP server script and print analysis."""
    print_with_divider(f"INSPECTING MCP SERVER SCRIPT: {file_path}")
    
    # Check if file exists
    if not os.path.exists(file_path):
        print(f"ERROR: File not found: {file_path}")
        return
    
    # Perform analysis
    analysis = analyze_script(file_path)
    if not analysis:
        return
    
    # Print basic info
    print_with_divider("BASIC INFORMATION")
    print(f"File: {analysis['file_path']}")
    print(f"Has main execution block: {analysis['has_main_execution']}")
    
    # Print import information
    print_with_divider("IMPORTS")
    for imp in analysis["import_info"]["imports"]:
        if imp["type"] == "import":
            print(f"import {imp['name']}" + (f" as {imp['alias']}" if imp['alias'] else ""))
        else:
            print(f"from {imp['module']} import {imp['name']}" + (f" as {imp['alias']}" if imp['alias'] else ""))
    
    # Print MCP-related modules
    print_with_divider("MCP MODULES")
    for module in analysis["import_info"]["mcp_modules"]:
        print(f"- {module}")
    
    # Print functions
    print_with_divider("FUNCTIONS AND METHODS")
    for func in analysis["functions"]:
        print(f"- {func['name']}")
        print(f"  Handler: {func['is_handler']}, Tool-related: {func['tool_related']}")
        print(f"  Uses stdin: {func['uses_stdin']}, Uses stdout: {func['uses_stdout']}")
    
    # Print MCP patterns
    print_with_divider("MCP PATTERNS")
    for pattern, found in analysis["mcp_patterns"].items():
        print(f"- {pattern}: {'✅' if found else '❌'}")
    
    # Identify potential issues
    issues = analyze_potential_issues(analysis)
    
    print_with_divider("POTENTIAL ISSUES")
    if issues:
        for issue in issues:
            print(f"- {issue}")
    else:
        print("No potential issues identified")
    
    # Suggest modifications
    if issues:
        suggestions = suggest_modifications(analysis, issues)
        
        print_with_divider("SUGGESTED MODIFICATIONS")
        for suggestion in suggestions:
            print(f"{suggestion}\n")
    
    # Try running the server directly
    run_server_directly(file_path)
    
    print_with_divider("CONCLUSION")
    if issues:
        print("The script has some potential issues that may need to be addressed.")
        print("Try the suggested modifications or use a more standard MCP server implementation.")
    else:
        print("The script appears to be a valid MCP server implementation.")
        print("If you're still having issues, check for runtime errors or protocol incompatibilities.")

def main():
    parser = argparse.ArgumentParser(description="MCP Server Script Inspector")
    parser.add_argument("file", help="Path to the MCP server script to inspect")
    args = parser.parse_args()
    
    inspect_script(args.file)

if __name__ == "__main__":
    main()
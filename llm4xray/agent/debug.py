#!/usr/bin/env python
"""
Simple test script to check if an MCP server is responsive.
This script bypasses the full agent workflow and just tests basic communication.

Usage:
    python mcp_server_test.py path/to/your/interpreter_server_librechat.py
"""

import json
import os
import select
import subprocess
import sys
import time
from pathlib import Path

def main(server_script_path):
    """Test basic communication with an MCP server."""
    server_script = Path(server_script_path)
    if not server_script.exists():
        print(f"Error: Server script not found: {server_script}")
        return False
    
    print(f"\n=== Testing MCP Server: {server_script} ===\n")
    
    # Start the server process
    print("Starting server process...")
    process = subprocess.Popen(
        ["python", str(server_script)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,  # Line buffered
        env=os.environ.copy()
    )
    
    # Wait for server to initialize
    print("Waiting for server to initialize...")
    time.sleep(2)
    
    # Check if process is still running
    if process.poll() is not None:
        stdout, stderr = process.communicate()
        print(f"Server process terminated. Exit code: {process.returncode}")
        print(f"STDOUT: {stdout}")
        print(f"STDERR: {stderr}")
        return False
    
    # Function to send a command and wait for response
    def send_command(command, timeout=10):
        print(f"\n> Sending command: {json.dumps(command)}")
        
        # Send command
        command_json = json.dumps(command) + "\n"
        process.stdin.write(command_json)
        process.stdin.flush()
        
        # Check for stderr output
        ready_to_read = select.select([process.stderr], [], [], 0.1)[0]
        if ready_to_read:
            stderr_data = process.stderr.readline()
            if stderr_data:
                print(f"STDERR: {stderr_data.strip()}")
        
        # Wait for response with timeout
        print(f"Waiting for response (timeout: {timeout}s)...")
        start_time = time.time()
        response_line = None
        
        while time.time() - start_time < timeout:
            # Check if still running
            if process.poll() is not None:
                stdout, stderr = process.communicate()
                print(f"Server process terminated. Exit code: {process.returncode}")
                print(f"STDOUT: {stdout}")
                print(f"STDERR: {stderr}")
                return None
            
            # Check for response
            ready_to_read = select.select([process.stdout], [], [], 0.5)[0]
            if ready_to_read:
                response_line = process.stdout.readline()
                if response_line:
                    print(f"< Received response: {response_line.strip()}")
                    try:
                        return json.loads(response_line)
                    except json.JSONDecodeError:
                        print(f"Error: Invalid JSON response")
                        return None
            
            # Print waiting message every few seconds
            elapsed = time.time() - start_time
            if int(elapsed) > 0 and int(elapsed) % 2 == 0:
                print(f"  Still waiting... ({int(elapsed)}s)")
        
        print(f"Error: No response after {timeout} seconds")
        return None
    
    try:
        # Test 1: Try ping
        print("\n=== Test 1: Simple Ping ===")
        ping_cmd = {"jsonrpc": "2.0", "id": "ping", "method": "ping", "params": {}}
        ping_result = send_command(ping_cmd, timeout=5)
        
        if ping_result:
            print("✓ Ping successful!")
        else:
            print("✗ Ping failed, but this may be normal if the server doesn't support ping")
        
        # Test 2: List tools
        print("\n=== Test 2: List Tools ===")
        list_tools_cmd = {"jsonrpc": "2.0", "id": "list_tools", "method": "tools/list", "params": {}}
        tools_result = send_command(list_tools_cmd)
        
        if tools_result and "result" in tools_result:
            print(f"✓ Tool listing successful!")
            tools = tools_result.get("result", {}).get("tools", [])
            if tools:
                print(f"Found {len(tools)} tools:")
                for i, tool in enumerate(tools, 1):
                    print(f"  {i}. {tool.get('name', 'Unknown')}")
            else:
                print("No tools found in response")
        else:
            print("✗ Tool listing failed")
        
        # Test 3: Create session
        print("\n=== Test 3: Create Session ===")
        create_session_cmd = {
            "jsonrpc": "2.0", 
            "id": "create_session", 
            "method": "tools/call", 
            "params": {
                "name": "create_session",
                "arguments": {}
            }
        }
        session_result = send_command(create_session_cmd)
        
        if session_result and "result" in session_result:
            session_id = session_result.get("result", {}).get("session_id")
            if session_id:
                print(f"✓ Session created! ID: {session_id}")
                
                # Test 4: Send a simple message
                print("\n=== Test 4: Send Message ===")
                send_msg_cmd = {
                    "jsonrpc": "2.0", 
                    "id": "send_message", 
                    "method": "tools/call", 
                    "params": {
                        "name": "send_message",
                        "arguments": {
                            "session_id": session_id,
                            "message": {"role": "user", "content": "Hello, can you help me with an X-ray experiment?"}
                        }
                    }
                }
                msg_result = send_command(send_msg_cmd, timeout=30)
                
                if msg_result and "result" in msg_result:
                    print("✓ Message sent successfully!")
                    assistant_msg = msg_result.get("result", {}).get("message", {})
                    if assistant_msg:
                        print(f"\nAssistant's response: {assistant_msg.get('content', '')[:200]}...")
                        
                        # Check for tool calls
                        tool_calls = assistant_msg.get("tool_calls", [])
                        if tool_calls:
                            print(f"\nFound {len(tool_calls)} tool calls:")
                            for i, call in enumerate(tool_calls, 1):
                                print(f"  {i}. Tool: {call.get('name', 'Unknown')}")
                                print(f"     Arguments: {call.get('arguments', {})}")
                    else:
                        print("No assistant message in response")
                else:
                    print("✗ Message sending failed")
            else:
                print("✗ Session created but no session ID returned")
        else:
            print("✗ Session creation failed")
            
    except KeyboardInterrupt:
        print("\nTest interrupted by user")
    except Exception as e:
        print(f"Error during testing: {e}")
    finally:
        # Clean up
        print("\n=== Cleaning Up ===")
        if process:
            print("Terminating server process...")
            process.terminate()
            try:
                process.wait(timeout=5)
                print("Server process terminated")
            except subprocess.TimeoutExpired:
                print("Server process did not terminate gracefully, forcing...")
                process.kill()
        
        print("\nTest completed")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} path/to/interpreter_server_script.py")
        sys.exit(1)
    
    main(sys.argv[1])
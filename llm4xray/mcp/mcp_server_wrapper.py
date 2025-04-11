#!/usr/bin/env python
"""
Enhanced HTTP wrapper for your MCP server script with extensive debugging.
This script starts your original MCP server and exposes it via HTTP.

Usage:
    python debug_mcp_wrapper.py --server-script path/to/your/interpreter_server_librechat.py --port 8000
"""

import argparse
import asyncio
import json
import logging
import os
import subprocess
import sys
import time
import select
import threading
from pathlib import Path

from aiohttp import web

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("server_wrapper_debug.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("server_wrapper")

class MCPServerWrapper:
    """Wrapper that exposes an MCP server via HTTP with enhanced debugging."""
    
    def __init__(self, server_script_path: str):
        """Initialize the wrapper with the path to the MCP server script."""
        self.server_script = server_script_path
        self.process = None
        self.request_id = 0
        self.stderr_thread = None
        self.stdout_thread = None
        self.stop_threads = False
    
    def monitor_stderr(self):
        """Monitor the stderr of the MCP server process and log it."""
        while not self.stop_threads and self.process and not self.process.stderr.closed:
            try:
                line = self.process.stderr.readline()
                if not line:
                    if self.process.poll() is not None:
                        logger.warning("Server process terminated while monitoring stderr")
                        break
                    time.sleep(0.1)
                    continue
                
                logger.warning(f"SERVER STDERR: {line.strip()}")
                print(f"SERVER STDERR: {line.strip()}")
            except Exception as e:
                logger.error(f"Error monitoring stderr: {e}")
                break
    
    def monitor_stdout(self):
        """Monitor the stdout of the MCP server process and log it without consuming responses."""
        while not self.stop_threads and self.process and not self.process.stdout.closed:
            try:
                # Check if there's data to read without blocking
                ready_to_read = select.select([self.process.stdout], [], [], 0.1)[0]
                if not ready_to_read:
                    if self.process.poll() is not None:
                        logger.warning("Server process terminated while monitoring stdout")
                        break
                    time.sleep(0.1)
                    continue
                
                # Check if there's data without consuming it
                # This is just for debugging - actual response reading happens in send_command
                peek = self.process.stdout.peek(1024)
                if peek:
                    logger.debug(f"SERVER STDOUT AVAILABLE: {len(peek)} bytes")
                
                time.sleep(0.1)
            except Exception as e:
                logger.error(f"Error monitoring stdout: {e}")
                break
    
    async def start_server(self):
        """Start the MCP server as a subprocess with enhanced monitoring."""
        try:
            logger.info(f"Starting MCP server: {self.server_script}")
            print(f"Starting MCP server: {self.server_script}")
            
            # Check if script exists
            script_path = Path(self.server_script)
            if not script_path.exists():
                logger.error(f"Server script not found: {script_path}")
                print(f"ERROR: Server script not found: {script_path}")
                return False
            
            # Print script content for debugging
            try:
                with open(script_path, 'r') as f:
                    script_content = f.read()
                logger.debug(f"Server script content:\n{script_content}")
            except Exception as e:
                logger.warning(f"Could not read script content: {e}")
            
            # Start the server process with shell=True to see the full command
            cmd = [sys.executable, str(script_path)]
            logger.info(f"Running command: {' '.join(cmd)}")
            
            # Set up environment with PATH and PYTHONPATH
            env = os.environ.copy()
            
            # Start process with pipes
            self.process = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,  # Line buffered
                env=env
            )
            
            # Start monitoring threads
            self.stop_threads = False
            self.stderr_thread = threading.Thread(target=self.monitor_stderr)
            self.stderr_thread.daemon = True
            self.stderr_thread.start()
            
            self.stdout_thread = threading.Thread(target=self.monitor_stdout)
            self.stdout_thread.daemon = True
            self.stdout_thread.start()
            
            # Give the server some time to initialize
            print("Waiting for server to initialize...")
            time.sleep(2)
            
            # Check if the process is running
            if self.process.poll() is not None:
                # Process has terminated
                exit_code = self.process.returncode
                stdout, stderr = self.process.communicate()
                logger.error(f"Server failed to start. Exit code: {exit_code}")
                logger.error(f"STDOUT: {stdout}")
                logger.error(f"STDERR: {stderr}")
                print(f"Server failed to start. Exit code: {exit_code}")
                print(f"STDOUT: {stdout}")
                print(f"STDERR: {stderr}")
                return False
            
            # Test communication with a simple ping
            logger.info("Testing server communication with ping...")
            print("Testing server communication with ping...")
            
            ping_successful = await self.test_ping()
            if ping_successful:
                logger.info("Ping successful, server is responsive")
                print("Ping successful, server is responsive")
            else:
                logger.warning("Ping failed, but continuing anyway as some servers don't support ping")
                print("Ping failed, but continuing anyway as some servers don't support ping")
            
            logger.info("Server started successfully")
            print("Server started successfully")
            return True
            
        except Exception as e:
            logger.error(f"Error starting server: {e}")
            print(f"Error starting server: {e}")
            return False
    
    async def test_ping(self):
        """Test if the server responds to a simple ping command."""
        try:
            # Try three different ping formats
            formats = [
                {"jsonrpc": "2.0", "id": "ping", "method": "ping", "params": {}},
                {"id": "ping", "method": "ping"},
                {"id": "ping", "method": "echo", "params": {"message": "hello"}}
            ]
            
            for i, format in enumerate(formats):
                try:
                    logger.info(f"Trying ping format {i+1}: {json.dumps(format)}")
                    print(f"Trying ping format {i+1}: {json.dumps(format)}")
                    
                    # Send the ping
                    command_json = json.dumps(format) + "\n"
                    self.process.stdin.write(command_json)
                    self.process.stdin.flush()
                    
                    # Wait for response with timeout
                    response = await asyncio.get_event_loop().run_in_executor(
                        None, self.read_response_with_timeout, 2
                    )
                    
                    if response:
                        logger.info(f"Ping format {i+1} successful: {response}")
                        print(f"Ping format {i+1} successful: {response}")
                        return True
                    
                    logger.warning(f"No response to ping format {i+1}")
                    print(f"No response to ping format {i+1}")
                    
                except Exception as e:
                    logger.error(f"Error with ping format {i+1}: {e}")
                    print(f"Error with ping format {i+1}: {e}")
            
            # Try dumping the JSON-RPC protocol compatibility details
            try:
                jsonrpc_cmd = {"jsonrpc": "2.0", "id": "discover", "method": "rpc.discover", "params": {}}
                logger.info(f"Trying JSON-RPC discovery: {json.dumps(jsonrpc_cmd)}")
                print(f"Trying JSON-RPC discovery: {json.dumps(jsonrpc_cmd)}")
                
                command_json = json.dumps(jsonrpc_cmd) + "\n"
                self.process.stdin.write(command_json)
                self.process.stdin.flush()
                
                response = await asyncio.get_event_loop().run_in_executor(
                    None, self.read_response_with_timeout, 2
                )
                
                if response:
                    logger.info(f"JSON-RPC discovery successful: {response}")
                    print(f"JSON-RPC discovery successful: {response}")
                    return True
                
                logger.warning("No response to JSON-RPC discovery")
                print("No response to JSON-RPC discovery")
                
            except Exception as e:
                logger.error(f"Error with JSON-RPC discovery: {e}")
                print(f"Error with JSON-RPC discovery: {e}")
            
            return False
            
        except Exception as e:
            logger.error(f"Error testing ping: {e}")
            print(f"Error testing ping: {e}")
            return False
    
    def read_response_with_timeout(self, timeout):
        """Read a response from stdout with timeout."""
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            # Check if process is still running
            if self.process.poll() is not None:
                return None
            
            # Check if there's data to read
            ready_to_read = select.select([self.process.stdout], [], [], 0.1)[0]
            if not ready_to_read:
                continue
            
            # Try to read a line
            line = self.process.stdout.readline()
            if line:
                return line.strip()
        
        return None
    
    async def send_command(self, command: dict) -> dict:
        """Send a command to the MCP server and get the response with enhanced error handling."""
        if not self.process or self.process.poll() is not None:
            raise RuntimeError("Server process is not running")
            
        try:
            # Ensure the command has an ID and jsonrpc version
            if "id" not in command:
                self.request_id += 1
                command["id"] = f"req_{self.request_id}"
            
            if "jsonrpc" not in command:
                command["jsonrpc"] = "2.0"
            
            # Serialize command to JSON and send to the server
            command_json = json.dumps(command) + "\n"
            logger.debug(f"Sending command: {command_json.strip()}")
            print(f"\nSending command to server: {command_json.strip()}")
            
            # Check process status before writing
            if self.process.poll() is not None:
                error_msg = f"Server process terminated. Exit code: {self.process.returncode}"
                logger.error(error_msg)
                print(error_msg)
                return {"error": error_msg}
            
            # Write to stdin
            try:
                self.process.stdin.write(command_json)
                self.process.stdin.flush()
                logger.debug("Command sent successfully")
                print("Command sent successfully")
            except Exception as e:
                error_msg = f"Error writing to server stdin: {e}"
                logger.error(error_msg)
                print(error_msg)
                return {"error": error_msg}
            
            # Read response from server with timeout
            print("Waiting for server response...")
            response = await asyncio.get_event_loop().run_in_executor(
                None, self.read_response_with_timeout, 30
            )
            
            if not response:
                # Try to dump stderr content
                stderr_content = ""
                if not self.process.stderr.closed:
                    ready = select.select([self.process.stderr], [], [], 0.1)[0]
                    if ready:
                        stderr_content = self.process.stderr.read()
                
                error_msg = f"No response from server after 30 seconds. STDERR: {stderr_content}"
                logger.error(error_msg)
                print(error_msg)
                
                # Check process status
                if self.process.poll() is not None:
                    exit_code = self.process.returncode
                    logger.error(f"Server process terminated with exit code: {exit_code}")
                    print(f"Server process terminated with exit code: {exit_code}")
                
                # Try sending a simple ping to see if server is still responsive
                print("Sending ping to check server responsiveness...")
                ping_cmd = {"jsonrpc": "2.0", "id": "ping", "method": "ping", "params": {}}
                self.process.stdin.write(json.dumps(ping_cmd) + "\n")
                self.process.stdin.flush()
                
                ping_response = self.read_response_with_timeout(2)
                if ping_response:
                    print(f"Received ping response: {ping_response}")
                else:
                    print("No response to ping either. Server may be hanging.")
                
                return {"error": error_msg}
                
            logger.debug(f"Received response: {response}")
            print(f"Received server response: {response}")
            
            # Parse response
            try:
                response_obj = json.loads(response)
                return response_obj
            except json.JSONDecodeError:
                error_msg = f"Failed to parse response as JSON: {response}"
                logger.error(error_msg)
                print(error_msg)
                return {"error": error_msg}
                
        except Exception as e:
            error_msg = f"Error communicating with server: {str(e)}"
            logger.error(error_msg, exc_info=True)
            print(error_msg)
            return {"error": error_msg}
    
    async def handle_request(self, request):
        """Handle an HTTP request by forwarding it to the MCP server."""
        try:
            # Check if server is still running
            if not self.process or self.process.poll() is not None:
                error_msg = "Server process is not running"
                if self.process:
                    error_msg += f" (Exit code: {self.process.returncode})"
                logger.error(error_msg)
                return web.json_response({"error": error_msg}, status=500)
            
            # Parse request body
            try:
                body = await request.json()
                logger.debug(f"Received request: {json.dumps(body)}")
            except json.JSONDecodeError:
                logger.error("Invalid JSON in request body")
                return web.json_response({"error": "Invalid JSON in request body"}, status=400)
            
            # Forward command to MCP server
            response = await self.send_command(body)
            
            # Return response
            return web.json_response(response)
            
        except Exception as e:
            logger.error(f"Error handling request: {e}", exc_info=True)
            return web.json_response({"error": str(e)}, status=500)
    
    def stop_server(self):
        """Stop the MCP server and monitoring threads."""
        # Stop monitoring threads
        self.stop_threads = True
        if self.stderr_thread and self.stderr_thread.is_alive():
            self.stderr_thread.join(timeout=2)
        if self.stdout_thread and self.stdout_thread.is_alive():
            self.stdout_thread.join(timeout=2)
        
        # Stop server process
        if self.process:
            logger.info("Stopping MCP server...")
            print("Stopping MCP server...")
            
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                logger.warning("Server did not terminate gracefully, killing...")
                print("Server did not terminate gracefully, killing...")
                self.process.kill()
            
            logger.info("Server stopped")
            print("Server stopped")

async def start_http_server(wrapper, host, port):
    """Start an HTTP server that forwards requests to the MCP server."""
    app = web.Application()
    app.router.add_post('/', wrapper.handle_request)
    app.router.add_get('/status', lambda request: web.json_response({"status": "running"}))
    
    # Setup shutdown handler
    async def shutdown(app):
        wrapper.stop_server()
    
    app.on_shutdown.append(shutdown)
    
    # Start the server
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host, port)
    await site.start()
    
    logger.info(f"HTTP server started at http://{host}:{port}/")
    print(f"HTTP server started at http://{host}:{port}/")
    print(f"You can check server status at http://{host}:{port}/status")
    
    # Keep the server running
    while True:
        # Check if MCP server process is still running
        if wrapper.process and wrapper.process.poll() is not None:
            exit_code = wrapper.process.returncode
            logger.error(f"MCP server process terminated unexpectedly. Exit code: {exit_code}")
            print(f"MCP server process terminated unexpectedly. Exit code: {exit_code}")
            
            # Try to restart the server
            print("Attempting to restart the MCP server...")
            restart_successful = await wrapper.start_server()
            if not restart_successful:
                logger.error("Failed to restart MCP server, shutting down HTTP server")
                print("Failed to restart MCP server, shutting down HTTP server")
                return
        
        await asyncio.sleep(5)

async def main():
    parser = argparse.ArgumentParser(description="Enhanced HTTP wrapper for MCP server")
    parser.add_argument("--server-script", type=str, required=True,
                        help="Path to the MCP server script")
    parser.add_argument("--host", type=str, default="localhost",
                        help="Host to bind the HTTP server to (default: localhost)")
    parser.add_argument("--port", type=int, default=8000,
                        help="Port to bind the HTTP server to (default: 8000)")
    parser.add_argument("--init-timeout", type=int, default=5,
                        help="Timeout in seconds for server initialization (default: 5)")
    args = parser.parse_args()
    
    # Log all arguments
    logger.info(f"Starting with arguments: {args}")
    
    # Create and start the wrapper
    wrapper = MCPServerWrapper(args.server_script)
    server_started = await wrapper.start_server()
    
    if not server_started:
        logger.error("Failed to start MCP server, exiting")
        print("Failed to start MCP server, exiting")
        return
    
    try:
        # Start the HTTP server
        await start_http_server(wrapper, args.host, args.port)
    except KeyboardInterrupt:
        logger.info("Server interrupted by user")
        print("\nServer interrupted by user")
    finally:
        # Stop the MCP server
        wrapper.stop_server()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nServer interrupted by user")
    except Exception as e:
        logger.error(f"Unhandled exception: {e}", exc_info=True)
        print(f"Unhandled exception: {e}")
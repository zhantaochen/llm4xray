# Code Repository: An Agentic Artificially Intelligent X-ray Scientist

For best experience on Code Ocean, we strongly recommend launching a cloud workstation with Visual Studio Code (vscode).

**Note:** Clicking "Reproducible Run" will execute the GUI script, but the URL will not be directly accessible due to cloud environment limitations. Please launch the vscode workstation and open the GUI there.

Before proceeding, please install this package by
```
cd code
pip install -e .
```

## Overview

This repository contains a virtual beamline simulator and a model context protocol server to enable LLM-driven X-ray experiments. The system consists of three main components:

1. **Virtual Beamline Simulator**: A physics-based simulation environment
2. **Interactive GUI**: A Panel-based web interface for human interaction
3. **MCP Server**: A Model Context Protocol server that allows LLMs to control the simulator

## Getting Started

### 1. Exploring the Simulator

Start by reviewing the Jupyter notebook `simulator_demo.ipynb`, which demonstrates the core functionalities of our virtual beamline simulator. This notebook serves as a debugging and exploration tool for human users, showing how the underlying simulator works before LLM integration.

### 2. Running the Interactive GUI

The simulator includes a web-based graphical interface for interactive exploration.

**Note:** Due to cloud environment limitations, the GUI can only be run through the vscode option and before running the following commands, make sure that you first execute the following command:
```
export BOKEH_ALLOW_WS_ORIGIN=live.codeocean.com
```

If you still encounter trouble running this GUI, please download the code and run it locally with the required dependencies installed.

**Launch the GUI:**
```bash
# Standard GUI version
python llm4xray/xrayexpt/gui.py

# Alternative GUI script
python llm4xray/xrayexpt/gui_spec.py
```

This launches a Panel web application accessible through a local URL. 

### 3. Setting Up LLM Integration via MCP Server

The Model Context Protocol (MCP) server enables LLMs to autonomously control the X-ray simulator. We support two deployment methods:

#### Option A: Claude Desktop (Recommended)

Claude Desktop provides the simplest way to see LLM-controlled virtual experiments in action.

**Installation:** 
Please install this package first by:
```bash
conda activate llm4xray
cd code
pip install -e .
```

**Configuration:**
Add the following configuration to your Claude Desktop MCP settings:

```json
{
  "mcpServers": {
    "xrayexperiment_spec": {
      "command": "path/to/your/.conda/envs/llm4xray/bin/python",
      "args": [
        "/code/llm4xray/mcp/interpreter_server_spec.py"
      ],
      "env": {
        "MODULE_PATH": "/code/llm4xray/mcp/xrayexpt_spec.py"
      }
    }
  }
}
```

For detailed setup instructions, visit Claude's [MCP documentation](https://modelcontextprotocol.io/docs/develop/connect-local-servers).

Once you get the MCP server set up for Claude Desktop, you can start asking Claude to do virtual experiments. To do so, first copy and paste both the long prompt `/code/assets/prompts/17_2_mcp.md` and the short prompt `/code/assets/prompts/17_2_mcp_inp.md` (remember to modify necessary information there). Then the virtual experiment will be carried out automatically by Claude. 

To use other LLM providers, please see the following section.

#### Option B: LibreChat (Advanced)

[LibreChat](https://www.librechat.ai/docs/local) offers access to multiple LLM providers but requires more complex setup. 

**Quick Start:**
```bash
python llm4xray/mcp/interpreter_server_spec.py --sse --port 3001
```

This starts a Server-Sent Events (SSE) server that LibreChat can connect to, enabling access to various LLM providers beyond Claude.

**Detailed Instructions:** See `code/assets/librechat_notes/README.md` for complete LibreChat integration steps.

## Real Beamline Integration

For actual beamline experiments, we provide a specialized script for SSRL Beamline 17-2:

```bash
python llm4xray/mcp/interpreter_server_ssrl172.py
```

This script adapts the virtual simulator interface for real experimental hardware.

## Architecture Overview

- **Simulator Demonstration** (`simulator_demo.ipynb`): Physics simulation and basic functionality
- **GUI for Simulator** (`gui.py`, `gui_spec.py`): Human-interactive web interface  
- **MCP Integration** (`interpreter_server_*.py`): LLM control interface
- **Real Hardware** (`interpreter_server_ssrl172.py`): Production beamline adapter
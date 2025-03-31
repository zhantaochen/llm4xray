"""
Run this with MCP server using
python interpreter_server.py -path xrayexpt.py
"""


# from ..xrayexpt.experiment import XrayExperiment
# Get the path to the directory containing llm4xray
# At the top of gui.py
import sys
from pathlib import Path

# root_dir = Path(__file__).parent.parent.parent
# sys.path.append(str(root_dir))
# try:
from llm4xray.xrayexpt.experiment import XrayExperiment

# import sys
# print("Python path:", sys.path)
# try:
#     from llm4xray.xrayexpt.experiment import XrayExperiment
#     print("Successfully imported XrayExperiment")
# except ImportError as e:
#     print(f"Import error: {e}")

def create_experiment():
    """Create an X-ray experiment instance.
    When no arguments are passed, it will create a new experiment using the default configuration.
    """
    return XrayExperiment()

# def create_experiment():
#     """Create a simple test experiment."""
#     return {"status": "success", "message": "Test experiment created"}
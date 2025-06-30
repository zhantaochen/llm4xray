"""
Run this with MCP server using
python interpreter_server.py -path xrayexpt.py
"""


# from ..xrayexpt.experiment import XrayExperiment
# Get the path to the directory containing llm4xray
# At the top of gui.py
import sys
import os
from pathlib import Path
from llm4xray.xrayexpt.experiment_spec import XrayExperimentSPEC
from omegaconf import OmegaConf

# Get the absolute path of this file and its parent.parent directory
current_file_path = Path(__file__).resolve()
default_config_path = os.path.join(current_file_path.parent.parent.parent, 'config/17_2_config_multigrain_Co3Sn2S2.yaml')

def create_experiment(config_path=None):
    """Create an X-ray experiment instance.
    When no arguments are passed, it will create a new experiment using the default configuration.
    """

    if config_path is None:
        config_path = default_config_path
    config_path = Path(config_path)
    config = OmegaConf.load(config_path)
    experiment = XrayExperimentSPEC(
        beam_params=config.beam,
        diffractometer_params=config.diffractometer,
        sample_params=config.sample,
        roi_params=config.roi,
    )

    return experiment

# def create_experiment():
#     """Create a simple test experiment."""
#     return {"status": "success", "message": "Test experiment created"}
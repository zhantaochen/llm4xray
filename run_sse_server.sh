#!/bin/bash
source ~/miniconda3/etc/profile.d/conda.sh

# Activate the conda environment
conda activate llm4xray

# Run your Python script
python llm4xray/mcp/interpreter_server_spec.py --sse --port 3001

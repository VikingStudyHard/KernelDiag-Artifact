
import json
from pathlib import Path
import os

GRAPH_FILE = Path("/root/download_dir/graph.txt")
# Ensure the parent directory exists
# GRAPH_FILE.parent.mkdir(parents=True, exist_ok=True)
RES_FILE = Path("/root/download_dir/explanation.txt")

def parse_key_value_args(args):
    """Parse key=value format arguments into a dictionary."""
    parsed = {}
    for arg in args:
        if '=' in arg:
            key, value = arg.split('=', 1)
            parsed[key] = value
        else:
            print(f"Error: Invalid argument format \'{arg}\'. Expected key=value format.")
            sys.exit(1)
    return parsed

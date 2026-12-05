import json
import os
from pathlib import Path

# Use absolute path based on this file's location so it works regardless of CWD
FILE = Path(__file__).resolve().parent / "user_profile.json"

def load_profile():

    if not os.path.exists(FILE):
        # Return default profile if file doesn't exist yet
        return {}

    with open(FILE, "r") as f:
        return json.load(f)


def save_name(name):

    data = load_profile()

    data["name"] = name

    with open(FILE, "w") as f:
        json.dump(
            data,
            f,
            indent=2
        )
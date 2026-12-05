import json
import os
from pathlib import Path

# Use absolute path based on this file's location so it works regardless of CWD
FILE_PATH = Path(__file__).resolve().parent / "history.json"

def load_history():

    if not os.path.exists(FILE_PATH):
        return []

    with open(FILE_PATH, "r") as f:
        return json.load(f)


messages = load_history()


def add_message(role, content):

    messages.append({
        "role": role,
        "content": content
    })

    with open(FILE_PATH, "w") as f:
        json.dump(messages, f, indent=2)


def get_history():

    return messages[-20:]
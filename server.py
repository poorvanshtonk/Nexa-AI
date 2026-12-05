import os
import runpy
import sys

if __name__ == "__main__":
    # Ensure server directory is in sys.path and is current working directory
    server_dir = os.path.join(os.path.dirname(__file__), "server")
    if server_dir not in sys.path:
        sys.path.insert(0, server_dir)
    os.chdir(server_dir)
    runpy.run_path(os.path.join(server_dir, "server.py"), run_name="__main__")

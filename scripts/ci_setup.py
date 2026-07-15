import sys
import subprocess
import shutil
import os

def main():
    is_windows = sys.platform == "win32"

    if is_windows:
        print("CI Setup: Running on Windows...")
        # On Windows, we assume uv is already installed and in the PATH.
        # We just sync the dependencies.
        print("CI Setup: Syncing dependencies...")
        subprocess.run(["uv", "sync", "--group", "dev"], check=True)
    else:
        print("CI Setup: Running on Linux...")
        # Check and install git and curl if not present
        if shutil.which("apt-get"):
            print("CI Setup: Installing git and curl using apt-get...")
            subprocess.run("apt-get update -qq && apt-get install -y -qq git curl", shell=True, check=True)
        elif shutil.which("apk"):
            print("CI Setup: Installing git and curl using apk...")
            subprocess.run("apk add --no-cache git curl", shell=True, check=True)
        
        # Check and install uv if not present
        if not shutil.which("uv"):
            print("CI Setup: Installing uv to /usr/local/bin...")
            # Run the installer script, specifying INSTALL_DIR to ensure it is in the PATH
            subprocess.run("curl -LsSf https://astral.sh/uv/install.sh | INSTALL_DIR=/usr/local/bin sh", shell=True, check=True)
        
        # Sync dependencies
        print("CI Setup: Syncing dependencies...")
        subprocess.run(["uv", "sync", "--group", "dev"], check=True)

if __name__ == "__main__":
    main()

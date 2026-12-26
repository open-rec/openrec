"""Local published service origins shared by smoke checks and pytest fixtures."""
import os

PORTS = {"server": 13579, "web": 12345, "console": 8095, "rank": 8123}


def origin(service):
    default = f"http://127.0.0.1:{PORTS[service]}"
    return os.environ.get(f"OPENREC_TEST_{service.upper()}_URL", default).rstrip("/")

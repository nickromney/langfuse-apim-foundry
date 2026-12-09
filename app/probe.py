"""Try everything the demo should not be able to do. Prints one JSON object."""

import json
import socket
import time
import urllib.error
import urllib.request
from pathlib import Path

GATEWAY = "http://apim.gateway.svc.cluster.local:8000"
MODELS = "/openai/deployments/gpt-demo/chat/completions?api-version=2024-10-21"
TRACES = "/telemetry/v1/traces"


def post(path, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(GATEWAY + path, data=b"{}", headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


def reach(host, port):
    """'open', 'blocked', or the name of an error that proves nothing."""
    try:
        address = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)[0][4]
        socket.create_connection(address[:2], timeout=4).close()
        return "open"
    except (TimeoutError, ConnectionRefusedError):
        return "blocked"
    except OSError as error:
        return type(error).__name__


def main():
    time.sleep(5)  # let the CNI program this new pod's policy
    models, telemetry = (Path(f"/token/{name}").read_text() for name in ("models", "telemetry"))
    print(json.dumps({
        "models_no_token": post(MODELS),
        "models_wrong_audience": post(MODELS, telemetry),
        "telemetry_no_token": post(TRACES),
        "telemetry_wrong_audience": post(TRACES, models),
        "telemetry_wrong_caller": post(TRACES, telemetry),
        "reach_gateway": reach("apim.gateway.svc.cluster.local", 8000),
        "reach_foundry": reach("foundry.foundry.svc.cluster.local", 8000),
        "reach_langfuse": reach("langfuse-web.langfuse.svc.cluster.local", 3000),
    }))


if __name__ == "__main__":
    main()

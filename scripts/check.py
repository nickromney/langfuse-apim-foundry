"""Judge the evidence verify.sh collected. Exits 1 if any check fails."""

import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

LANGFUSE = "http://127.0.0.1:13100"
FOUNDRY = "http://127.0.0.1:13101"
REFUSED = ("models_no_token", "models_wrong_audience", "telemetry_no_token",
           "telemetry_wrong_audience", "telemetry_wrong_caller")


def probe_checks(probe):
    yield from ((f"gateway answers 401: {name}", probe[name] == 401) for name in REFUSED)
    yield "demo can reach the gateway", probe["reach_gateway"] == "open"
    yield "demo cannot reach Foundry", probe["reach_foundry"] == "blocked"
    yield "demo cannot reach Langfuse", probe["reach_langfuse"] == "blocked"


def trace_checks(demo, observations):
    generations = [o for o in observations if o.get("type") == "GENERATION"]
    yield "Langfuse holds one generation", len(generations) == 1
    generation = generations[0] if generations else {}
    usage = generation.get("usageDetails") or {}
    yield "its token counts match Foundry's", (
        demo["input_tokens"] > 0 and demo["output_tokens"] > 0
        and usage.get("input") == demo["input_tokens"] and usage.get("output") == demo["output_tokens"])
    yield "it carries the gateway's request ID", (
        bool(demo["gateway_request_id"]) and demo["gateway_request_id"] in json.dumps(generation.get("metadata")))


def fetch_observations(trace_id, attempts=40):
    """Ingestion is asynchronous, so wait for the generation to appear."""
    auth = base64.b64encode(f"pk-lf-demo:{os.environ['LANGFUSE_SECRET_KEY']}".encode()).decode()
    url = f"{LANGFUSE}/api/public/v2/observations?traceId={trace_id}&limit=20&fields=core,basic,usage,metadata"
    request = urllib.request.Request(url, headers={"Authorization": f"Basic {auth}"})
    found, problem = [], None
    for _ in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                found, problem = json.load(response)["data"], None
        except OSError as error:
            problem = error
        if any(o.get("type") == "GENERATION" for o in found):
            break
        time.sleep(3)
    if problem:
        print(f"Langfuse read failed: {problem}", file=sys.stderr)
    return found


def foundry_status():
    request = urllib.request.Request(
        f"{FOUNDRY}/openai/deployments/gpt-demo/chat/completions?api-version=2024-10-21",
        data=b'{"messages":[{"role":"user","content":"hi"}]}',
        headers={"api-key": "unused-because-local-auth-is-disabled", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


def main():
    evidence = Path(sys.argv[1])
    demo, probe = (json.loads((evidence / f"{name}.json").read_text()) for name in ("demo", "probe"))
    observations = fetch_observations(demo["trace_id"])
    (evidence / "observations.json").write_text(json.dumps(observations, indent=2))
    checks = [
        *trace_checks(demo, observations),
        *probe_checks(probe),
        ("Foundry refuses API keys", foundry_status() in (401, 403)),
        ("demo and collector namespaces hold no Secret", not (evidence / "secrets.txt").read_text().strip()),
    ]
    for name, passed in checks:
        print("PASS" if passed else "FAIL", name)
    return int(not all(passed for _, passed in checks))


if __name__ == "__main__":
    raise SystemExit(main())

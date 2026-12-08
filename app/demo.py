"""Make one model call through the gateway and send its trace to the collector."""

import json
import urllib.request
from pathlib import Path

from opentelemetry import propagate
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor

GATEWAY = "http://apim.gateway.svc.cluster.local:8000"
COLLECTOR = "http://otel-collector.observability.svc.cluster.local:4318"
DEPLOYMENT = "gpt-demo"
PROMPT = "What is the capital of France?"


def call_model(prompt):
    headers = {
        "Authorization": "Bearer " + Path("/token/models").read_text(),
        "Content-Type": "application/json",
    }
    propagate.inject(headers)
    request = urllib.request.Request(
        f"{GATEWAY}/openai/deployments/{DEPLOYMENT}/chat/completions?api-version=2024-10-21",
        data=json.dumps({"messages": [{"role": "user", "content": prompt}]}).encode(),
        headers=headers,
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response), response.headers["X-Gateway-Request-Id"]


def main():
    provider = TracerProvider(resource=Resource.create({"service.name": "demo"}))
    provider.add_span_processor(SimpleSpanProcessor(OTLPSpanExporter(endpoint=f"{COLLECTOR}/v1/traces")))
    tracer = provider.get_tracer("demo")
    with tracer.start_as_current_span("demo", attributes={"langfuse.trace.name": "demo"}) as root:
        with tracer.start_as_current_span(f"chat {DEPLOYMENT}") as span:
            reply, request_id = call_model(PROMPT)
            answer, usage = reply["choices"][0]["message"]["content"], reply["usage"]
            span.set_attributes({
                "langfuse.observation.type": "generation",
                "langfuse.observation.input": PROMPT,
                "langfuse.observation.output": answer,
                "langfuse.observation.metadata.gateway_request_id": request_id,
                "gen_ai.operation.name": "chat",
                "gen_ai.request.model": DEPLOYMENT,
                "gen_ai.response.model": reply["model"],
                "gen_ai.usage.input_tokens": usage["prompt_tokens"],
                "gen_ai.usage.output_tokens": usage["completion_tokens"],
            })
        trace_id = f"{root.get_span_context().trace_id:032x}"
    provider.shutdown()
    print(json.dumps({
        "trace_id": trace_id,
        "gateway_request_id": request_id,
        "input_tokens": usage["prompt_tokens"],
        "output_tokens": usage["completion_tokens"],
        "answer": answer,
    }))


if __name__ == "__main__":
    main()

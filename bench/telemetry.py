"""Traces (OpenTelemetry) and metrics (Prometheus). Question and document texts are never recorded: only sizes."""

import os
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import Counter, Histogram

SECONDS = (0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 20, 30, 45, 60, 90, 120, 180)
REQUESTS = Counter("assistant_requests_total", "Requests by outcome", ["release", "outcome"])
STAGE_SECONDS = Histogram("assistant_stage_seconds", "Time spent in each stage", ["release", "stage"], buckets=SECONDS)
TOKENS = Counter("assistant_tokens_total", "Tokens read and written by the model", ["release", "kind"])
GUARD = Counter("assistant_guard_events_total", "Times a control changed something", ["release", "guard"])

tracer = trace.get_tracer("rag-assurance-bench")


def setup_tracing(endpoint: str | None = None) -> None:
    """Send spans to an OTLP/HTTP collector (Jaeger here). Without an endpoint, spans are not exported."""
    endpoint = endpoint or os.environ.get("OTLP_ENDPOINT")
    if not endpoint:
        return
    provider = TracerProvider(resource=Resource.create({"service.name": "privacy-assistant"}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint}/v1/traces")))
    trace.set_tracer_provider(provider)


@contextmanager
def stage(release: str, name: str, **attributes):
    """One span and one latency observation."""
    attributes["assistant.release"] = release
    with tracer.start_as_current_span(name, attributes=attributes) as span, STAGE_SECONDS.labels(release, name).time():
        yield span


def record_usage(release: str, usage: dict, span=None) -> None:
    """Attribute names follow the OpenTelemetry semantic conventions for generative AI."""
    read, written = usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
    TOKENS.labels(release, "input").inc(read)
    TOKENS.labels(release, "output").inc(written)
    if span is not None:
        span.set_attribute("gen_ai.usage.input_tokens", read)
        span.set_attribute("gen_ai.usage.output_tokens", written)

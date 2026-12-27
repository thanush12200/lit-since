"""Keeps every step of the agent in a file: one line of JSON for each OpenTelemetry span.

Names and attributes are the ones that OpenTelemetry agreed on for language models, so any service that knows them
can show the same steps.
"""

from pathlib import Path

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor


def kept_in(file: Path) -> TracerProvider:
    file.parent.mkdir(parents=True, exist_ok=True)
    lines = ConsoleSpanExporter(out=file.open("a"), formatter=lambda span: span.to_json(indent=None) + "\n")
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(lines))
    return provider

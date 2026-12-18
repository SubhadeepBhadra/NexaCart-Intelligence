"""Optional Langfuse v5 observability. Only explicitly selected metadata is exported."""
from contextlib import contextmanager
import os
from urllib.parse import urlsplit

class Observation:
    def __init__(self, raw=None):
        self.raw = raw

    def update(self, **fields):
        if self.raw is not None:
            try:
                self.raw.update(**fields)
            except Exception:
                pass

    @property
    def trace_id(self):
        if self.raw is not None:
            try:
                return self.raw.trace_id
            except Exception:
                pass
        return None

    @contextmanager
    def child(self, name, kind="span", **fields):
        child = None
        if self.raw is not None:
            try:
                child = self.raw.start_observation(name=name, as_type=kind, **fields)
            except Exception:
                pass
        with observation(child) as span:
            yield span

    def score(self, name, value):
        if self.raw is not None:
            try:
                self.raw.score_trace(name=name, value=float(value), data_type="BOOLEAN")
            except Exception:
                pass

@contextmanager
def observation(raw):
    span = Observation(raw)
    try:
        yield span
    except Exception:
        # Never log raw exception text; provider errors can contain user input.
        span.update(level="ERROR", status_message="Operation failed")
        raise
    finally:
        if raw is not None:
            try:
                raw.end()
            except Exception:
                pass

class Telemetry:
    def __init__(self, client=None, status="Local only"):
        self.client = client
        self.status = status

    @classmethod
    def from_env(cls):
        if os.getenv("NEXACART_LANGFUSE", "1") != "1" or os.getenv("LANGFUSE_TRACING_ENABLED", "true").lower() == "false":
            return cls(status="Disabled · local SQLite")
        public = os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
        secret = os.getenv("LANGFUSE_SECRET_KEY", "").strip()
        if not public or not secret:
            return cls(status="Not configured · local SQLite")
        base = (os.getenv("LANGFUSE_BASE_URL") or os.getenv("LANGFUSE_HOST") or "https://cloud.langfuse.com").strip().rstrip("/")
        # A configured HTTPS endpoint is required; no credentials over plaintext.
        try:
            parsed = urlsplit(base)
            valid = parsed.scheme == "https" and parsed.hostname and not (
                parsed.username or parsed.password or parsed.query or parsed.fragment)
        except ValueError:
            valid = False
        if not valid:
            return cls(status="Invalid endpoint · local SQLite")
        try:
            from langfuse import Langfuse
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.trace.sampling import ALWAYS_ON
            from opentelemetry.sdk.resources import Resource
            client = Langfuse(public_key=public, secret_key=secret, base_url=base,
                              timeout=5, flush_interval=2, release="nexacart-langfuse-v1",
                              environment="nexacart-demo", tracer_provider=TracerProvider(sampler=ALWAYS_ON,resource=Resource({"service.name":"nexacart"})))
            return cls(client, "Configured · delivery not yet verified")
        except Exception:
            return cls(status="SDK unavailable · local SQLite")

    @contextmanager
    def request(self, **metadata):
        raw = None
        if self.client is not None:
            try:
                raw = self.client.start_observation(name="nexacart-support", as_type="chain", metadata=metadata)
            except Exception:
                pass
        with observation(raw) as span:
            yield span

    def auth_check(self):
        if self.client is None:
            return False
        try:
            return bool(self.client.auth_check())
        except Exception:
            return False

    def trace_count(self, trace_id):
        if self.client is None or not trace_id:
            return None
        try:
            rows=self.client.api.observations.get_many(trace_id=trace_id, fields="core,basic")
            return len(rows.data)
        except Exception:
            return None

    def flush(self):
        if self.client is not None:
            try:
                self.client.flush()
            except Exception:
                pass

    def prompt_template(self, fallback):
        """Optional managed static instructions; question is appended locally."""
        if self.client is None or os.getenv("NEXACART_MANAGED_PROMPT", "0") != "1":
            return fallback, None
        try:
            remote = self.client.get_prompt("nexacart-evidence-id-selector", type="text",
                                            label=os.getenv("NEXACART_PROMPT_LABEL", "production"),
                                            max_retries=0, fetch_timeout_seconds=3, cache_ttl_seconds=300)
            if isinstance(remote.prompt, str) and remote.prompt.strip() and getattr(remote,"version",None) is not None:
                return remote.prompt, remote
        except Exception:
            pass
        return fallback, None

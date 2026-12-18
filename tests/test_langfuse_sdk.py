"""Real SDK export to a throwaway loopback receiver, not a cloud service."""
import gzip
import json
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from langfuse import Langfuse
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.sampling import ALWAYS_ON
from opentelemetry.sdk.resources import Resource
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
from nexacart.telemetry import Telemetry
from nexacart.engine import answer
from nexacart.policies import Registry
from nexacart.retrieval import Retriever

def test_real_sdk_export(monkeypatch):
    requests=[]
    class Receiver(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            body=self.rfile.read(int(self.headers.get("Content-Length",0)))
            if self.headers.get("Content-Encoding")=="gzip":body=gzip.decompress(body)
            requests.append((self.path,body))
            if self.path.endswith("/v1/traces"):
                response=b""
                self.send_response(200)
                self.send_header("Content-Type","application/x-protobuf")
            else:
                batch=json.loads(body).get("batch",[])
                response=json.dumps({"successes":[{"id":e["id"],"status":201} for e in batch],"errors":[]}).encode()
                self.send_response(207)
                self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(response)))
            self.end_headers()
            self.wfile.write(response)
    server=ThreadingHTTPServer(("127.0.0.1",0),Receiver)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    monkeypatch.setenv("NO_PROXY","localhost,127.0.0.1")
    monkeypatch.setenv("no_proxy","localhost,127.0.0.1")
    client=Langfuse(public_key="pk-lf-local-test",secret_key="sk-lf-local-test",
                    base_url=f"http://127.0.0.1:{server.server_port}",timeout=3,
                    tracer_provider=TracerProvider(sampler=ALWAYS_ON,resource=Resource({"service.name":"nexacart"})))
    try:
        r=Registry();d=date(2026,12,18);s=Retriever(r.active(d))
        policy=r.fact("return_days",d)
        def generate(_):
            return json.dumps({"refs":[policy.ref]}),25
        generate.last_usage={"input":15,"output":10,"total":25}
        result=answer("return window private-sdk-marker",r,s,d,"india","gemini",generate,Telemetry(client))
        assert result.verified and result.trace_id
        client.flush()
        spans=[]
        for path,body in requests:
            if path.endswith("/v1/traces"):
                msg=ExportTraceServiceRequest.FromString(body)
                for resource in msg.resource_spans:
                    for scope in resource.scope_spans:spans.extend(scope.spans)
        assert {s.name for s in spans}>={"nexacart-support","policy-retrieval","active-policy-conflicts","gemini-evidence-selection","exact-quote-verification"}
        assert {s.trace_id.hex() for s in spans}=={result.trace_id}
        assert any(s.name=="gemini-evidence-selection" and "25" in str(s.attributes) for s in spans)
        assert not any(b"private-sdk-marker" in body for _,body in requests)
        assert not any(policy.text.encode() in body for _,body in requests)
        assert any(b"exact_evidence_verified" in body for _,body in requests)
    finally:
        client.shutdown()
        server.shutdown()
        server.server_close()

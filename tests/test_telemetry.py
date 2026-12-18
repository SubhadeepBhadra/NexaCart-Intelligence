import json
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock
from nexacart.telemetry import Telemetry
from nexacart.engine import answer
from nexacart.policies import Registry
from nexacart.retrieval import Retriever
from nexacart.store import Store
from nexacart.evidence import PROMPT_INSTRUCTIONS

D=date(2026,12,18)

def inputs():
    r=Registry()
    return r,Retriever(r.active(D))

class Recorded:
    def __init__(self,name,fields):
        self.name=name
        self.fields=fields
        self.children=[]
        self.scores=[]
        self.trace_id="demo-trace"
        self.ended=False
    def start_observation(self,name,**fields):
        child=Recorded(name,fields)
        self.children.append(child)
        return child
    def update(self,**fields):self.fields.update(fields)
    def end(self):self.ended=True
    def score_trace(self,**fields):self.scores.append(fields)

class FakeClient:
    def start_observation(self,name,**fields):
        self.root=Recorded(name,fields)
        return self.root

def test_trace_generation_redacted_and_correlated(tmp_path):
    reg,search=inputs()
    client=FakeClient()
    policy=reg.fact("return_days",D)
    def generate(_):return json.dumps({"refs":[policy.ref]}),50
    generate.last_usage={"input":30,"output":20,"total":50}
    q="return window private-marker-123"
    result=answer(q,reg,search,D,"india","gemini",generate,Telemetry(client))
    assert result.verified and result.trace_id=="demo-trace"
    assert client.root.ended
    children={c.name:c for c in client.root.children}
    assert set(children)=={"policy-retrieval","active-policy-conflicts","gemini-evidence-selection","exact-quote-verification"}
    assert all(c.ended for c in children.values())
    assert children["gemini-evidence-selection"].fields["usage_details"]["total"]==50
    assert client.root.scores[0]["name"]=="exact_evidence_verified"
    assert "private-marker-123" not in repr([client.root.fields,*[c.fields for c in children.values()]])
    assert policy.text not in repr([c.fields for c in children.values()])
    db=Store(tmp_path/"db.sqlite")
    db.record(result)
    assert db.events()[0][-1]=="demo-trace"

def test_provider_failure_traced_without_raw_error():
    r,s=inputs(); client=FakeClient()
    def boom(_):raise RuntimeError("private error marker")
    result=answer("return window",r,s,D,"india","gemini",boom,Telemetry(client))
    assert result.route=="fallback" and result.verified
    generation=client.root.children[-1]
    assert generation.fields["level"]=="ERROR"
    assert "private error marker" not in repr(generation.fields)

def test_telemetry_failure_does_not_change_reply():
    r,s=inputs()
    bad=Mock()
    bad.start_observation.side_effect=RuntimeError("unavailable")
    result=answer("return window",r,s,D,"india","offline",telemetry=Telemetry(bad))
    assert result.route=="extractive" and result.trace_id is None

def test_missing_disabled_invalid_credentials(monkeypatch):
    monkeypatch.setenv("NEXACART_LANGFUSE","1")
    monkeypatch.delenv("LANGFUSE_TRACING_ENABLED",raising=False)
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY",raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY",raising=False)
    assert Telemetry.from_env().client is None
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY","dummy")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY","dummy")
    monkeypatch.setenv("LANGFUSE_BASE_URL","http://example.invalid")
    assert Telemetry.from_env().status.startswith("Invalid endpoint")
    monkeypatch.setenv("NEXACART_LANGFUSE","0")
    assert Telemetry.from_env().status.startswith("Disabled")

def test_managed_prompt_opt_in_and_fallback(monkeypatch):
    client=Mock()
    t=Telemetry(client)
    monkeypatch.setenv("NEXACART_MANAGED_PROMPT","0")
    assert t.prompt_template(PROMPT_INSTRUCTIONS)==(PROMPT_INSTRUCTIONS,None)
    client.get_prompt.assert_not_called()
    monkeypatch.setenv("NEXACART_MANAGED_PROMPT","1")
    remote=SimpleNamespace(prompt="select exact quotes",version=7)
    client.get_prompt.return_value=remote
    assert t.prompt_template(PROMPT_INSTRUCTIONS)==(remote.prompt,remote)
    client.get_prompt.side_effect=RuntimeError()
    assert t.prompt_template(PROMPT_INSTRUCTIONS)==(PROMPT_INSTRUCTIONS,None)

def test_existing_sqlite_schema_migration(tmp_path):
    import sqlite3
    p=tmp_path/"old.sqlite"
    with sqlite3.connect(p) as c:
        c.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, at TEXT, route TEXT, reason TEXT, latency REAL, tokens INTEGER, verified INTEGER, refs TEXT)")
        c.execute("INSERT INTO events VALUES(1,'now','extractive','direct',1,0,1,'[]')")
    db=Store(p)
    assert db.events()[0][-1] is None

def test_trace_readback_count_and_unavailable():
    client=Mock()
    t=Telemetry(client)
    client.api.observations.get_many.return_value=SimpleNamespace(data=[1,2])
    assert t.trace_count("demo-trace")==2
    client.api.observations.get_many.assert_called_once_with(trace_id="demo-trace",fields="core,basic")
    client.api.observations.get_many.side_effect=RuntimeError()
    assert t.trace_count("demo-trace") is None

"""NexaCart Intelligence: server-side secrets, evidence-first support demo."""
from pathlib import Path
from datetime import date
import os
import json
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from nexacart.policies import Registry
from nexacart.retrieval import Retriever
from nexacart.engine import answer,gemini_generator
from nexacart.decisions import assess_return
from nexacart.store import Store
from nexacart.telemetry import Telemetry

ROOT=Path(__file__).resolve().parent
load_dotenv(ROOT/".env")
KEY=os.getenv("GEMINI_API","").strip()
st.set_page_config(page_title="NexaCart Intelligence",page_icon="🛍️",layout="wide")
st.markdown("""<style>
.block-container {padding-top:2.4rem;max-width:1250px}
[data-testid="stSidebar"] {border-right:1px solid rgba(140,140,140,.18)}
[data-testid="stMetric"] {background:rgba(120,140,160,.08);border:1px solid rgba(140,140,140,.18);padding:15px;border-radius:12px}
[data-testid="stChatMessage"] {border-radius:12px}
</style>""",unsafe_allow_html=True)
st.session_state.setdefault("turns",[])
st.session_state.setdefault("ticket_by_turn",{})
@st.cache_resource
def registry():return Registry()
reg=registry()
@st.cache_resource
def telemetry_client():return Telemetry.from_env()
telemetry=telemetry_client()
@st.cache_resource
def store(path):return Store(path)
db=store(os.getenv("NEXACART_DB",str(ROOT/"runtime"/"support.sqlite3")))
@st.cache_resource
def semantic_models(rerank):
    from sentence_transformers import SentenceTransformer,CrossEncoder
    encoder=SentenceTransformer(os.getenv("EMBEDDING_MODEL","sentence-transformers/all-MiniLM-L6-v2"),device="cpu")
    ranker=CrossEncoder(os.getenv("RERANK_MODEL","cross-encoder/ms-marco-MiniLM-L6-v2"),device="cpu") if rerank else None
    return encoder,ranker
@st.cache_resource
def build_retriever(as_of,region,semantic,rerank):
    encoder,ranker=semantic_models(rerank) if semantic else (None,None)
    return Retriever(reg.active(as_of,region),semantic=semantic,encoder=encoder,cross_encoder=ranker)

with st.sidebar:
    st.title("NexaCart")
    st.caption("Policy intelligence workspace")
    st.divider()
    as_of=st.date_input("Policy effective date",value=date.today(),min_value=date(2024,1,1),max_value=date(2035,12,31))
    region=st.selectbox("Policy scope",["india","pilot"],format_func=lambda x:"India" if x=="india" else "Pilot (conflict demo)")
    semantic=st.toggle("Semantic + BM25 hybrid",value=os.getenv("NEXACART_SEMANTIC","1")=="1")
    rerank=st.toggle("Cross-encoder reranking",value=False,disabled=not semantic)
    routes=["Auto routing","Gemini evidence selection","Offline excerpts"]
    mode=st.radio("Response mode",routes,index=0 if KEY else 2)
    if KEY:st.success("Gemini configured")
    else:st.info("Gemini not configured · offline available")
    st.caption("Langfuse: "+telemetry.status)
    st.divider()
    if st.button("Clear chat",width="stretch"):
        st.session_state.turns=[]
        st.session_state.ticket_by_turn={}
        st.rerun()

st.title("Retail policy intelligence")
st.caption("Version-aware support, verified evidence, and review workflows · fictional demo")
conflicts=reg.conflicts(as_of,region)
active=reg.active(as_of,region)
a,b,c=st.columns(3)
a.metric("Active policy revisions",len(active))
b.metric("Active conflicts",len(conflicts))
c.metric("Open reviews",sum(t[-1]=="Open" for t in db.tickets()))
chat,decision,policy,review,metrics=st.tabs(["Support chat","Return eligibility","Policy registry","Review queue","Evaluation & metrics"])

with chat:
    if conflicts:st.warning("Conflicting active rules in this scope will be routed for human review.")
    try:
        search=build_retriever(as_of,region,semantic,rerank and semantic)
        st.caption("Retrieval: "+("BM25 + MiniLM/FAISS + cross-encoder" if semantic and rerank else "BM25 + MiniLM/FAISS" if semantic else "BM25 (offline)"))
    except Exception as exc:
        search=build_retriever(as_of,region,False,False)
        st.warning("Semantic retrieval unavailable. Using BM25 and structured policy facts instead.")
    for i,(question,r,scope) in enumerate(st.session_state.turns):
        with st.chat_message("user"):st.write(question)
        with st.chat_message("assistant"):
            st.write(r.message)
            for ref, quote in r.evidence:
                st.markdown(f"**{ref}**")
                st.write(quote)
            st.caption(f"{r.route.upper()} · {r.reason} · {r.latency_ms/1000:.2f}s · {r.tokens} provider tokens · {scope}")
            if r.attempts:st.caption(f"Gemini attempts: {r.attempts}")
            if r.context_used:st.caption("Follow-up resolved using the previous policy topic.")
            if r.trace_id:st.caption("Langfuse trace ID: "+r.trace_id)
            if r.route in {"escalate","abstain"}:
                if i in st.session_state.ticket_by_turn:
                    st.success(f"Review #{st.session_state.ticket_by_turn[i]} created")
                elif st.button("Create human review",key=f"ticket-{i}"):
                    st.session_state.ticket_by_turn[i]=db.ticket(r.reason,[x[0] for x in r.evidence])
                    st.rerun()
    q=st.chat_input("Ask a retail policy question",disabled=search is None)
    if q and search is not None:
        mode_key={"Auto routing":"auto","Gemini evidence selection":"gemini","Offline excerpts":"offline"}[mode]
        try:generator=gemini_generator(KEY) if KEY and mode_key!="offline" else None
        except Exception:generator=None
        scope=f"{region} · {as_of.isoformat()}"
        previous=st.session_state.turns[-1] if st.session_state.turns else None
        context=previous[1].fact_ids if previous and previous[2]==scope and previous[1].verified else ()
        with st.spinner("Retrieving and checking policy evidence…"):
            result=answer(q,reg,search,as_of,region,mode_key,generator,telemetry,context)
        db.record(result)
        if result.route=="escalate":
            st.session_state.ticket_by_turn[len(st.session_state.turns)]=db.ticket(result.reason,[ref for ref,_ in result.evidence])
        st.session_state.turns.append((q,result,f"{region} · {as_of.isoformat()}"))
        st.rerun()

with decision:
    st.subheader("Return eligibility assessment")
    st.caption("Based on user-entered facts; does not access an order, approve or issue a refund.")
    with st.form("return"):
        days=st.number_input("Calendar days since delivery",min_value=0,max_value=3650,value=10)
        category=st.selectbox("Product category",["standard","personalized","digital","opened_hygiene"])
        unused=st.checkbox("Item is unused",value=True)
        packaging=st.checkbox("Original packaging available",value=True)
        proof=st.checkbox("Proof of purchase available",value=True)
        damaged=st.checkbox("Item is damaged, defective or incorrect")
        if st.form_submit_button("Assess eligibility"):
            outcome=assess_return(reg,as_of,region,days,category,unused,packaging,proof,damaged)
            st.session_state.decision=(outcome,region,as_of)
    if "decision" in st.session_state:
        result,scope,when=st.session_state.decision
        st.markdown(f"### {result.status}")
        st.write(result.reason)
        st.caption(f"Scope: {scope} · Effective: {when} · Sources: {', '.join(result.sources) or 'None'}")

with policy:
    st.subheader("Policy revisions")
    st.caption("Dates are inclusive. All-scope and regional rules can coexist; incompatible structured values trigger a conflict.")
    if conflicts:
        for fact,rows in conflicts.items():
            st.error(f"{fact}: "+ " vs ".join(f"{r.ref} = {r.value}" for r in rows))
    table=[{"Revision":p.ref,"Policy":p.title,"From":str(p.start),"Until":str(p.end or "Open"),"State":"Active" if p in active else "Inactive","Fact":p.fact,"Value":json.dumps(p.value,ensure_ascii=False)} for p in reg.policies]
    st.dataframe(table,width="stretch",hide_index=True)
    selected=st.selectbox("Inspect a policy",reg.policies,format_func=lambda p:p.ref)
    st.info(selected.text)

with review:
    st.subheader("Human review queue")
    st.caption("Local demo queue. No personal details or raw customer questions are saved. No external ticket service is connected.")
    rows=db.tickets()
    if rows:
        st.dataframe(pd.DataFrame(rows,columns=["ID","Created (UTC)","Reason","Sources","Status"]),hide_index=True,width="stretch")
        open_ids=[r[0] for r in rows if r[-1]=="Open"]
        if open_ids:
            chosen=st.selectbox("Close reviewed ticket",open_ids)
            if st.button("Mark reviewed"):
                db.close(chosen)
                st.rerun()
    else:st.info("No reviews have been created.")

with metrics:
    st.subheader("Retrieval benchmark")
    report=ROOT/"reports"/"benchmark.json"
    if report.exists():
        data=json.loads(report.read_text(encoding="utf-8"))
        st.caption(f"{data['cases']} authored synthetic queries · date {data['as_of']} · no claim of production accuracy")
        st.dataframe(pd.DataFrame(data["methods"]),hide_index=True,width="stretch")
    else:st.info("Run python benchmark.py to generate the report.")

    st.subheader("Langfuse observability")
    st.caption(telemetry.status+" · metadata-only traces; no raw questions or prompts.")
    if telemetry.client is not None:
        if st.button("Check Langfuse credentials"):
            if telemetry.auth_check():st.success("Langfuse authentication passed. Trace ingestion is a separate check.")
            else:st.warning("Langfuse authentication could not be verified. SQLite remains available.")
        if st.button("Flush queued trace events"):
            telemetry.flush()
            st.info("Flush requested. Verify ingestion in the Langfuse dashboard.")
        latest=next((r.trace_id for _,r,_ in reversed(st.session_state.turns) if r.trace_id),None)
        if latest and st.button("Verify latest cloud trace"):
            count=telemetry.trace_count(latest)
            if count:st.success(f"Langfuse returned {count} observations for this trace.")
            elif count==0:st.warning("Trace not visible yet. Try again after flushing.")
            else:st.warning("Cloud trace readback could not be verified.")
    quality=ROOT/"reports"/"reliability_evaluation.json"
    if quality.exists():
        result=json.loads(quality.read_text(encoding="utf-8"))
        st.subheader("Prompt-quality regression")
        st.caption("Same authored 29-prompt comparison · not a blind production benchmark")
        st.dataframe(pd.DataFrame(result["comparison"]),hide_index=True,width="stretch")
    st.subheader("Operational telemetry")
    rows=db.events()
    if rows:
        df=pd.DataFrame(rows,columns=["Time (UTC)","Route","Reason","Latency ms","Tokens","Verified","Sources","Trace ID"])
        m1,m2,m3=st.columns(3)
        m1.metric("Requests",len(df))
        m2.metric("Median latency",f"{df['Latency ms'].median():.1f} ms")
        m3.metric("Provider tokens",int(df.Tokens.sum()))
        st.bar_chart(df.Route.value_counts(),height=180)
        st.dataframe(df,hide_index=True,width="stretch")
    else:st.info("Ask a question to populate local telemetry.")

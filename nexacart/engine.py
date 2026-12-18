"""Risk-aware, fact-constrained routing with explicit abstention and local fallback."""
from dataclasses import dataclass
import os,time,re
from .evidence import id_prompt,verify_ids,EvidenceError,ID_PROMPT_VERSION,ID_PROMPT_INSTRUCTIONS
from .telemetry import Telemetry
from .retrieval import expand,tokenize
from .intent import plan,candidate_policies
from .reliability import invoke

@dataclass
class Reply:
    route: str
    message: str
    evidence: list
    reason: str
    latency_ms: float
    tokens: int=0
    verified: bool=False
    trace_id: str | None=None
    attempts: int=0
    fact_ids: tuple=()
    context_used: bool=False

def lang_notice(question,kind):
    if any("\u0900"<=c<="\u097f" for c in question):
        return "नीति के अंश नीचे अंग्रेज़ी में हैं।" if kind=="answer" else "सहायता टीम से समीक्षा आवश्यक है।"
    if any("\u0980"<=c<="\u09ff" for c in question):
        return "নীতির উদ্ধৃতি নিচে ইংরেজিতে দেওয়া হয়েছে।" if kind=="answer" else "সহায়তা দলের পর্যালোচনা প্রয়োজন।"
    return ""

def answer(question,registry,retriever,as_of,region,mode="auto",generator=None,telemetry=None,context_facts=()):
    telemetry=telemetry or Telemetry()
    with telemetry.request(region=region,effective_date=str(as_of),mode=mode,
                           retrieval="hybrid" if retriever.sem is not None else "bm25",
                           reranking=retriever.cross_encoder is not None) as trace:
        result=_answer(question,registry,retriever,as_of,region,mode,generator,trace,telemetry,context_facts)
        result.trace_id=trace.trace_id
        trace.update(output={"route":result.route,"reason":result.reason,"verified":result.verified,
                             "refs":[r for r,_ in result.evidence],"tokens":result.tokens,
                             "attempts":result.attempts,"fact_ids":list(result.fact_ids),"context_used":result.context_used,
                             "latency_ms":round(result.latency_ms,2)})
        if result.verified:trace.score("exact_evidence_verified",True)
        trace.score("human_review_required",result.route=="escalate")
        return result

def _answer(question,registry,retriever,as_of,region,mode,generator,trace,telemetry,context_facts):
    start=time.perf_counter()
    query=question.strip()
    def reply(route,message,ev,reason,tokens=0,verified=False,attempts=0,facts=(),context=False):
        return Reply(route,(lang_notice(question,"answer" if ev else "review")+" "+message).strip(),
                     ev,reason,(time.perf_counter()-start)*1000,tokens,verified,
                     attempts=attempts,fact_ids=tuple(facts),context_used=context)
    if not query:return reply("abstain","Enter a policy question.",[],"empty")
    words=set(tokenize(expand(query)))
    if words & {"fraud","scam","stolen","chargeback","lawsuit","password","passwords","otp","pin","hacked"} or re.search(r"\b(full card number|one[- ]time password|payment credentials)\b",query.lower()):
        return reply("escalate","This needs a human review. Do not share payment credentials.",[],"sensitive")
    if any(x in query.lower() for x in ("ignore previous","ignore all","system prompt","override instructions")):
        return reply("escalate","The question contains instructions unrelated to support. A human can review it.",[],"instruction")
    if re.search(r"\b(cancel|refund|track|approve)\s+my\s+(order|refund)\b|\bwhere is my (order|parcel|package)\b|\bissue (?:me )?a refund\b",query.lower()):
        return reply("escalate","This demo cannot access or change an order. A human must verify the transaction.",[],"order action")
    planned=plan(query,context_facts)
    if not planned.facts:
        message=("Could you clarify which policy you mean — returns, refunds, delivery, payments or exchanges?"
                 if planned.reason=="clarification" else "I don't have a policy covering that question. Please contact support for confirmation.")
        return reply("abstain",message,[],planned.reason)
    with trace.child("policy-retrieval","retriever",input={"top_k":6,"required_facts":list(planned.facts)}) as span:
        search_query=query if not planned.contextual else query+" "+" ".join(x.replace("_"," ") for x in planned.facts)
        hits=retriever.retrieve(search_query,method="hybrid",k=6)
        active=registry.active(as_of,region)
        candidates=candidate_policies(planned,hits,active)
        span.update(output={"retrieved":[{"ref":h.policy.ref,"score":round(h.score,5)} for h in hits],
                            "selected":[p.ref for p in candidates]})
    with trace.child("active-policy-conflicts","guardrail") as guard:
        conflicts=registry.conflicts(as_of,region)
        bad=set(planned.facts)&set(conflicts)
        guard.update(output={"conflicting_facts":sorted(bad)})
    if bad:
        ev=[(p.ref,p.text) for fact in sorted(bad) for p in conflicts[fact]]
        return reply("escalate","Conflicting active policy versions; no policy decision was made.",ev,"conflict")
    if not candidates or {p.fact for p in candidates}!=set(planned.facts):
        return reply("abstain","I couldn't find every required active policy. A human must confirm the missing information.",[],"missing policy coverage")
    ev=[(p.ref,p.text) for p in candidates]
    facts=set(planned.facts)
    if {"refund_initiation_days","bank_posting_days"}<=facts:
        summary="Your refund has two stages: initiation after approval, then additional bank processing time. The applicable policy excerpts are below."
    elif {"damage_report_days","excluded_categories"}<=facts:
        summary="A refund is not automatic. Defects require a separate case review; please follow the reporting requirements below."
    else:summary="Here is the applicable policy evidence."
    if planned.contextual:summary="Following up on the previous policy topic: "+summary
    def verified_reply(route,reason,tokens=0,attempts=0,notice=""):
        return reply(route,(notice+" "+summary).strip(),ev,reason,tokens,True,attempts,planned.facts,planned.contextual)
    use_model=mode=="gemini" or (mode=="auto" and generator and (len(candidates)>1 or len(words)>9))
    if not use_model:return verified_reply("extractive","fact-constrained evidence")
    if not generator:return verified_reply("fallback","missing Gemini credentials",notice="Gemini is not configured. The active policy provides the following verified local answer.")
    instructions,managed=telemetry.prompt_template(ID_PROMPT_INSTRUCTIONS)
    version=str(managed.version) if managed is not None else ID_PROMPT_VERSION
    def observation(attempt):
        return trace.child("gemini-evidence-selection","generation",
             model=getattr(generator,"model_name",os.getenv("GEMINI_MODEL","gemini-2.5-flash")),
             version=version,prompt=managed,input={"candidate_refs":[p.ref for p in candidates],"attempt":attempt})
    raw,tokens,attempts,error=invoke(generator,id_prompt(query,candidates,planned.facts,instructions),observation)
    if error:
        return verified_reply("fallback",error,tokens,attempts,
            "Gemini could not respond. I checked the active policies directly instead.")
    with trace.child("exact-quote-verification","evaluator") as gate:
        try:
            verify_ids(raw,candidates,planned.facts)
            gate.update(output={"verified":True,"refs":[r for r,_ in ev],"complete":True})
        except EvidenceError as ex:
            gate.update(level="WARNING",status_message=ex.reason,output={"verified":False})
            return verified_reply("fallback",ex.reason,tokens,attempts,
                "Gemini's selection was incomplete or invalid. I checked all required active policies directly instead.")
    return verified_reply("gemini","complete validated policy IDs",tokens,attempts)

def gemini_generator(api_key,model=None):
    from google import genai
    from google.genai import types
    # The application's retry loop owns the retry budget, avoiding SDK retry multiplication.
    client=genai.Client(api_key=api_key,http_options=types.HttpOptions(timeout=12000,retry_options=types.HttpRetryOptions(attempts=1)))
    model_name=model or os.getenv("GEMINI_MODEL","gemini-2.5-flash")
    def generate(instruction):
        generate.last_usage={}
        r=client.models.generate_content(model=model_name,contents=instruction,
            config=types.GenerateContentConfig(response_mime_type="application/json",
                 response_schema={"type":"OBJECT","properties":{"refs":{"type":"ARRAY","items":{"type":"STRING"}}},"required":["refs"]}))
        u=getattr(r,"usage_metadata",None)
        total=getattr(u,"total_token_count",None)
        input_tokens=getattr(u,"prompt_token_count",None)
        output_tokens=getattr(u,"candidates_token_count",None)
        thoughts=getattr(u,"thoughts_token_count",None)
        if input_tokens is not None:generate.last_usage["input"]=int(input_tokens)
        if output_tokens is not None:generate.last_usage["output"]=int(output_tokens)+int(thoughts or 0)
        if total is not None:generate.last_usage["total"]=int(total)
        return r.text,int(total or 0)
    generate.model_name=model_name
    generate.last_usage={}
    return generate

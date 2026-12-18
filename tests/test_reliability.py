import json
from datetime import date
from unittest.mock import patch
from nexacart.engine import answer
from nexacart.intent import plan
from nexacart.policies import Registry
from nexacart.retrieval import Retriever

D=date(2026,12,18)
def run(q,mode="offline",generator=None,previous=(),day=D,region="india"):
    reg=Registry()
    return answer(q,reg,Retriever(reg.active(day,region)),day,region,mode,generator,context_facts=previous)
def refs(r):return {x[0] for x in r.evidence}

class ServiceUnavailable(Exception):
    code=503

def test_retries_and_deterministic_complete_fallback():
    calls=[]
    def fail(_):calls.append(1);raise ServiceUnavailable()
    with patch("nexacart.reliability.random.uniform",return_value=0):
        r=run("How long does the complete refund take including bank posting?", "gemini",fail)
    assert len(calls)==3 and r.attempts==3 and r.verified
    assert r.route=="fallback" and r.reason=="provider unavailable"
    assert refs(r)=={"refund-initiation@v1:all","refund-bank@v1:all"}

def test_retry_then_success():
    calls=[]
    def recover(_):
        calls.append(1)
        if len(calls)<2:raise ServiceUnavailable()
        return '{"refs":["payment-methods@v1:all"]}',23
    r=run("Can I use UPI?","gemini",recover)
    assert r.route=="gemini" and r.attempts==2 and r.tokens==23

def test_invalid_id_or_incomplete_output_not_displayed():
    for raw,reason in [('{"refs":["not-a-policy"]}',"invalid citation IDs"),
                       ('{"refs":["refund-initiation@v1:all"]}',"incomplete evidence"),
                       ('not-json',"malformed model output")]:
        r=run("How long does the complete refund take including bank posting?","gemini",lambda _:(raw,7))
        assert r.route=="fallback" and r.reason==reason
        assert len(r.evidence)==2 and r.verified

def test_offline_filters_irrelevant_refund():
    r=run("Can I use UPI at checkout?")
    assert refs(r)=={"payment-methods@v1:all"}

def test_unsupported_and_ambiguous_messages():
    for q in ["Do you offer gift cards?","Can you guarantee same-day delivery?","What is the capital of Neptune?"]:
        r=run(q);assert r.route=="abstain" and r.reason=="unsupported policy"
    assert run("What should I do about it?").reason=="clarification"

def test_multi_fact_defect_exclusion():
    r=run("My personalized product arrived damaged. Am I automatically entitled to a refund?")
    assert refs(r)=={"return-exclusions@v1:all","damage@v1:all"}
    assert "not automatic" in r.message

def test_follow_up_only_for_explicit_dependency():
    first=run("When will my approved refund be initiated?")
    r=run("And how long after that?",previous=first.fact_ids)
    assert r.context_used and refs(r)=={"refund-bank@v1:all"}
    assert not run("What should I do about it?",previous=first.fact_ids).verified
    assert run("And how long after that?").route=="abstain"
    assert not run("Can I pay with UPI?",previous=first.fact_ids).context_used

def test_specific_conflict_does_not_poison_other_topic():
    assert run("Can I use UPI at checkout?",region="pilot").verified
    assert run("How long does standard shipping take?",region="pilot").reason=="conflict"

def test_historical_fact_not_current_in_fallback():
    r=run("What is the return window?","gemini",lambda _:('{"refs":["return-window@v2:all"]}',2),day=date(2025,12,31))
    assert r.route=="fallback" and refs(r)=={"return-window@v1:all"}

def test_missing_credentials_answer_local():
    assert run("What is the return window?","gemini").route=="fallback"

def test_combined_shipping_and_returns():
    assert refs(run("What is the shipping time and return window?"))=={"delivery-standard@v2:all","return-window@v2:all"}

def test_explicit_scoped_followups():
    assert run("And the bank?",previous=("refund_initiation_days",)).context_used
    assert refs(run("What about packaging?",previous=("return_days",)))=={"return-window@v2:all"}

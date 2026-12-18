"""Conservative, domain-specific fact planning; not a general intent classifier."""
from dataclasses import dataclass
import re
from .retrieval import expand,tokenize

@dataclass(frozen=True)
class Plan:
    facts: tuple[str,...]=()
    reason: str=""
    contextual: bool=False

def plan(question, previous=()):
    q=expand(question.lower()).strip()
    words=set(tokenize(q))
    def match(pattern):return bool(re.search(pattern,q))
    # The policy corpus has no coverage for these requested products/promises.
    if match(r"\b(gift\s*cards?|loyalty\s*points?|student\s*discount|same[- ]day|cryptocurrency|cash\s+on\s+delivery|free\s+shipping|express\s+delivery|international\s+shipping|warranty\s+(period|length))\b"):
        return Plan(reason="unsupported policy")
    facts=[]
    def add(*items):
        for x in items:
            if x not in facts:facts.append(x)
    excluded=match(r"\b(personali[sz]\w*|customi[sz]\w*|custom\s+(?:item|product|gift)s?|digital\s+downloads?|hygiene|non[- ]?returnable|not\s+returnable|exclu\w*|exceptions?|change[- ]of[- ]mind)\b")
    damage=match(r"\b(damag\w*|defect\w*|broken|incorrect|wrong\s+(?:item|product)|replacement\s+or\s+refund)\b")
    missing=match(r"\b(missing|lost|non[- ]receipt|never\s+(?:got|received)|not\s+received|nothing\s+arrived|not\s+at\s+my\s+address)\b") and match(r"\b(parcel|package|deliver\w*|courier|shipment|item)\b")
    payment_fail=match(r"\b(pending\s+(?:transaction|payment)|pay\s+again|payment\s+status|failed\s+(?:payment|transaction)|payment\s+fail\w*|transaction\s+pending|debit\w*|deduct\w*|unsuccessful|charged)\b") and match(r"\b(payment|transaction|money|account|pay|deduct\w*|charged)\b") and not match(r"\bdebit\s+cards?\b")
    if missing:add("missing_report_hours")
    if damage:add("damage_report_days")
    if excluded:add("excluded_categories")
    if payment_fail:add("payment_failure_action")
    if match(r"\b(cancel\w*|stop\s+(?:an?\s+)?order)\b"):add("cancellation_rule")
    if match(r"\b(track\w*|follow\s+(?:a\s+)?dispatched\s+shipment)\b"):add("tracking_method")
    if match(r"\b(exchange\w*|swap\w*|change\s+(?:the\s+)?size)\b"):add("exchange_method")
    refund=match(r"\b(refund\w*|reimburse\w*|money\s+back)\b")
    if refund and not (damage or excluded or payment_fail):
        bank=match(r"\b(bank|post\w*|credit\w*|original\s+(?:payment|card)|payment\s+method|account|appear)\b")
        initiate=match(r"\b(initiat\w*|approval|approved|inspection|process\w*|start\w*)\b") and not match(r"\bafter\s+(?:refund\s+)?initiation\b")
        if bank:add("bank_posting_days")
        if initiate:add("refund_initiation_days")
        if initiate and not bank and match(r"\b(approval|approved|inspection)\b") and not match(r"\b(initiat\w*|start\w*)\b") and match(r"\b(how\s+long|how\s+many|time|days)\b"):add("bank_posting_days")
        if not bank and not initiate:add("refund_initiation_days","bank_posting_days")
        # A direct whole-process question requires both stages.
        if match(r"\b(including|total|complete|entire|overall)\b") and match(r"\b(time|days|long|timeline|duration)\b"):
            add("refund_initiation_days","bank_posting_days")
    if not (excluded or damage) and match(r"\b(return\w*|send\s+(?:goods|items?|it|products?)?\s*back)\b") and not refund and not "exchange_method" in facts:
        add("return_days")
    # A question explicitly asking both return deadline and refund timing requires both.
    if refund and not (excluded or damage) and match(r"\breturn\s+(window|deadline|period|policy)\b"):add("return_days")
    if not (payment_fail or refund) and match(r"\b(upi|pay\w*|credit\s+cards?|debit\s+cards?|checkout)\b"):
        if not match(r"\b(shipping|delivery|arrival|dispatch|courier)\b") or match(r"\b(upi|credit\s+cards?|debit\s+cards?|payment\s+(?:methods?|options?))\b"):
            add("accepted_payment")
    if not any(x in facts for x in ("tracking_method","missing_report_hours","cancellation_rule","damage_report_days")) and match(r"\b(shipping|delivery|dispatch\w*|transit|courier|arrival|arrive)\b") and not (refund or "return_days" in facts or excluded):
        add("delivery_days")
    # Explicit multi-topic timing questions can need shipping and return facts.
    if ("return_days" in facts or refund) and match(r"\b(?:shipping|delivery|transit)\s+(?:time|duration|estimate|deadline|period)\b") and match(r"\b(and|also|as well as)\b"):
        add("delivery_days")
    # Only clearly dependent follow-ups can use the previous successfully answered fact IDs.
    # Generic 'what should I do?' remains a clarification request.
    if previous and not facts:
        if match(r"^\s*(and\s+)?(what\s+about\s+)?(the\s+)?(bank|bank\s+processing)\s*[?.]?$") and set(previous)&{"refund_initiation_days","bank_posting_days"}:
            return Plan(("bank_posting_days",),contextual=True)
        if match(r"^\s*(and\s+)?(what\s+about\s+)?(the\s+)?(packaging|proof of purchase)\s*[?.]?$") and "return_days" in previous:
            return Plan(("return_days",),contextual=True)
        if match(r"^\s*(and\s+)?(how\s+(?:many\s+days|long)|what\s+(?:is\s+the\s+deadline|about\s+after\s+that|are\s+the\s+conditions)|how\s+about\s+after\s+that)\b"):
            if "refund_initiation_days" in previous and match(r"after\s+that"):add("bank_posting_days")
            elif len(previous)==1:add(previous[0])
            elif set(previous)<={"refund_initiation_days","bank_posting_days"}:add("refund_initiation_days","bank_posting_days")
            if facts:return Plan(tuple(facts),contextual=True)
    if facts:return Plan(tuple(facts))
    return Plan(reason="clarification" if not words or match(r"\b(it|that|this|they)\b") else "unsupported policy")

def candidate_policies(planned, hits, active):
    """Rank retrieved evidence within requested facts; recover omitted structured slots."""
    candidates=[]
    # One authoritative revision for each requested fact; conflict handled separately.
    for fact in planned.facts:
        ranked=[h.policy for h in hits if h.policy.fact==fact]
        available=[p for p in active if p.fact==fact]
        if not available:return []
        ranked=[p for p in ranked if p.ref in {x.ref for x in available}]
        candidates.append(ranked[0] if ranked else available[0])
    return candidates

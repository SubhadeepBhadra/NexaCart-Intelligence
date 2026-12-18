"""Bounded provider retry; only transient failures are retried."""
import random,time

def failure_reason(exc):
    code=getattr(exc,"code",None) or getattr(exc,"status_code",None)
    if code in (401,403):return "provider authentication"
    if code==429:return "provider rate limited"
    if code in (408,500,502,503,504):return "provider unavailable"
    if isinstance(exc,(TimeoutError,ConnectionError)) or any(x in type(exc).__name__.lower() for x in ("timeout","connect","network")):
        return "provider unavailable"
    return "provider error"

TRANSIENT={"provider rate limited","provider unavailable"}

def invoke(generator,instruction,observe,max_attempts=3,sleep=time.sleep):
    """Return raw, tokens, attempts, failure reason. No raw error text is recorded."""
    for attempt in range(1,max_attempts+1):
        with observe(attempt) as span:
            try:
                raw,tokens=generator(instruction)
                span.update(usage_details=getattr(generator,"last_usage",None) or {"total":tokens},
                            output={"response_received":True})
                return raw,tokens,attempt,None
            except Exception as exc:
                reason=failure_reason(exc)
                span.update(level="ERROR",status_message=reason,output={"response_received":False})
        if reason not in TRANSIENT or attempt==max_attempts:return None,0,attempt,reason
        sleep(min(2.0,.35*2**(attempt-1))+random.uniform(0,.15))

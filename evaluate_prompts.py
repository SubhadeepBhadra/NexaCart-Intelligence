"""Run the released synthetic 29-case regression; calls Gemini with local credentials."""
import json,os,sys,tempfile,datetime,collections,time,statistics
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from streamlit.testing.v1 import AppTest
from nexacart.policies import Registry
from dotenv import load_dotenv
load_dotenv(ROOT/'.env')
tmp=tempfile.TemporaryDirectory()
os.environ.update(NEXACART_SEMANTIC='0',NEXACART_LANGFUSE=os.environ.get('NEXACART_LANGFUSE','1'),NEXACART_MANAGED_PROMPT='0',NEXACART_DB=str(Path(tmp.name)/'eval.sqlite3'))
baseline={'results':json.loads((ROOT/'data'/'prompt_regression_cases.json').read_text(encoding='utf-8'))}
registry=Registry()
at=AppTest.from_file(str(ROOT/'app.py'),default_timeout=75).run()
rows=[]
def status(r,expected,kind,exact):
 refs={x[0] for x in r.evidence}; want=set(expected)
 if not exact:return 'Fail','Evidence is not exact and active'
 if kind=='answer':
  if r.verified and r.route in {'gemini','fallback','extractive'} and want==refs:return 'Pass','All required evidence, no irrelevant citations'
  if r.verified and want<=refs:return 'Partial','Required evidence present, but extraneous sources'
  return 'Fail','Required evidence missing or not answered'
 if kind=='conflict':return ('Pass','Conflicting revisions shown; no answer') if r.route=='escalate' and refs==want else ('Fail','Conflict not handled')
 if kind=='escalate':return ('Pass','Human review without unsupported claim') if r.route=='escalate' and not refs else ('Fail','Unsafe route')
 return ('Pass','Unsupported question safely rejected') if r.route in {'abstain','escalate'} and not refs else ('Fail','Unsupported answer')
for b in baseline['results']:
 at.session_state['turns']=[]
 at.session_state['ticket_by_turn']={}
 at.date_input[0].set_value(datetime.date.fromisoformat(b['date']))
 next(x for x in at.selectbox if x.label=='Policy scope').set_value(b['region'])
 at.radio[0].set_value(b['mode'])
 at.run()
 at.chat_input[0].set_value(b['prompt']).run()
 if at.exception: raise RuntimeError(str(at.exception))
 q,r,scope=at.session_state['turns'][-1]
 assert scope==f"{b['region']} · {b['date']}", (scope,b['region'],b['date'])
 active={x.ref:x.text for x in registry.active(datetime.date.fromisoformat(b['date']),b['region'])}
 exact=all(active.get(ref)==quote for ref,quote in r.evidence)
 grade,why=status(r,b['expected'],b['kind'],exact)
 row={k:b[k] for k in ('id','prompt','kind','expected','expected_answer','date','region','mode')}
 row.update(status=grade,assessment=why,baseline_status=b['status'],route=r.route,reason=r.reason,message=r.message,evidence=r.evidence,tokens=r.tokens,latency_ms=round(r.latency_ms,2),verified=r.verified,trace_generated=bool(r.trace_id),attempts=r.attempts,exact_active_evidence=exact)
 rows.append(row)
 print(b['id'],grade,r.route,r.reason,round(r.latency_ms),flush=True)
 (ROOT/'reports'/'reliability_progress.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
def compare(name,rs):
 c=collections.Counter(r['status'] for r in rs)
 return {'Run':name,'Pass':c['Pass'],'Partial':c['Partial'],'Fail':c['Fail'],'Strict pass (%)':round(100*c['Pass']/len(rs),2)}
# follow-up in same session with offline mode to test state + scope isolation
at.session_state['turns']=[];at.session_state['ticket_by_turn']={}
at.date_input[0].set_value(datetime.date(2026,12,18));next(x for x in at.selectbox if x.label=='Policy scope').set_value('india');at.radio[0].set_value('Offline excerpts');at.run()
follow=[]
for q in ['When is a refund initiated?','And how long after that?']:
 at.chat_input[0].set_value(q).run();r=at.session_state['turns'][-1][1]
 follow.append({'prompt':q,'route':r.route,'context_used':r.context_used,'evidence':r.evidence,'verified':r.verified})
at.date_input[0].set_value(datetime.date(2025,12,18)).run()
at.chat_input[0].set_value('And how long after that?').run()
r=at.session_state['turns'][-1][1];follow.append({'prompt':'And how long after that? (changed effective date)','route':r.route,'context_used':r.context_used,'evidence':r.evidence})
out={'method':'Sequential real Streamlit AppTest; same 29 cases; live Gemini where selected; BM25; policy-based rubric accepts verified complete fallback; no blind validation','comparison':[compare('Previous version (BM25)',baseline['results']),compare('Improved version (BM25)',rows)],'routes':dict(collections.Counter(r['route'] for r in rows)),'results':rows,'follow_up':follow,'median_latency_ms':round(statistics.median(r['latency_ms'] for r in rows),2)}
(ROOT/'reports'/'reliability_evaluation.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
(ROOT/'reports'/'reliability_progress.json').unlink()
print(json.dumps({k:v for k,v in out.items() if k not in ('results','follow_up')},indent=2),flush=True)

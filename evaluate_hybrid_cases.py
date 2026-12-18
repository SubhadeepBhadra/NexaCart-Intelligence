"""Additional authored hybrid/CE offline examples (development tests)."""
import json,sys,os
from pathlib import Path
from datetime import date
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from nexacart.engine import answer
from nexacart.policies import Registry
from nexacart.retrieval import Retriever
from sentence_transformers import SentenceTransformer,CrossEncoder
import torch
torch.set_num_threads(2)
reg=Registry();d=date(2026,12,18)
enc=SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2',device='cpu')
rank=CrossEncoder('cross-encoder/ms-marco-MiniLM-L6-v2',device='cpu')
ret=Retriever(reg.active(d,'india'),semantic=True,encoder=enc,cross_encoder=rank)
cases=[
 ('Which products are not returnable?',['excluded_categories']),
 ('Do you support debit cards?',['accepted_payment']),
 ('What should I do about a pending failed transaction?',['payment_failure_action']),
 ('What if the delivered item is not at my address?',['missing_report_hours']),
 ('How many days after approval does a refund take?',['refund_initiation_days','bank_posting_days']),
 ('Can I exchange a shirt for another size?',['exchange_method']),
 ('Is international shipping available?',[]),
 ('Do you accept cryptocurrency at checkout?',[]),
 ('What is your loyalty points policy?',[]),
 ('Which payment credentials must never be sent?',[]),
 ('Is my order arriving at 4 PM today?',[]),
 ('How long is your product warranty?',[]),
 ('My payment was deducted but payment status is pending. Can I pay again?',['payment_failure_action']),
 ('What is the shipping time and return window?',['delivery_days','return_days']),
 ('Can I return an item without proof of purchase?',['return_days'])]
rows=[]
for q,expected in cases:
 r=answer(q,reg,ret,d,'india','offline')
 actual=list(r.fact_ids)
 ok=set(actual)==set(expected) and (r.verified if expected else r.route in {'abstain','escalate'})
 rows.append({'prompt':q,'expected_facts':expected,'actual_facts':actual,'route':r.route,'message':r.message,'evidence':r.evidence,'passed':bool(ok)})
 print(bool(ok),q,actual,r.route,flush=True)
(ROOT/'reports/extra_hybrid_cases.json').write_text(json.dumps(rows,indent=2))

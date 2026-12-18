"""Compare on a common corpus; synthetic authored test cases, not external validation."""
import argparse,json,statistics,time
from datetime import date
from pathlib import Path
from nexacart.policies import Registry
from nexacart.retrieval import Retriever,SemanticIndex,Hit

def run(semantic=False,rerank=False):
    root=Path(__file__).resolve().parent
    groups=json.loads((root/"data"/"benchmark_cases.json").read_text(encoding="utf-8"))
    cases=[(q,None if fact=="_unknown" else fact) for fact,qs in groups.items() for q in qs]
    when=date(2026,12,18)
    rows=Registry().active(when,"india")
    lexical=Retriever(rows)
    methods={"word overlap":lambda q:lexical.retrieve(q,"baseline"),"BM25":lambda q:lexical.retrieve(q,"lexical")}
    if semantic:
        import torch
        torch.set_num_threads(2)
        from sentence_transformers import SentenceTransformer,CrossEncoder
        enc=SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2",device="cpu")
        prior=SemanticIndex([p.text for p in rows],None,enc)
        def prior_query(q):
            scores=prior.score(q)
            idx=sorted((i for i,s in enumerate(scores) if s>=.30),key=lambda i:-scores[i])[:3]
            return [Hit(rows[i],scores[i],0,scores[i]) for i in idx]
        methods["prior vector-only (same corpus)"]=prior_query
        hybrid=Retriever(rows,semantic=True,encoder=enc)
        methods["BM25 + FAISS RRF"]=lambda q:hybrid.retrieve(q,"hybrid")
        if rerank:
            ranker=CrossEncoder("cross-encoder/ms-marco-MiniLM-L6-v2",device="cpu")
            reranked=Retriever(rows,semantic=True,encoder=enc,cross_encoder=ranker)
            methods["hybrid + cross-encoder"]=lambda q:reranked.retrieve(q,"hybrid")
    summary=[]; detail=[]
    for name, retrieve in methods.items():
        hits=top1=recip=unknown_ok=0; times=[]
        positives=sum(target is not None for _,target in cases)
        negatives=len(cases)-positives
        for q,target in cases:
            start=time.perf_counter()
            result=retrieve(q)
            times.append((time.perf_counter()-start)*1000)
            ranked=[h.policy.fact for h in result]
            if target is None:
                unknown_ok+=not ranked
            elif target in ranked:
                pos=ranked.index(target)+1
                hits+=1; top1+=pos==1; recip+=1/pos
            detail.append({"method":name,"question":q,"expected":target,"retrieved":ranked})
        summary.append({"Method":name,"Recall@3 (%)":round(100*hits/positives,2),"Top-1 (%)":round(100*top1/positives,2),"MRR@3":round(recip/positives,3),"Unknown rejected (%)":round(100*unknown_ok/negatives,2),"Median ms":round(statistics.median(times),2)})
        print(summary[-1],flush=True)
    report={"cases":len(cases),"answerable":positives,"unknown":negatives,"as_of":str(when),"methods":summary,"details":detail,"limitations":"Authored synthetic questions, small policy corpus, retrieval only. Unknown rejection is lack of retrieved candidates, not full engine answer accuracy. Cross-encoder reranks admitted candidates; no guarantee of improvement."}
    (root/"reports").mkdir(exist_ok=True)
    (root/"reports"/"benchmark.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--semantic",action="store_true")
    p.add_argument("--rerank",action="store_true")
    a=p.parse_args();run(a.semantic or a.rerank,a.rerank)

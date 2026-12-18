"""BM25, FAISS semantic retrieval, reciprocal-rank fusion, optional cross-encoder."""
from collections import Counter
from dataclasses import dataclass
import math
import re
import numpy as np

STOP=set("a an the i me my you your we our us it its is are was were be been can could may might should would will do does did have has had to of for from in on at by with about if and or what how when where who which please tell want need many much long".split())
ALIASES={"रिफंड":"refund","वापसी":"return","पैसे":"money","भुगतान":"payment","डिलीवरी":"delivery","रद्द":"cancel","क्षतिग्रस्त":"damaged","ফেরত":"return","রিফান্ড":"refund","টাকা":"money","পেমেন্ট":"payment","ডেলিভারি":"delivery","বাতিল":"cancel","ভাঙা":"damaged","ইউপিআই":"upi","यूपीआई":"upi"}
def expand(question):
    return question+" "+" ".join(v for k,v in ALIASES.items() if k in question)

def tokenize(s):
    words=re.findall(r"[a-z0-9]+",s.lower())
    return [w for w in words if w not in STOP]

@dataclass(frozen=True)
class Hit:
    policy: object
    score: float
    bm25: float
    semantic: float | None

class BM25:
    def __init__(self, texts):
        self.docs=[Counter(tokenize(t)) for t in texts]
        self.length=[sum(d.values()) for d in self.docs]
        self.avg=sum(self.length)/max(1,len(self.docs)) or 1
        df=Counter(w for d in self.docs for w in d)
        self.idf={w:math.log(1+(len(self.docs)-n+.5)/(n+.5)) for w,n in df.items()}
    def score(self,q):
        words=set(tokenize(q))
        return [sum(self.idf.get(w,0)*c.get(w,0)*2.5/(c.get(w,0)+1.5*(.25+.75*dl/self.avg)) for w in words) for c,dl in zip(self.docs,self.length)]

class SemanticIndex:
    def __init__(self, docs, model_name, encoder=None):
        import faiss
        if encoder is None:
            from sentence_transformers import SentenceTransformer
            encoder=SentenceTransformer(model_name,device="cpu")
        self.encoder=encoder
        vectors=np.asarray(encoder.encode(docs,normalize_embeddings=True), dtype=np.float32)
        self.index=faiss.IndexFlatIP(vectors.shape[1])
        self.index.add(vectors)
    def score(self,q):
        v=np.asarray(self.encoder.encode([q],normalize_embeddings=True),dtype=np.float32)
        vals,inds=self.index.search(v,self.index.ntotal)
        result=[-1.0]*self.index.ntotal
        for i,s in zip(inds[0],vals[0]):
            if i>=0: result[int(i)]=float(s)
        return result

class Retriever:
    def __init__(self, policies, semantic=False, model_name="sentence-transformers/all-MiniLM-L6-v2",encoder=None, cross_encoder=None):
        self.policies=list(policies)
        self.bm=BM25([p.search_text for p in self.policies])
        self.sem=SemanticIndex([p.search_text for p in self.policies],model_name,encoder) if semantic and self.policies else None
        self.cross_encoder=cross_encoder

    def retrieve(self,question,method="hybrid",k=3):
        if method not in {"lexical","semantic","hybrid","baseline"}:
            raise ValueError("Invalid retrieval method")
        q=expand(question)
        if not self.policies or not tokenize(q):return []
        bm=self.bm.score(q)
        sem=self.sem.score(q) if self.sem is not None and method in {"semantic","hybrid"} else [None]*len(bm)
        if method=="semantic" and self.sem is None:raise RuntimeError("Semantic model not loaded")
        # Reject weak hits before rank fusion; thresholds are demo heuristics.
        br=sorted((i for i,x in enumerate(bm) if x>=0.8),key=lambda i:-bm[i])
        sr=sorted((i for i,x in enumerate(sem) if x is not None and x>=.36),key=lambda i:-sem[i])
        if method=="baseline":
            words=set(tokenize(q))
            scores={i:len(words&set(tokenize(p.text))) for i,p in enumerate(self.policies)}
            scores={i:float(v) for i,v in scores.items() if v>0}
        elif method=="lexical" or (method=="hybrid" and self.sem is None):scores={i:bm[i] for i in br}
        elif method=="semantic":scores={i:sem[i] for i in sr}
        else:
            scores={}
            for ranks in (br,sr):
                for rank,i in enumerate(ranks,1):scores[i]=scores.get(i,0)+1/(20+rank)
        ranked=sorted(scores,key=lambda i:(-scores[i],self.policies[i].ref))
        if self.cross_encoder is not None and method=="hybrid" and len(ranked)>1:
            # Rerank only candidates admitted by one of the relevance guards.
            candidates=ranked[:min(12,len(ranked))]
            rerank=self.cross_encoder.predict([(q,self.policies[i].search_text) for i in candidates])
            ranked=[i for i,_ in sorted(zip(candidates,rerank),key=lambda pair:-float(pair[1]))]
        return [Hit(self.policies[i],float(scores[i]),float(bm[i]),sem[i]) for i in ranked[:k]]

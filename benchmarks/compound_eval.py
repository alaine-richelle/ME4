"""Compare base and compound retrieval on held-out ViDoRe text (no API calls)."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import re
import tempfile
from benchmarks.vidore_hr import index_corpus,page_id
from me4.documents import retrieve,retrieve_for_question


def evaluate(path,limit):
    data=json.loads(Path(path).read_text(encoding='utf-8'))
    ids={int(r['corpus_id']):page_id(r) for r in data['corpus']}
    qrels=defaultdict(dict)
    for row in data['qrels']:
        if int(row['corpus_id']) in ids:
            qrels[int(row['query_id'])][ids[int(row['corpus_id'])]]=float(row['score'])
    queries=sorted((q for q in data['queries'] if (q['language'] or '').strip().lower()=='english' and re.search(r'\s+and\s+(?=(?:who|what|when|where|why|how|which)\b)',q['query'],re.I) and any(v>0 for v in qrels.get(int(q['query_id']),{}).values())),key=lambda q:int(q['query_id']))[:limit]
    results={'base':[],'compound':[]}
    with tempfile.TemporaryDirectory(prefix='me4-compound-') as tmp:
        db,_,_=index_corpus(data['corpus'],Path(tmp))
        for q in queries:
            gold={p:v for p,v in qrels[int(q['query_id'])].items() if v>0}
            for name,fn in [('base',retrieve),('compound',retrieve_for_question)]:
                rows=fn(str(db),q['query'],limit=8)
                pages=list(dict.fromkeys(Path(x['file']).stem for x in rows))
                gains=[gold.get(p,0) for p in pages]
                dcg=lambda a:sum(v/math.log2(i+2) for i,v in enumerate(a))
                ndcg=dcg(gains)/dcg(sorted(gold.values(),reverse=True)[:8])
                recall=len(set(pages)&set(gold))/len(gold)
                results[name].append((ndcg,recall))
    summary={'dataset':data['dataset'],'queries':len(queries),'selection':'first eligible English questions containing and + question word; held-out from demo'}
    for name,rows in results.items():
        summary[name]={'ndcg_at_8':round(100*sum(x[0] for x in rows)/len(rows),2) if rows else None,'recall_at_8':round(100*sum(x[1] for x in rows)/len(rows),2) if rows else None}
    print(json.dumps(summary,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('dataset'); p.add_argument('--limit',type=int,default=20); a=p.parse_args()
    if a.limit<1: p.error('limit must be positive')
    evaluate(a.dataset,a.limit)

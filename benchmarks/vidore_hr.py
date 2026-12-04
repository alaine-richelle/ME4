"""Text-only ViDoRe V3 HR or Computer Science sample, not an official CRB run.

Datasets: vidore/vidore_v3_hr and vidore/vidore_v3_computer_science; CC BY 4.0; Loison et al., ViDoRe V3 (2026).
Downloads question and qrel Parquet and page Markdown, never page images.
"""
import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import io
import json
import math
from pathlib import Path
import re
import sqlite3
import tempfile
import time
from urllib.parse import urlencode
from urllib.request import urlopen
import zipfile

DATASETS={'hr':'vidore/vidore_v3_hr', 'cs':'vidore/vidore_v3_computer_science'}
SERVER='https://datasets-server.huggingface.co/'


def get_json(url):
    with urlopen(url, timeout=90) as response:
        return json.load(response)


def fetch(path, dataset=DATASETS['hr']):
    import pyarrow.parquet as pq
    meta=get_json('https://huggingface.co/api/datasets/'+dataset)
    files=get_json(SERVER+'parquet?'+urlencode({'dataset':dataset}))['parquet_files']
    tables={}
    for config,cols in [('queries',['query_id','query','language','answer']),('qrels',['query_id','corpus_id','score'])]:
        urls=[f['url'] for f in files if f['config']==config and f['split']=='test']
        if len(urls)!=1: raise ValueError('Unexpected dataset Parquet layout')
        with urlopen(urls[0], timeout=90) as response: raw=response.read()
        tables[config]=pq.read_table(io.BytesIO(raw), columns=cols).to_pylist()
    def rows(offset):
        params={'dataset':dataset,'config':'corpus','split':'test','offset':offset,'length':100}
        data=get_json(SERVER+'rows?'+urlencode(params))
        return data['num_rows_total'], [{k:r['row'][k] for k in ('corpus_id','doc_id','page_number_in_doc','markdown')} for r in data['rows']]
    total,first=rows(0)
    if len(first)!=100: raise ValueError('Unexpected first page of corpus')
    with ThreadPoolExecutor(max_workers=4) as pool:
        rest=list(pool.map(rows,range(100,total,100)))
    if any(n != total for n,_ in rest): raise ValueError('Corpus size changed during fetch')
    corpus=first+[r for _,group in rest for r in group]
    if len(corpus)!=total or len({x['corpus_id'] for x in corpus})!=total:
        raise ValueError('Unexpected corpus size or duplicate IDs')
    data={'dataset':dataset,'source_revision':meta.get('sha'), 'retrieved_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'corpus':corpus,**tables}
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
    print('Downloaded',len(corpus),'text pages,',len(tables['queries']),'queries and',len(tables['qrels']),'qrels; revision',meta.get('sha'))


def page_id(row):
    return re.sub(r'[^A-Za-z0-9._-]','_',f"{row['doc_id']}__p{row['page_number_in_doc']}")


def index_corpus(corpus, root):
    from me4.documents import ingest
    target=root/'combined.db'; n=0; empty=0
    with closing(sqlite3.connect(target)) as combined:
        combined.execute('CREATE TABLE chunks (id INTEGER PRIMARY KEY, file TEXT, location TEXT, text TEXT)')
        for start in range(0,len(corpus),400):
            archive=root/'batch.zip'; index=root/'batch.db'
            batch=corpus[start:start+400]
            with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
                for row in batch: z.writestr(page_id(row)+'.md',row.get('markdown') or '')
            report=ingest(str(archive),str(index))
            empty+=sum('no extractable text' in item['status'] for item in report)
            with closing(sqlite3.connect(index)) as source:
                records=source.execute('SELECT file,location,text FROM chunks').fetchall()
            combined.executemany('INSERT INTO chunks(file,location,text) VALUES (?,?,?)',records)
            n+=len(records)
        combined.commit()
    return target,n,empty


def metrics(ranked, gold):
    relevant={str(k):float(v) for k,v in gold.items() if v>0}
    if not relevant: return None
    ranked=list(dict.fromkeys(ranked))
    scores=[relevant.get(p,0) for p in ranked[:10]]
    dcg=lambda a:sum(v/math.log2(i+2) for i,v in enumerate(a))
    ideal=dcg(sorted(relevant.values(),reverse=True)[:10])
    return dcg(scores)/ideal,len(set(ranked[:10]) & set(relevant))/len(relevant)


def run(path,count,answers,review_output=None):
    from me4.documents import retrieve
    data=json.loads(Path(path).read_text(encoding='utf-8'))
    corpus=data['corpus']; ids={int(r['corpus_id']):page_id(r) for r in corpus}
    if len(set(ids.values())) != len(corpus): raise ValueError('Page ID collision')
    qrels={}
    for r in data['qrels']:
        if int(r['corpus_id']) in ids:
            qrels.setdefault(int(r['query_id']),{})[ids[int(r['corpus_id'])]]=float(r['score'])
    queries=sorted((q for q in data['queries'] if (q['language'] or '').strip().lower()=='english' and any(v>0 for v in qrels.get(int(q['query_id']),{}).values())), key=lambda q:int(q['query_id']))[:count]
    if len(queries)<count: raise ValueError('Not enough English questions with relevance labels')
    with tempfile.TemporaryDirectory(prefix='me4-vidore-') as tmp:
        started=time.monotonic(); db,n,empty=index_corpus(corpus,Path(tmp)); ingestion=time.monotonic()-started
        measures=[]
        for q in queries:
            # Fetch enough chunks to return the first 10 unique page IDs.
            results=retrieve(str(db),q['query'],limit=n)
            ranked=list(dict.fromkeys(Path(row['file']).stem for row in results))[:10]
            measures.append(metrics(ranked,qrels[int(q['query_id'])]))
        summary={'dataset':data['dataset'],'source_revision':data['source_revision'],'source_retrieved_utc':data['retrieved_utc'], 'pages':len(corpus),'empty_pages':empty,'chunks':n,'questions':len(queries),'selection':'first English query IDs with positive relevance labels','ndcg_at_10':round(sum(x[0] for x in measures)/len(measures)*100,2),'recall_at_10':round(sum(x[1] for x in measures)/len(measures)*100,2),'index_seconds':round(ingestion,2),'mode':'text-only non-official; 400-page ZIP batches merged'}
        if answers:
            from me4.agent import answer_question
            async def evaluate():
                rows=[]
                for q in queries[:answers]:
                    try:
                        answer,cites=await answer_question(q['query'],str(db))
                    except Exception as exc:
                        rows.append({'query_id':q['query_id'], 'reference_contained':False, 'citations':0, 'question':q['query'], 'reference':q.get('answer') or '', 'answer':'', 'sources':[], 'error':type(exc).__name__})
                        continue
                    norm=lambda s:' '.join(re.findall(r'\w+',str(s).casefold()))
                    ref=norm(q.get('answer') or '')
                    rows.append({'query_id':q['query_id'],'reference_contained': bool(ref and ref in norm(answer)), 'citations':len(cites), 'question':q['query'], 'reference':q.get('answer') or '', 'answer':answer, 'sources':cites})
                return rows
            rows=asyncio.run(evaluate())
            summary['answer_diagnostic']=[{k:r[k] for k in ('query_id','reference_contained','citations')} for r in rows]
            summary['answer_note']='Reference substring presence only; not judged accuracy; false negatives and unsupported correct-looking answers possible.'
            if review_output:
                Path(review_output).write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(summary,indent=2))


def main():
    ap=argparse.ArgumentParser(); sub=ap.add_subparsers(dest='cmd',required=True)
    f=sub.add_parser('fetch'); f.add_argument('output'); f.add_argument('--dataset',choices=DATASETS,default='hr')
    r=sub.add_parser('run'); r.add_argument('input'); r.add_argument('--questions',type=int,default=20); r.add_argument('--answers',type=int,default=0); r.add_argument('--review-output',help='optional file containing questions, references and answers')
    args=ap.parse_args()
    if args.cmd=='fetch': fetch(args.output, DATASETS[args.dataset])
    else:
        if not 1<=args.questions<=2000 or not 0<=args.answers<=args.questions: ap.error('Invalid sample sizes')
        run(args.input,args.questions,args.answers,args.review_output)
if __name__=='__main__': main()

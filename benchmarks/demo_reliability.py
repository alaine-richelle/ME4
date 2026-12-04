"""Run a bounded, explicitly requested evaluation of the supplied demo documents.

Answers are written only to the caller's chosen local file. Never include API keys.
"""
import argparse
import asyncio
import json
import os
from pathlib import Path
from me4.agent import answer_question
from me4.documents import ingest, retrieve

CASES = [
 ('org', 'Who is the chancellor of the University of Applied Intelligence?'),
 ('curriculum', 'How many total units and internship hours are required in the BS Applied Intelligence curriculum?'),
 ('conflict', 'Who manages 7-Eleven San Juan Corner PHB-5524 in the branch directory, and what manager is listed in its inventory workbook?'),
 ('inventory', 'What is the unit price of Coca-Cola Can 330ml in the 7-Eleven inventory?'),
 ('overlap', 'How many products are shared with 7-Eleven in the Mighty Mart workbook?'),
 ('cross_document', 'Who is the University of Applied Intelligence chancellor, and how many internship hours does the BS Applied Intelligence curriculum require?'),
 ('unanswerable', 'What is the spacecraft registration number for the university?'),
]

MARKERS = {
 'org': ['Amara V. Reyes'],
 'curriculum': ['152', '240'],
 'conflict': ['Glenn Borja', 'Maria Santos'],
 'inventory': ['Coca-Cola Can 330ml', '45.43'],
 'overlap': ['1116'],
 'cross_document': ['Amara V. Reyes', '240'],
}

async def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('archive'); parser.add_argument('database'); parser.add_argument('output')
    parser.add_argument('--offline',action='store_true',help='inspect retrieval only; no model calls')
    args=parser.parse_args()
    if Path(args.database).exists() or Path(args.output).exists():
        parser.error('Use new temporary database and output paths to avoid replacing existing data')
    report=ingest(args.archive,args.database)
    rows=[]
    for label,question in CASES:
        evidence=retrieve(args.database,question)
        if args.offline:
            text='\n'.join(x['text'] for x in evidence).casefold()
            found={marker:marker.casefold() in text for marker in MARKERS.get(label,[])}
            rows.append({'case':label,'markers_found':found,'retrieved':[{'file':x['file'],'location':x['location']} for x in evidence]})
            print(label+':',sum(found.values()),'of',len(found),'expected evidence markers retrieved',flush=True)
            continue
        try:
            answer,citations=await answer_question(question,args.database)
            rows.append({'case':label,'question':question,'answer':answer,'citations':citations,
                         'retrieved':[{'file':x['file'],'location':x['location']} for x in evidence]})
            print(label+': returned',len(citations),'citations',flush=True)
        except Exception as exc:
            rows.append({'case':label,'error':type(exc).__name__})
            print(label+': failed with',type(exc).__name__,flush=True)
    with open(args.output,'x',encoding='utf-8') as f:
        json.dump({'ingestion':report,'cases':rows},f,ensure_ascii=False,indent=2)
if __name__=='__main__': asyncio.run(main())

"""Evaluate simple compound-retrieval mixtures with a fixed development/test split."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import re
import tempfile

from benchmarks.vidore_hr import index_corpus, page_id
from me4.documents import retrieve


def mix(base, clauses, base_slots, limit=8):
    result = []
    seen = set()
    def add(item):
        if item['id'] not in seen and len(result) < limit:
            result.append(item); seen.add(item['id'])
    for item in base[:base_slots]:
        add(item)
    for depth in range(limit):
        for group in clauses:
            if depth < len(group): add(group[depth])
    for item in base:
        add(item)
    return result


def score(rows, gold):
    pages = list(dict.fromkeys(Path(x['file']).stem for x in rows))
    gain = lambda values: sum(value / math.log2(i + 2) for i, value in enumerate(values))
    return (gain([gold.get(p, 0) for p in pages]) / gain(sorted(gold.values(), reverse=True)[:8]),
            len(set(pages) & set(gold)) / len(gold))


def collect(path):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    ids = {int(row['corpus_id']): page_id(row) for row in data['corpus']}
    qrels = defaultdict(dict)
    for row in data['qrels']:
        if int(row['corpus_id']) in ids:
            qrels[int(row['query_id'])][ids[int(row['corpus_id'])]] = float(row['score'])
    pattern = r'\s+and\s+(?=(?:who|what|when|where|why|how|which)\b)'
    queries = sorted((q for q in data['queries'] if (q['language'] or '').strip().lower() == 'english'
                      and re.search(pattern, q['query'], re.I)
                      and any(v > 0 for v in qrels.get(int(q['query_id']), {}).values())),
                     key=lambda q: int(q['query_id']))[:20]
    records = []
    with tempfile.TemporaryDirectory(prefix='me4-mixture-') as tmp:
        db, _, _ = index_corpus(data['corpus'], Path(tmp))
        for i, query in enumerate(queries):
            question = query['query']
            parts = [p.strip(' ,;?') for p in re.split(pattern, question, flags=re.I)]
            gold = {page: value for page, value in qrels[int(query['query_id'])].items() if value > 0}
            base = retrieve(str(db), question, limit=8)
            clauses = [retrieve(str(db), part, limit=8) for part in parts] if 2 <= len(parts) <= 4 else []
            records.append({'split': 'development' if i % 2 == 0 else 'test',
                            'scores': {k: score(mix(base, clauses, k), gold) for k in (0, 4, 6, 7, 8)}})
    return data['dataset'], records


def mean(rows, k):
    return {'queries': len(rows), 'ndcg_at_8': round(100 * sum(r['scores'][k][0] for r in rows) / len(rows), 2),
            'recall_at_8': round(100 * sum(r['scores'][k][1] for r in rows) / len(rows), 2)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('datasets', nargs='+')
    args = parser.parse_args()
    sets = [collect(path) for path in args.datasets]
    development = [row for _, records in sets for row in records if row['split'] == 'development']
    if not development or any(not any(row['split'] == 'test' for row in records) for _, records in sets):
        parser.error('each dataset needs eligible development and test questions')
    # Optimize development nDCG; prefer the baseline if candidates tie.
    best = max((0, 4, 6, 7, 8), key=lambda k: (mean(development, k)['ndcg_at_8'], k))
    output = {'selection': 'alternating sorted eligible questions; choose mixture by pooled development nDCG',
              'chosen_baseline_slots': best, 'development': {str(k): mean(development, k) for k in (0, 4, 6, 7, 8)},
              'test': {name: {'baseline': mean([r for r in rows if r['split'] == 'test'], 8),
                              'chosen': mean([r for r in rows if r['split'] == 'test'], best)} for name, rows in sets}}
    print(json.dumps(output, indent=2))


if __name__ == '__main__':
    main()

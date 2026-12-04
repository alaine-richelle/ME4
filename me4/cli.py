import argparse
import asyncio
import json
import logging
import os
import statistics
import sys
from pathlib import Path
from .documents import ingest
from .errors import user_error


def main():
    parser = argparse.ArgumentParser(description='ME4 document-grounded voice agent')
    parser.add_argument('--database', default=os.getenv('ME4_DATABASE', 'data/index.db'))
    sub = parser.add_subparsers(dest='command', required=True)
    ing = sub.add_parser('ingest', help='Replace index with a ZIP archive')
    ing.add_argument('archive')
    ask = sub.add_parser('ask', help='Ask a text question')
    ask.add_argument('question')
    sub.add_parser('devices', help='List sound devices')
    sub.add_parser('voice', help='Start continuous voice session')
    sheet = sub.add_parser('sheet', help='Read-only spreadsheet lookup or aggregate')
    sheet.add_argument('archive'); sheet.add_argument('file'); sheet.add_argument('sheet'); sheet.add_argument('column')
    sheet.add_argument('--operation', choices=('lookup','count','sum'), default='lookup')
    sheet.add_argument('--match-column'); sheet.add_argument('--match-value')
    upload = sub.add_parser('github-upload', help='Preview or explicitly create one reviewed text file on GitHub')
    upload.add_argument('action', choices=('preview', 'upload'))
    upload.add_argument('--source', required=True, help='Local text file, or ZIP when --member is used')
    upload.add_argument('--member', help='Explicit text member inside the ZIP')
    upload.add_argument('--repository', required=True, help='Exact OWNER/REPOSITORY')
    upload.add_argument('--destination', required=True, help='New repository-relative text path')
    upload.add_argument('--branch', required=True, help='Exact destination branch')
    upload.add_argument('--show', action='store_true', help='Display selected content during preview')
    upload.add_argument('--confirm', help='Confirmation digest produced by preview')
    upload.add_argument('--confirm-disclosure', action='store_true', help='Confirm that disclosure to the selected repository is authorized')
    bench = sub.add_parser('benchmark', help='Summarize JSONL timing events')
    bench.add_argument('events')
    args = parser.parse_args()
    level = os.getenv('ME4_LOG_LEVEL', 'INFO').upper()
    if level not in ('DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'):
        parser.error('ME4_LOG_LEVEL must be DEBUG, INFO, WARNING, ERROR or CRITICAL')
    logging.basicConfig(level=level, format='%(levelname)s %(name)s: %(message)s')
    try:
        if args.command == 'ingest':
            print(json.dumps(ingest(args.archive, args.database), indent=2, ensure_ascii=False))
        elif args.command == 'devices':
            import sounddevice as sd
            print(sd.query_devices())
        elif args.command == 'sheet':
            from .sheets import query_sheet
            result = query_sheet(args.archive,args.file,args.sheet,args.operation,args.column,args.match_column,args.match_value)
            print(json.dumps(result, indent=2, default=str, ensure_ascii=False))
        elif args.command == 'github-upload':
            from .github_upload import review, upload as create_github_file, UploadValidationError, UploadFailure
            try:
                reviewed, content = review(args.source, args.member, args.repository, args.destination, args.branch)
                if args.action == 'preview':
                    if args.show:
                        # JSON escaping prevents terminal control sequences in untrusted files.
                        print(json.dumps(content.decode('utf-8'), ensure_ascii=True))
                    print(json.dumps(reviewed, indent=2))
                    print('Review the exact content and repository visibility before using the confirmation digest.')
                else:
                    if args.show or not args.confirm_disclosure:
                        raise UploadValidationError('Upload requires --confirm-disclosure; --show is only for preview')
                    print(create_github_file(reviewed, content, args.confirm, os.getenv('GITHUB_TOKEN')))
            except (UploadValidationError, UploadFailure) as exc:
                print(str(exc), file=sys.stderr)
                sys.exit(1)
        elif args.command == 'voice':
            from .voice import run
            asyncio.run(run(args.database))
        elif args.command == 'ask':
            from .agent import answer_question
            answer, citations = asyncio.run(answer_question(args.question, args.database))
            print(answer, *citations, sep='\n')
        else:
            summarize(args.events)
    except KeyboardInterrupt:
        print('\nStopped.', file=sys.stderr)
    except Exception as exc:
        logging.error('%s', user_error(exc))
        sys.exit(1)


def benchmark_report(events):
    """Summarize software events, keeping independently numbered sessions apart."""
    turns = {}
    starts = {}
    interruptions = []
    playback_interruptions = []
    legacy = False
    for e in events:
        session = e.get('session')
        if session is None:
            legacy = True
            session = 'legacy'
        if e['event'] == 'speech_start': starts[session] = e['monotonic_ns']
        elif e['event'] == 'interruption_stopped' and session in starts:
            elapsed = (e['monotonic_ns']-starts.pop(session))/1e6
            if elapsed >= 0:
                interruptions.append(elapsed)
                if e.get('during_playback') is True:
                    playback_interruptions.append(elapsed)
        if 'turn' in e:
            turns.setdefault((session, e['turn']), {})[e['event']] = e['monotonic_ns']
    def delta(a,b):
        return [(t[b]-t[a])/1e6 for t in turns.values() if a in t and b in t and t[b]>=t[a]]
    def stats(values):
        values.sort()
        return {'n': len(values), 'mean_ms': round(statistics.mean(values), 1), 'median_ms': round(statistics.median(values), 1), 'p95_ms': round(values[max(0, __import__('math').ceil(.95*len(values))-1)], 1)} if values else {'n': 0}
    result = {name: stats(values) for name, values in {'speech_end_to_playback': delta('speech_end','playback_start'), 'asr': delta('asr_start','asr_end'), 'model': delta('model_start','model_end'), 'model_time_to_first_text': delta('model_request_start','model_first_text'), 'tts': delta('tts_start','tts_end'), 'speech_detection_to_stop': interruptions, 'speech_detection_to_stop_during_playback': playback_interruptions}.items()}
    if legacy:
        result['warning'] = 'Legacy events lack session IDs; summarize one original run per file.'
    return result


def summarize(path):
    events = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
    print(json.dumps(benchmark_report(events), indent=2))

if __name__ == '__main__': main()

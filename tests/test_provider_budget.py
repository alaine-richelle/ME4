import concurrent.futures
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from me4.provider_budget import reserve_request, budget_exhausted, ProviderBudgetExceeded


class ProviderBudgetTests(unittest.TestCase):
    def test_cross_thread_counter_never_exceeds_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'counter'; path.write_text('0'); path.chmod(0o600)
            env = {'ME4_PROVIDER_BUDGET_FILE':str(path), 'ME4_PROVIDER_REQUEST_LIMIT':'5'}
            def attempt(_):
                try: reserve_request(); return True
                except ProviderBudgetExceeded: return False
            with patch.dict(os.environ, env, clear=True):
                with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
                    results = list(pool.map(attempt, range(30)))
                self.assertTrue(budget_exhausted())
            self.assertEqual(sum(results), 5)
            self.assertEqual(path.read_text(), '5')

    def test_missing_unsafe_or_invalid_counter_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'counter'; path.write_text('0'); path.chmod(0o644)
            configs = [ {'ME4_PROVIDER_REQUEST_LIMIT':'5'},
                        {'ME4_PROVIDER_BUDGET_FILE':str(path),'ME4_PROVIDER_REQUEST_LIMIT':'5'},
                        {'ME4_PROVIDER_BUDGET_FILE':str(path),'ME4_PROVIDER_REQUEST_LIMIT':'bad'} ]
            for env in configs:
                with self.subTest(env=env), patch.dict(os.environ, env, clear=True):
                    with self.assertRaises(ProviderBudgetExceeded): reserve_request()
                    self.assertTrue(budget_exhausted())

class HTTPBudgetTests(unittest.IsolatedAsyncioTestCase):
    async def test_actual_http_attempts_are_blocked_at_five(self):
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from me4.provider_budget import make_client
        seen = []
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(True)
                body=b'{"object":"list","data":[]}'
                self.send_response(200); self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
            def log_message(self, *args): pass
        server=ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread=threading.Thread(target=server.serve_forever, daemon=True);thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/'counter';path.write_text('0');path.chmod(0o600)
                env={'OPENAI_API_KEY':'test-placeholder','OPENAI_BASE_URL':f'http://127.0.0.1:{server.server_port}/v1',
                     'ME4_PROVIDER_BUDGET_FILE':str(path),'ME4_PROVIDER_REQUEST_LIMIT':'5'}
                with patch.dict(os.environ,env,clear=True):
                    client=make_client(5)
                    try:
                        for _ in range(5): await client.models.list()
                        with self.assertRaises(Exception): await client.models.list()
                        self.assertEqual(path.read_text(),'5')
                        self.assertEqual(len(seen),5)
                    finally: await client.close()
        finally:
            server.shutdown();server.server_close();thread.join()

class ProcessBudgetTests(unittest.TestCase):
    def test_multiple_processes_share_one_counter(self):
        import subprocess,sys
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'counter';path.write_text('0');path.chmod(0o600)
            env=dict(os.environ,ME4_PROVIDER_BUDGET_FILE=str(path),ME4_PROVIDER_REQUEST_LIMIT='5')
            command=[sys.executable,'-c','from me4.provider_budget import reserve_request; reserve_request()']
            children=[subprocess.Popen(command,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) for _ in range(10)]
            codes=[p.wait(timeout=20) for p in children]
            self.assertEqual(codes.count(0),5)
            self.assertEqual(path.read_text(),'5')

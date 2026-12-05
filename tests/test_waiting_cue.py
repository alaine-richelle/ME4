import asyncio
import os
import unittest
from unittest.mock import patch
from me4.voice import await_with_waiting_cue, waiting_cue_settings


class WaitingCueTests(unittest.IsolatedAsyncioTestCase):
    def test_configuration_bounds(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(waiting_cue_settings(), (False, 2.0, 'Please wait patiently, my friend.'))
        for env in ({'ME4_WAIT_CUE':'bad'}, {'ME4_WAIT_CUE_DELAY':'nan'},
                    {'ME4_WAIT_CUE_DELAY':'-0.1'}, {'ME4_WAIT_CUE_TEXT':'\n'}):
            with self.subTest(env=env), patch.dict(os.environ, env, clear=True):
                with self.assertRaises(ValueError): waiting_cue_settings()

    async def test_fast_answer_never_plays_cue(self):
        played = []
        async def answer(): return 'answer'
        async def cue(): played.append(True)
        self.assertEqual(await await_with_waiting_cue(answer(), cue, 0.05), 'answer')
        self.assertEqual(played, [])

    async def test_answer_cancels_and_drains_cue(self):
        started = asyncio.Event(); stopped = asyncio.Event()
        async def answer(): await started.wait(); return 'answer'
        async def cue():
            started.set()
            try: await asyncio.Event().wait()
            finally: stopped.set()
        self.assertEqual(await await_with_waiting_cue(answer(), cue, 0), 'answer')
        self.assertTrue(stopped.is_set())

    async def test_turn_cancellation_stops_answer_and_cue(self):
        started = asyncio.Event(); stopped = []
        async def answer():
            try: await asyncio.Event().wait()
            finally: stopped.append('answer')
        async def cue():
            started.set()
            try: await asyncio.Event().wait()
            finally: stopped.append('cue')
        task = asyncio.create_task(await_with_waiting_cue(answer(), cue, 0))
        await started.wait(); task.cancel()
        with self.assertRaises(asyncio.CancelledError): await task
        self.assertCountEqual(stopped, ['answer', 'cue'])

    async def test_failed_cue_does_not_hide_answer(self):
        async def answer(): await asyncio.sleep(0.02); return 'answer'
        async def cue(): raise RuntimeError('synthetic')
        self.assertEqual(await await_with_waiting_cue(answer(), cue, 0), 'answer')

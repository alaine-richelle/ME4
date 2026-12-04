"""Exercise the real stdio MCP handshake without contacting a provider."""
import asyncio
from contextlib import AsyncExitStack
import importlib.util
import os
import sys
import unittest

@unittest.skipUnless(importlib.util.find_spec('mcp') and importlib.util.find_spec('openai'), 'MCP and OpenAI packages required')
class MCPTests(unittest.TestCase):
    def test_speech_servers_advertise_tools(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        async def check():
            async with AsyncExitStack() as stack:
                for kind, expected in [('asr','transcribe'), ('tts','synthesize')]:
                    env = dict(os.environ, OPENAI_API_KEY='test-placeholder')
                    reader, writer = await stack.enter_async_context(stdio_client(StdioServerParameters(command=sys.executable, args=['-m','me4.speech_server',kind], env=env)))
                    session = await stack.enter_async_context(ClientSession(reader, writer))
                    await session.initialize()
                    advertised = [tool.name for tool in (await session.list_tools()).tools]
                    self.assertIn(expected, advertised)
                    if kind == 'asr':
                        self.assertTrue({'stream_open', 'stream_append', 'stream_finish', 'stream_cancel'}.issubset(advertised))
        asyncio.run(check())

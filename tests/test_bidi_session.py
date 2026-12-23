"""The browser connection, against a fake Firefox that speaks BiDi over a real websocket."""

import asyncio
import json
import os
import sys
import unittest

import websockets
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from appsmith_mcp import bidi, server


class FakeFirefox:
    """One session at a time, like the real one; `tabs` maps context id -> URL."""

    def __init__(self, tabs):
        self.tabs, self.session, self.commands = tabs, None, []

    async def __aenter__(self):
        self._server = await websockets.serve(self._talk, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]
        self.url = f"ws://127.0.0.1:{self.port}/session"
        return self

    async def __aexit__(self, *_):
        self._server.close()
        await self._server.wait_closed()

    async def _talk(self, ws):
        async for raw in ws:
            msg = json.loads(raw)
            method = msg["method"]
            self.commands.append(method)
            error = result = None
            if method == "session.new":
                if self.session:
                    error = "session not created"
                self.session, result = True, {"sessionId": "s1"}
            elif method == "session.end":
                self.session, result = None, {}
            elif method == "browsingContext.getTree":
                result = {"contexts": [{"context": c, "url": u} for c, u in self.tabs.items()]}
            elif method == "script.evaluate":
                result = {"type": "success", "result": {"type": "boolean", "value": True}}
            await ws.send(json.dumps({"id": msg["id"], "type": "error", "error": error, "message": error} if error
                                     else {"id": msg["id"], "type": "success", "result": result}))


TABS = {"blank": "about:blank", "editor": "http://appsmith/app/x/page1-p1/edit"}


class BiDiSessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_the_session_ends_when_the_mcp_client_disconnects(self):
        async with FakeFirefox(dict(TABS)) as firefox:
            env = {**os.environ, "APPSMITH_BIDI_PORT": str(firefox.port), "PYTHONPATH": os.pathsep.join(sys.path)}
            params = StdioServerParameters(command=sys.executable, args=["-m", "appsmith_mcp.server"], env=env)
            async with stdio_client(params) as streams, ClientSession(*streams) as session:
                await session.initialize()
                result = await session.call_tool("get_url", {})
                self.assertIn("page1-p1", result.content[0].text)
                self.assertTrue(firefox.session)
            for _ in range(40):
                if not firefox.session:
                    break
                await asyncio.sleep(0.1)
            self.assertIn("session.end", firefox.commands)

    async def test_a_terminated_process_ends_the_session_and_exits(self):
        # The signal is raised inside the process: Windows cannot send one from outside. stdin stays
        # open, as when a client only sends the signal.
        code = ("import signal, threading, time\n"
                "from appsmith_mcp import server\n"
                "def stop():\n"
                "    while server.client.context_id is None: time.sleep(0.05)\n"
                "    signal.raise_signal(signal.SIGTERM)\n"
                "threading.Thread(target=stop, daemon=True).start()\n"
                "server.main()\n")
        hello = {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}
        messages = [{"id": 1, "method": "initialize", "params": hello}, {"method": "notifications/initialized"},
                    {"id": 2, "method": "tools/call", "params": {"name": "get_url", "arguments": {}}}]
        async with FakeFirefox(dict(TABS)) as firefox:
            env = {**os.environ, "APPSMITH_BIDI_PORT": str(firefox.port), "PYTHONPATH": os.pathsep.join(sys.path)}
            pipe = asyncio.subprocess.PIPE
            process = await asyncio.create_subprocess_exec(sys.executable, "-c", code, env=env, stdin=pipe, stdout=pipe, stderr=pipe)
            try:
                for message in messages:
                    process.stdin.write(json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n")
                await asyncio.wait_for(process.wait(), 15)
            finally:
                if process.returncode is None:
                    process.kill()
            self.assertIn("session.end", firefox.commands)

    async def test_a_long_batch_gets_more_time(self):
        self.assertEqual(server._batch_timeout(None, 10000), 60)
        self.assertEqual(server._batch_timeout([1] * 12, 10000), 180)


class RemoteValueTests(unittest.TestCase):
    def test_an_object_met_again_is_not_empty(self):
        # Firefox sends a repeated object only once; later ones carry just its `internalId`.
        names = {"type": "array", "internalId": "i1", "value": [{"type": "string", "value": "a"}]}
        value = {"type": "array", "value": [
            {"type": "object", "value": [["names", names]]},
            {"type": "object", "value": [["names", {"type": "array", "internalId": "i1"}]]}]}
        out = bidi.BiDiClient._unwrap_remote_value(value)
        self.assertEqual(out, [{"names": ["a"]}, {"names": ["a"]}])
        out[0]["names"].append("b")
        self.assertEqual(out[1]["names"], ["a"], "each result must be independent")

    def test_an_object_inside_itself_ends(self):
        loop = {"type": "object", "internalId": "i1", "value": [["me", {"type": "object", "internalId": "i1"}]]}
        self.assertEqual(bidi.BiDiClient._unwrap_remote_value(loop), {"me": None})


if __name__ == "__main__":
    unittest.main()

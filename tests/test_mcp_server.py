"""MCP server dispatch tests. No stdio plumbing: dispatch() is tested directly."""
import json
import unittest

from helpers import fresh_runtime  # noqa: E402


class TestMCPServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rt = fresh_runtime()

    @classmethod
    def tearDownClass(cls):
        cls.rt.close()

    def _dispatch(self, request):
        from cxagent.mcp.server import dispatch

        return dispatch(self.rt, request)

    def test_initialize_returns_server_info(self):
        resp = self._dispatch({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                "params": {"protocolVersion": "2025-06-18", "capabilities": {}}})
        self.assertEqual(resp["id"], 1)
        self.assertEqual(resp["result"]["serverInfo"]["name"], "cx-agent-os")
        self.assertIn("tools", resp["result"]["capabilities"])

    def test_initialized_notification_has_no_response(self):
        resp = self._dispatch({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertIsNone(resp)

    def test_ping(self):
        resp = self._dispatch({"jsonrpc": "2.0", "id": 2, "method": "ping"})
        self.assertEqual(resp["result"], {})

    def test_tools_list_includes_known_tool_with_schema(self):
        resp = self._dispatch({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
        tools = {t["name"]: t for t in resp["result"]["tools"]}
        self.assertIn("list_accounts", tools)
        self.assertIn("inputSchema", tools["list_accounts"])
        self.assertTrue(tools["list_accounts"]["description"])

    def test_tools_call_allowed_read_tool_succeeds(self):
        resp = self._dispatch({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                                "params": {"name": "list_accounts", "arguments": {}}})
        result = resp["result"]
        self.assertFalse(result["isError"])
        data = json.loads(result["content"][0]["text"])
        self.assertIsInstance(data["accounts"], list)
        self.assertGreater(data["count"], 0)

    def test_tools_call_governed_action_is_denied_not_silently_run(self):
        # external_communication requires level 'operator'; the sample tenant runs at
        # the default 'copilot' level, so this must be denied before the handler runs.
        resp = self._dispatch({"jsonrpc": "2.0", "id": 5, "method": "tools/call",
                                "params": {"name": "send_email", "arguments": {"draft_id": "does-not-exist"}}})
        result = resp["result"]
        self.assertTrue(result["isError"])
        self.assertIn("level", result["content"][0]["text"])

    def test_tools_call_unknown_tool(self):
        resp = self._dispatch({"jsonrpc": "2.0", "id": 6, "method": "tools/call",
                                "params": {"name": "not_a_real_tool", "arguments": {}}})
        result = resp["result"]
        self.assertTrue(result["isError"])
        self.assertIn("not_a_real_tool", result["content"][0]["text"])

    def test_unknown_method_returns_json_rpc_error(self):
        resp = self._dispatch({"jsonrpc": "2.0", "id": 7, "method": "not/a/method"})
        self.assertEqual(resp["error"]["code"], -32601)

    def test_request_without_method_is_invalid(self):
        resp = self._dispatch({"jsonrpc": "2.0", "id": 8})
        self.assertEqual(resp["error"]["code"], -32600)

    def test_non_dict_request_is_invalid(self):
        resp = self._dispatch(["not", "a", "request"])
        self.assertEqual(resp["error"]["code"], -32600)


if __name__ == "__main__":
    unittest.main()

import ast
import http.client
import json
import sys
import threading
import unittest

from app import demo, experiment
from app.config import ROOT
from app.gateway import with_settings
from app.server import make_server
from app.workload import generate
from tests.helpers import CFG, make


class Demo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = demo.build(CFG)

    def test_saved_output_is_reproduced(self):
        self.assertEqual(demo.differences(self.files, ROOT / "demo" / "output"), [])

    def test_two_runs_are_identical(self):
        self.assertEqual(self.files, demo.build(CFG))

    def test_experiment_variants_deny_the_same_requests(self):
        requests = generate()
        denied = set()
        for _, change in experiment.ROUTING:
            out = experiment.replay(with_settings(CFG, **change), requests)
            self.assertFalse({r.reason for r in out} & {"rate_limited", "budget_exceeded"})
            denied.add(tuple(i for i, r in enumerate(out) if r.status == "denied"))
        self.assertEqual(len(denied), 1)

    def test_only_standard_library_is_imported(self):
        for path in (ROOT / "app").glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text("utf-8"))):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else (
                    [node.module] if isinstance(node, ast.ImportFrom) and node.level == 0 else [])
                for name in names:
                    self.assertIn(name.split(".")[0], sys.stdlib_module_names, path.name)


class Server(unittest.TestCase):
    def setUp(self):
        self.server = make_server(make()[0], 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def call(self, method, path, body=None, key="demo-retail"):
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        raw = body if isinstance(body, (bytes, type(None))) else json.dumps(body)
        c.request(method, path, raw, {"Authorization": f"Bearer {key}"})
        r = c.getresponse()
        text = r.read().decode()
        c.close()
        return r.status, text

    def test_chat_auth_and_operations(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        body = {"messages": [{"role": "user", "content": "Classify: late parcel"}],
                "metadata": {"task": "classify", "tenant": "eu-claims"}}
        status, text = self.call("POST", "/v1/chat/completions", body)
        self.assertEqual((status, json.loads(text)["gateway"]["region"]), (200, "us"))   # body cannot set tenant
        self.assertEqual(self.call("POST", "/v1/chat/completions", body, key="wrong")[0], 401)
        self.assertEqual(self.call("GET", "/metrics", key="wrong")[0], 401)
        self.assertIn("gateway_requests_total", self.call("GET", "/metrics")[1])
        self.assertTrue(json.loads(self.call("GET", "/audit/verify")[1])["chain_intact"])
        self.assertEqual(self.call("GET", "/healthz", key="")[0], 200)

    def test_bad_bodies(self):
        for body in (b"{", b"[]", b"[" * 200_000, rb'{"messages": [{"content": "\ud800"}]}', {"messages": "x"}, {"messages": [{"content": 5}]},
                     {"messages": [{"content": "x"}], "max_tokens": "9"},
                     {"messages": [{"content": "x"}], "metadata": {"task": ["a"]}}):
            self.assertEqual(self.call("POST", "/v1/chat/completions", body)[0], 400, body)
        self.assertEqual(self.call("POST", "/v1/chat/completions", {"messages": []})[0], 400)


if __name__ == "__main__":
    unittest.main()

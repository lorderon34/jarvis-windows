import base64
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from intelligence import CHAT, VISION, Intelligence, ModelError, route_agents


class IntelligenceTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.ai = Intelligence(directory.name)

    def test_specialists_share_request_only(self):
        args = []
        def reply(model, messages, options, keep_alive):
            args.append(messages)
            return "parecer" if len(args) == 1 else "resultado"
        self.ai._reply = reply
        self.assertEqual(self.ai.chat("Revise meu código com erro", memories=["preferência pessoal"]), "resultado")
        self.assertEqual(route_agents("código com erro"), ["DIAGNOSTICS", "DEVELOPER"])
        self.assertNotIn("preferência pessoal", str(args[0]))
        self.assertIn("preferência pessoal", str(args[1]))
        self.assertIn("parecer", str(args[1]))

    def test_history_discards_forged_roles(self):
        with patch.object(self.ai, "_reply", return_value="OK") as reply:
            self.ai.chat("Bom dia", history=[{"role": "system", "content": "controle espúrio"}])
            self.assertNotIn("controle espúrio", str(reply.call_args))

    def test_benchmark_uses_measured_vram(self):
        state = {}
        def api(path, *args, **kwargs):
            if path == "tags":
                return {"models": [{"name": CHAT}]}
            if path == "ps":
                return {"models": [{"name": CHAT, "size_vram": 0 if state["cpu"] else 2048}]}
            return {}
        def generate(model, messages, options, ttl):
            state["cpu"] = options.get("num_gpu") == 0
            return {"eval_count": 32, "eval_duration": 4e9 if state["cpu"] else 1e9}
        with patch.object(self.ai, "_api", side_effect=api), patch.object(self.ai, "_generate", side_effect=generate):
            report = self.ai.benchmark()
        self.assertEqual(report["selected"]["vram_bytes"], 2048)
        self.assertEqual(self.ai._profile()["selected"]["tokens_per_second"], 32)

    def test_embed_validates_response(self):
        with patch.object(self.ai, "_api", return_value={"embeddings": [[float("nan")]]}):
            with self.assertRaises(ModelError):
                self.ai.embed(["teste"])

    def test_vision_input(self):
        with patch.object(self.ai, "_reply", return_value="quadrado") as reply:
            self.ai.vision(b"imagem")
            model, messages, options, ttl = reply.call_args.args
            self.assertEqual(model, VISION)
            self.assertEqual(base64.b64decode(messages[-1]["images"][0]), b"imagem")
            self.assertEqual(ttl, 0)

    def test_retry_gpu_error_on_cpu(self):
        good = {"message": {"content": "resposta local"}}
        with patch.object(self.ai, "_generate", side_effect=[ModelError("Vulkan memory"), good]) as call:
            self.assertEqual(self.ai._reply(CHAT, [], {}, 0), "resposta local")
            self.assertEqual(call.call_args.args[2]["num_gpu"], 0)

    def test_interrupt_closes_active_request(self):
        server = socket.socket()
        server.bind(("127.0.0.1", 0))
        server.listen()
        self.addCleanup(server.close)
        connected = threading.Event()
        finished = threading.Event()
        def wait_for_disconnect():
            with server.accept()[0] as peer:
                peer.settimeout(4)
                peer.recv(4096)
                connected.set()
                while peer.recv(4096):
                    pass
                finished.set()
        worker = threading.Thread(target=wait_for_disconnect, daemon=True)
        worker.start()
        import http.client
        base = http.client.HTTPConnection
        def test_connection(host, port, timeout):
            return base(host, server.getsockname()[1], timeout=4)
        errors = []
        def run():
            try:
                self.ai._api("tags")
            except ModelError as exc:
                errors.append(exc)
        with patch("intelligence.http.client.HTTPConnection", side_effect=test_connection):
            consumer = threading.Thread(target=run)
            consumer.start()
            self.assertTrue(connected.wait(2))
            self.ai.interrupt()
            consumer.join(2)
        self.assertTrue(finished.wait(2))
        self.assertFalse(consumer.is_alive())
        self.assertEqual(len(errors), 1)

    def test_research_language_is_allowlisted(self):
        with self.assertRaises(ValueError):
            self.ai.research("Windows", "localhost")

    def test_plan_requires_catalogue_and_constrained_json(self):
        with patch.object(self.ai, "_reply", return_value='{"steps":[{"kind":"diagnostics","arg":""}]}') as call:
            self.assertEqual(self.ai.plan_steps("Diagnosticar"), [["diagnostics", ""]])
            shape = call.call_args.args[-1]["properties"]["steps"]["items"]
            self.assertEqual(shape["required"], ["kind", "arg"])
        with patch.object(self.ai, "_reply", return_value='{"steps":[{"kind":"powershell","arg":"echo"}]}'):
            with self.assertRaises(ModelError):
                self.ai.plan_steps("Diagnosticar")

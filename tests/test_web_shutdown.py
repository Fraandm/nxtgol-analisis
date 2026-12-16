"""Ciclo del servidor web con historial aislado y puerto efímero."""
import json
import tempfile
import unittest
from pathlib import Path
from urllib.request import Request, urlopen

from sofascore import __version__, webapp
from sofascore.storage import HistoryStore


class ServerTests(unittest.TestCase):
    def test_two_servers_cannot_share_a_port(self):
        with tempfile.TemporaryDirectory() as folder:
            service = webapp.WebService(store=HistoryStore(Path(folder) / "history.db"))
            first, url = webapp.start_server(service, port=0)
            try:
                second, other = webapp.start_server(service, port=first.server_port)
                try:
                    self.assertNotEqual(url, other)
                    with urlopen(other + "/api/health", timeout=5) as response:
                        self.assertEqual(json.load(response)["status"], "ok")
                finally:
                    second.shutdown()
                    second.server_close()
                with urlopen(url + "/api/health", timeout=5) as response:
                    self.assertEqual(json.load(response)["status"], "ok")
            finally:
                first.shutdown()
                first.server_close()

    def test_health_and_shutdown(self):
        with tempfile.TemporaryDirectory() as folder:
            service = webapp.WebService(store=HistoryStore(Path(folder) / "history.db"))
            server, url = webapp.start_server(service, port=0)
            try:
                with urlopen(url + "/api/health", timeout=5) as response:
                    health = json.load(response)
                self.assertEqual(health["version"], __version__)
                self.assertEqual(health["status"], "ok")
                request = Request(url + "/api/shutdown", data=b"{}",
                                  headers={"Content-Type": "application/json"})
                with urlopen(request, timeout=5) as response:
                    self.assertEqual(json.load(response)["status"], "closing")
                server.serving_thread.join(timeout=5)
                self.assertFalse(server.serving_thread.is_alive())
            finally:
                server.shutdown()
                server.server_close()

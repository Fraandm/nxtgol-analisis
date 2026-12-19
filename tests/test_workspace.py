"""Pruebas del espacio de trabajo local y los informes de jornada."""

import re
import sqlite3
import tempfile
import threading
import unittest
from datetime import date
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch
from xml.etree import ElementTree
from zipfile import ZipFile

from sofascore import reports, webapp, workspace
from sofascore.storage import HistoryStore


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "history.db"
        self.store = HistoryStore(self.path)

    def test_backup_copies_committed_wal_and_keeps_seven_snapshots(self):
        self.assertIsNone(workspace.backup(self.store, date(2026, 12, 1)))
        source = sqlite3.connect(self.path)
        self.addCleanup(source.close)
        self.assertEqual(source.execute("PRAGMA journal_mode=WAL").fetchone()[0], "wal")
        source.execute("PRAGMA wal_autocheckpoint=0")
        self.store.save_analysis({"match": {"id": 3}, "window": 10})
        first = workspace.backup(self.store, date(2026, 12, 1))
        self.store.save_analysis({"match": {"id": 4}, "window": 10})
        self.assertEqual(workspace.backup(self.store, date(2026, 12, 1)), first)
        snapshot = sqlite3.connect(first)
        try:
            self.assertEqual(snapshot.execute("PRAGMA quick_check").fetchone(), ("ok",))
            self.assertEqual(snapshot.execute("SELECT match_id FROM analyses").fetchall(), [(3,)])
        finally:
            snapshot.close()
        for day in range(2, 9):
            workspace.backup(self.store, date(2026, 12, day))
        self.assertEqual(
            sorted(p.name for p in first.parent.iterdir()),
            [f"history-2026-12-{day:02d}.db" for day in range(2, 9)],
        )

    def test_layout_roundtrip_and_size_limit(self):
        self.assertEqual(workspace.layout(self.store), {})
        layout = {"filters": {"region": "España"}, "columns": ["referee", "goals"]}
        self.assertEqual(workspace.layout(self.store, layout), layout)
        reopened = HistoryStore(self.path)
        with self.assertRaises(ValueError):
            workspace.layout(reopened, {"oversized": "x" * 65536})
        self.assertEqual(workspace.layout(reopened), layout)

    def test_layout_keeps_independent_window_changes(self):
        other = HistoryStore(self.path)
        workspace.layout(self.store, {"pins": [1], "alerts": {"goal": False}})
        workspace.layout(other, {"compact": True, "alerts": {"red": True}})
        workspace.layout(self.store, {"pins": [], "liveThreshold": 15})
        self.assertEqual(workspace.layout(other), {
            "pins": [], "compact": True, "liveThreshold": 15,
            "alerts": {"goal": False, "red": True},
        })

    def test_offline_days_preserve_empty_results_and_expire_oldest(self):
        with patch("sofascore.workspace.time.time", side_effect=range(61)):
            for day in range(61):
                workspace.remember(self.store, (day, "all"), [])
        self.assertIsNone(workspace.remember(self.store, (0, "all")))
        self.assertEqual(workspace.remember(self.store, (1, "all")), {"stamp": 1, "matches": []})
        self.assertIsNone(workspace.remember(self.store, (60, "initial")))

    def test_offline_day_is_available_after_service_restart(self):
        def service():
            return webapp.WebService(client=object(), extractor=object(), store=self.store)

        preferences = patch("sofascore.webapp.load_preferences", return_value={})
        preferences.start()
        self.addCleanup(preferences.stop)
        with patch("sofascore.upcoming.list_upcoming", return_value=[]) as upstream:
            original = service()
            original.list_day(day="2026-12-17", stage="all")
            cached = original.list_day(day="2026-12-17", stage="all")
        self.assertTrue(cached["cached"])
        upstream.assert_called_once()
        reopened = service()
        with patch("sofascore.upcoming.list_upcoming", side_effect=OSError):
            restored = reopened.list_day(day="2026-12-17", stage="all")
            with self.assertRaises(OSError):
                reopened.list_day(day="2026-12-18", stage="all")
        self.assertTrue(restored["offline"])
        self.assertEqual(restored["matches"], [])

    def test_bad_candidate_does_not_hide_primary(self):
        service = webapp.WebService(client=object(), extractor=object(), store=self.store)
        summary = {"meta":{"match_id":1}, "probabilities":{"winner":{"home":.5,"draw":.2,"away":.3}}}
        with patch.object(service, "analyze", return_value={"match":{"id":1}}), \
             patch("sofascore.simulation.simulate_match", return_value=summary), \
             patch("sofascore.simulation_cache.save_simulation"), \
             patch("sofascore.ensemble.forecast", side_effect=ValueError), self.assertLogs(level="WARNING"):
            result = service.simulate(1, use_cache=False)["summary"]
        self.assertTrue(result["ensemble"]["unavailable"])
        self.assertEqual(result["probabilities"]["winner"]["home"], .5)

    def test_repeat_simulation_reuses_analysis_and_model_output(self):
        analysis = {"match": {"id": 3}, "window": 10}
        summary = {"meta": {"match_id": 3}, "probabilities": {"winner": "home"}}
        with (
            patch("sofascore.webapp.load_preferences", return_value={}),
            patch("sofascore.webapp.form.analyze_match", return_value=analysis) as analyze,
            patch("sofascore.simulation.simulate_match", return_value=summary) as simulate,
            patch("sofascore.simulation_cache.cache_dir", return_value=self.path.parent),
            patch("sofascore.ensemble.forecast", return_value={}),
        ):
            service = webapp.WebService(client=object(), extractor=object(), store=self.store)
            first = service.simulate(3, 10, iterations=2000, seed=42)
            second = service.simulate(3, 10, iterations=2000, seed=42)
        self.assertFalse(first["cached"])
        self.assertTrue(second["cached"])
        self.assertEqual(first["summary"], second["summary"])
        analyze.assert_called_once()
        simulate.assert_called_once()

    def test_saved_analysis_and_cards_use_latest_local_data(self):
        self.store.save_analysis({"match": {"id": 3}, "window": 10, "generated_at": "anterior"})
        self.store.save_analysis({"match": {"id": 3}, "window": 10, "generated_at": "reciente"})
        self.store.save_analysis({
            "match": {"id": 3}, "window": 20, "referee": {"name": "Árbitra", "cards_per_match": 4},
        })
        restored = workspace.saved_analysis(self.store, 3, 10)
        self.assertTrue(restored["offline"])
        self.assertIn("reciente", restored["warnings"][0])
        self.assertIsNone(workspace.saved_analysis(self.store, 3, 30))
        workspace.save_card(self.store, 3, {"winner": "home", "referee": "Anterior"})
        cards = workspace.cards(self.store, [3, 4])
        self.assertEqual(set(cards), {3})
        self.assertEqual(cards[3]["winner"], "home")
        self.assertEqual(cards[3]["referee"], "Árbitra")
        self.assertEqual(cards[3]["cards"], 4)

    def test_match_ids_preserve_order_and_deduplicate(self):
        self.assertEqual(workspace.match_ids({"ids": ["5", 3, 5]}), [5, 3])
        for payload in ({}, {"ids": None}, {"ids":[False]}, {"ids":[1.5]}, {"ids": [0]}, {"ids": ["bad"]}, {"ids": list(range(1, 5002))}):
            with self.subTest(payload=str(payload)[:55]), self.assertRaises(ValueError):
                workspace.match_ids(payload)

    def test_batch_reports_matches_and_individual_errors(self):
        def simulate(match_id, *, iterations, seed):
            if match_id == 2:
                raise ValueError("Sin datos")
            return {"summary": {"probabilities": {"winner": "home"}}}

        service = SimpleNamespace(simulate=Mock(side_effect=simulate), analysis_cached=Mock(return_value={}))
        report = Mock()
        stop = threading.Event()
        result = workspace.batch(service, [1, 2, 3], report, stop)
        self.assertEqual(set(result["items"]), {1, 3})
        self.assertEqual(result["items"][1]["winner"], "home")
        self.assertEqual(result["errors"], {2: "Sin datos"})
        self.assertFalse(result["cancelled"])
        self.assertEqual([item.args[:2] for item in report.call_args_list], [(1, 3), (2, 3), (3, 3)])
        service.simulate.assert_has_calls(
            [call(mid, iterations=2000, seed=42) for mid in (1, 2, 3)], any_order=True,
        )

    def test_cancelled_batch_skips_simulation(self):
        stop = threading.Event()
        stop.set()
        service = SimpleNamespace(simulate=Mock())
        result = workspace.batch(service, [1, 2], Mock(), stop)
        self.assertEqual(result, {"items": {}, "errors": {}, "cancelled": True})
        service.simulate.assert_not_called()

    def test_batch_submission_blocks_a_second_job_until_worker_exits(self):
        service = SimpleNamespace(batch_lock=threading.Lock(), jobs=Mock())
        workspace.submit(service, [1])
        with self.assertRaises(ValueError):
            workspace.submit(service, [2])
        name, worker = service.jobs.submit.call_args.args
        self.assertEqual(name, "batch")
        with patch("sofascore.workspace.batch", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                worker(Mock())
        self.assertFalse(service.batch_lock.locked())


    def test_submission_error_releases_batch_lock(self):
        service = SimpleNamespace(batch_lock=threading.Lock(), jobs=Mock())
        service.jobs.submit.side_effect = RuntimeError("thread")
        with self.assertRaises(RuntimeError):
            workspace.submit(service, [1])
        self.assertFalse(service.batch_lock.locked())


class ReportTests(unittest.TestCase):
    row = ["=1+1", "LaLiga", 0.62, 0.20, 0.18, float("nan"), None, 2.30, "Árbitra"]

    def test_pdf_signature_and_pagination(self):
        data, mime, name = reports.export({"format": "pdf", "day": "2026-12-17", "rows": [self.row] * 17})
        self.assertEqual((mime, name), ("application/pdf", "Jornada.pdf"))
        self.assertTrue(data.startswith(b"%PDF-"))
        self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", data)), 2)

    def test_excel_preserves_numbers_and_stores_formula_like_text_as_text(self):
        data, mime, name = reports.export({"format": "xlsx", "rows": [self.row]})
        self.assertEqual((mime, name), (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "Jornada.xlsx",
        ))
        ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        with ZipFile(BytesIO(data)) as archive:
            sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            strings = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
        cells = {cell.get("r"): cell for cell in sheet.findall(".//s:row[@r='5']/s:c", ns)}
        index = int(cells["A5"].findtext("s:v", namespaces=ns))
        self.assertEqual(strings.findall("s:si/s:t", ns)[index].text, "=1+1")
        self.assertIsNone(cells["A5"].find("s:f", ns))
        self.assertEqual(cells["C5"].findtext("s:v", namespaces=ns), "0.62")
        self.assertIsNone(cells["F5"].find("s:v", ns))
        self.assertEqual(sheet.find("s:autoFilter", ns).get("ref"), "A4:I5")

    def test_export_rejects_invalid_format_and_row_shape(self):
        for payload in ({"format": "csv", "rows": [self.row]}, {"format": "pdf", "rows": []},
                        {"format": "xlsx", "rows": [self.row[:-1]]}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                reports.export(payload)

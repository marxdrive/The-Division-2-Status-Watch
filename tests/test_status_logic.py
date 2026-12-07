import base64
import http.client
import json
import os
import sys
import threading
import tempfile
from unittest import mock
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path


APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))
os.environ["WEB_USERNAME"] = "admin"
os.environ["WEB_PASSWORD"] = "unit-test-only"
os.environ["DATA_DIR"] = str(Path(__file__).parent / "test-data")

import app


class StatusLogicTests(unittest.TestCase):
    def test_poll_interval_speeds_up_for_offline_states_and_restores_online(self):
        now = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
        for status in ("maintenance", "problems", "outage", "verifying"):
            with self.subTest(status=status):
                state = {"status": status, "last_known_status": status}
                self.assertEqual(app.effective_poll_interval_minutes(state, 15, now), 3)

        self.assertEqual(app.effective_poll_interval_minutes({
            "status": "unknown", "last_known_status": "outage",
        }, 15, now), 3)
        self.assertEqual(app.effective_poll_interval_minutes({
            "status": "unknown", "last_known_status": "operational",
        }, 15, now), 15)
        self.assertEqual(app.effective_poll_interval_minutes({
            "status": "operational", "last_known_status": "operational",
            "scheduled_maintenance": {"scheduled_date": "2026-12-07"},
        }, 15, now), 15)

    def test_ubisoft_status_api_uses_public_game_status_app_id(self):
        self.assertEqual(
            app.UBISOFT_API_HEADERS["Ubi-AppId"],
            "f612511e-58a2-4e9a-831f-61838b1950bb",
        )

    def test_static_legend_is_not_a_live_state(self):
        html = """<main><img alt="Operational"><span>Operational</span>
        <img alt="Maintenance"><span>Maintenance</span><img alt="Problems"><span>Problems</span>
        <img alt="Outage"><span>Outage</span></main>"""
        self.assertIsNone(app.detect_live_status(html))

    def test_only_explicit_live_attributes_count_as_page_status(self):
        self.assertEqual(app.detect_live_status('<div data-state="Operational"></div>'), "operational")
        self.assertIsNone(app.detect_live_status('<div data-state="The Operational status"></div>'))
        repeated_legend = "<main>" + "".join(f"<span>{state}</span>" for state in
            ("Operational", "Maintenance", "Problems", "Outage") * 3) + "</main>"
        self.assertIsNone(app.detect_live_status(repeated_legend))

    def test_health_source_url_redacts_userinfo_and_query_values(self):
        safe = app.safe_source_url("https://user:password@example.test/status?token=secret&locale=en")
        self.assertEqual(safe, "https://example.test/status?token=%5Bredacted%5D&locale=%5Bredacted%5D")

    def test_json_parser_recognizes_all_live_states(self):
        for value, expected in (
            ("Operational", "operational"),
            ("Maintenance", "maintenance"),
            ("Problems", "problems"),
            ("Outage", "outage"),
        ):
            with self.subTest(value=value):
                state, _ = app.parse_live_api_payload({"platforms": [{"platform": "PC", "status": value}]})
                self.assertEqual(state, expected)

    def test_structured_payload_reads_status_fields_not_legend(self):
        payload = {
            "legend": ["Operational", "Maintenance", "Problems", "Outage"],
            "platforms": [
                {"platform": "PC", "status": {"state": "Operational"}},
                {"platform": "PlayStation", "status": {"state": "Maintenance"}},
                {"platform": "Xbox", "status": {"state": "Operational"}},
            ],
        }
        state, details = app.parse_live_api_payload(payload)
        self.assertEqual(state, "maintenance")
        self.assertEqual(details["platform_statuses"]["PC"], "operational")
        self.assertEqual(details["platform_statuses"]["PlayStation"], "maintenance")

    def test_ubisoft_game_statuses_api_maintenance_payload(self):
        payload = {
            "lastModifiedAt": "2026-12-07T11:37:30.707Z",
            "gameStatuses": [
                {"applicationId": "pc", "name": "The Division 2 - PC - LIVE", "platformType": "PC",
                 "status": "interrupted", "isMaintenance": True, "impactedFeatures": []},
                {"applicationId": "ps", "name": "The Division 2 - PS4 - LIVE", "platformType": "ORBIS",
                 "status": "interrupted", "isMaintenance": True, "impactedFeatures": []},
                {"applicationId": "xbox", "name": "The Division 2 - XBOXONE - LIVE", "platformType": "DURANGO",
                 "status": "interrupted", "isMaintenance": True, "impactedFeatures": []},
            ],
        }
        state, details = app.parse_live_api_payload(payload)
        self.assertEqual(state, "maintenance")
        self.assertEqual(details["platform_statuses"], {
            "PC": "maintenance", "ORBIS": "maintenance", "DURANGO": "maintenance",
        })

    def test_interrupted_without_maintenance_flag_is_outage(self):
        state, _ = app.parse_live_api_payload({
            "gameStatuses": [{"platformType": "PC", "status": "interrupted", "isMaintenance": False}]
        })
        self.assertEqual(state, "outage")

    def test_json_legend_only_does_not_become_a_status(self):
        state, details = app.parse_live_api_payload({"legend": ["Online", "Maintenance"]})
        self.assertIsNone(state)
        self.assertEqual(details["platform_statuses"], {})

    def test_explicit_timezone_offsets_normalize_to_same_utc(self):
        cet = app.parse_maintenance_notice(
            "<p>7 December 2026 from 09:30 CET. Expected downtime: 6 hour(s).</p>"
        )
        utc = app.parse_maintenance_notice(
            "<p>December 7, 2026 from 08:30 UTC. Expected downtime: 6 hour(s).</p>"
        )
        self.assertEqual(cet["start_utc"], "2026-12-07T08:30:00+00:00")
        self.assertEqual(cet["start_utc"], utc["start_utc"])

    def test_unlabelled_timezone_is_marked_and_not_scheduled(self):
        notice = app.parse_maintenance_notice(
            "<p>December 7, 2026 from 8:30 AM. Expected downtime: 6 hour(s).</p>"
        )
        self.assertTrue(notice["timezone_unverified"])
        self.assertIsNone(notice["start_utc"])
        self.assertEqual(notice["parse_result"], "timezone_unverified")

    def test_current_ubisoft_notice_without_timezone_stays_unverified(self):
        notice = app.parse_maintenance_notice(
            "<p>We will be performing an essential maintenance on December 7, 2026 from 8:30 AM. "
            "Expected downtime: 6 hour(s).</p>"
        )
        self.assertTrue(notice["found"])
        self.assertTrue(notice["timezone_unverified"])
        self.assertIsNone(notice["start_utc"])

    def test_extension_shifts_expected_end(self):
        notice = app.parse_maintenance_notice(
            "<p>December 7, 2026 from 08:30 UTC. Expected downtime: 6 hour(s). "
            "The maintenance has been extended by approximately 2 hours.</p>"
        )
        self.assertEqual(notice["expected_end_utc"], "2026-12-07T16:30:00+00:00")
        state = app.resolve_observed_status(
            [], notice, "maintenance", datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc)
        )
        self.assertEqual(state["status"], "maintenance")

    def test_explicit_revised_end_time_is_used(self):
        notice = app.parse_maintenance_notice(
            "<p>December 7, 2026 from 08:30 UTC. Expected downtime: 6 hours. "
            "Updated expected end time: 16:30 UTC.</p>"
        )
        self.assertEqual(notice["expected_end_utc"], "2026-12-07T16:30:00+00:00")

    def test_previous_later_extension_is_saved_in_health_diagnostics(self):
        notice_body = (
            "<p>December 7, 2026 from 08:30 UTC. Expected downtime: 6 hours. "
            "Maintenance extended by 2 hours.</p>"
        )

        def fake_fetch(url, extra_headers=None):
            body = notice_body if url == app.MAINTENANCE_URL else "<main>Operational Maintenance Problems Outage</main>"
            return body, {"http_status": 200, "response_headers": {}, "content_type": "text/html", "error": None}

        previous = {
            "start_utc": "2026-12-07T08:30:00+00:00",
            "expected_end_utc": "2026-12-07T18:30:00+00:00",
        }
        with mock.patch.object(app, "STATUS_API_URL", ""), mock.patch.object(app, "fetch_source", side_effect=fake_fetch):
            result = app.check_ubisoft("maintenance", previous)
        self.assertEqual(result["scheduled_maintenance"]["expected_end_utc"], previous["expected_end_utc"])
        self.assertEqual(result["diagnostics"]["help_notice"]["expected_end_utc"], previous["expected_end_utc"])

    def test_elapsed_window_enters_verifying_not_online(self):
        notice = {
            "start_utc": "2026-12-07T08:30:00+00:00",
            "expected_end_utc": "2026-12-07T14:30:00+00:00",
            "timezone_unverified": False,
        }
        state = app.resolve_observed_status(
            [], notice, "maintenance", datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc)
        )
        self.assertEqual(state["status"], "verifying")
        self.assertNotIn(state["status"], app.ALERT_STATES)

    def test_monitor_suppresses_recovery_alert_until_confirmation(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            old_paths = app.DATA_DIR, app.SETTINGS_PATH, app.STATE_PATH
            app.DATA_DIR = Path(temp_dir)
            app.SETTINGS_PATH = app.DATA_DIR / "settings.json"
            app.STATE_PATH = app.DATA_DIR / "state.json"
            try:
                monitor = app.Monitor(start_worker=False)
                monitor.state.update({
                    "status": "maintenance", "last_known_status": "maintenance",
                    "pending_notification": None, "transitions": [], "sources": {},
                })
                monitor.settings.update({"notify_statuses": ["operational"], "method": "none"})
                verifying_result = {
                    "status": "verifying", "provenance": "window_elapsed", "source": app.MAINTENANCE_URL,
                    "reason": "Expected end passed; not confirmed.", "error": None,
                    "diagnostics": {}, "scheduled_maintenance": None,
                }
                with mock.patch.object(app, "check_ubisoft", return_value=verifying_result):
                    monitor.check_once()
                self.assertEqual(monitor.state["status"], "verifying")
                self.assertEqual(monitor.state["last_known_status"], "maintenance")
                self.assertIsNone(monitor.state["pending_notification"])

                operational_result = {
                    "status": "operational", "provenance": "live_payload", "source": "https://example.test/status",
                    "reason": "Explicit live Operational response.", "error": None,
                    "diagnostics": {"live_api": {"url": "https://example.test/status", "http_status": 200}},
                    "scheduled_maintenance": None,
                }
                with mock.patch.object(app, "check_ubisoft", return_value=operational_result):
                    monitor.check_once()
                self.assertEqual(monitor.state["status"], "operational")
                self.assertEqual(monitor.state["pending_notification"], "operational")
                self.assertEqual(monitor.state["transitions"][-1]["source_diagnostics"]["http_status"], 200)
            finally:
                app.DATA_DIR, app.SETTINGS_PATH, app.STATE_PATH = old_paths

    def test_only_confirmed_signal_can_mark_online(self):
        live = [("operational", "live_payload", "fixture://status", "Explicit online status")]
        state = app.resolve_observed_status(live, None, "maintenance")
        self.assertEqual(state["status"], "operational")
        completed = app.parse_maintenance_notice("<p>The maintenance has been completed!</p>")
        state = app.resolve_observed_status([], completed, "maintenance")
        self.assertEqual(state["status"], "operational")

    def test_health_network_allowlist(self):
        self.assertTrue(app.health_client_allowed("127.0.0.1"))
        self.assertTrue(app.health_client_allowed("192.168.1.12"))
        self.assertTrue(app.health_client_allowed("100.90.0.4"))
        self.assertFalse(app.health_client_allowed("8.8.8.8"))

    def test_health_endpoint_returns_diagnostics_with_auth(self):
        server = app.ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            credentials = base64.b64encode(b"admin:unit-test-only").decode("ascii")
            connection.request("GET", "/health", headers={"Authorization": f"Basic {credentials}"})
            response = connection.getresponse()
            payload = json.loads(response.read())
            self.assertEqual(response.status, 200)
            self.assertIn("last_poll_utc", payload)
            self.assertIn("sources", payload)
            self.assertIn("transitions", payload)
            connection.close()
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=3)

    def test_health_after_mocked_poll_reports_fresh_source_diagnostics(self):
        widget = "<main><span>Operational</span><span>Maintenance</span><span>Problems</span><span>Outage</span></main>"
        notice = "<p>December 7, 2026 from 8:30 AM. Expected downtime: 6 hour(s).</p>"

        def fake_fetch(url, extra_headers=None):
            body = notice if url == app.MAINTENANCE_URL else widget
            return body, {
                "http_status": 200,
                "response_headers": {"content-type": "text/html; charset=utf-8", "cache-control": "no-cache"},
                "content_type": "text/html; charset=utf-8",
                "error": None,
            }

        with tempfile.TemporaryDirectory() as temp_dir:
            old_paths = app.DATA_DIR, app.SETTINGS_PATH, app.STATE_PATH
            app.DATA_DIR = Path(temp_dir)
            app.SETTINGS_PATH = app.DATA_DIR / "settings.json"
            app.STATE_PATH = app.DATA_DIR / "state.json"
            try:
                monitor = app.Monitor(start_worker=False)
                with mock.patch.object(app, "STATUS_API_URL", ""), mock.patch.object(app, "fetch_source", side_effect=fake_fetch), mock.patch.object(app, "MONITOR", monitor):
                    snapshot = monitor.check_once()
                    server = app.ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
                    worker = threading.Thread(target=server.serve_forever, daemon=True)
                    worker.start()
                    try:
                        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                        credentials = base64.b64encode(b"admin:unit-test-only").decode("ascii")
                        connection.request("GET", "/health", headers={"Authorization": f"Basic {credentials}"})
                        response = connection.getresponse()
                        health = json.loads(response.read())
                        connection.close()
                    finally:
                        server.shutdown()
                        server.server_close()
                        worker.join(timeout=3)
                self.assertEqual(snapshot["state"]["status"], "unknown")
                self.assertEqual(health["sources"]["widget"]["http_status"], 200)
                self.assertEqual(health["sources"]["help_notice"]["parse_result"], "timezone_unverified")
                self.assertIsNotNone(health["last_successful_poll_utc"])
            finally:
                app.DATA_DIR, app.SETTINGS_PATH, app.STATE_PATH = old_paths


if __name__ == "__main__":
    unittest.main()


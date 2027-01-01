#!/usr/bin/env python3
"""Tests for capture_traffic scope confinement.

The capture runs with a live, authenticated session and optional extra
headers (credentials kept out of argv via --headers-file). Scope is the
only thing keeping that session and those headers on the authorized
origin, so it must mean the whole origin -- scheme, host and port --
not just the host.

Run: python3 -m unittest discover -s backend-cloner/scripts
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_traffic as ct  # noqa: E402


class ScopeTests(unittest.TestCase):
    def test_exact_origin_allowed(self):
        scope = ct.Scope(["https://app.example.com"])
        self.assertTrue(scope.allows("https://app.example.com/login?next=/x"))
        self.assertTrue(scope.allows("https://app.example.com:443/login"))

    def test_scheme_and_port_are_part_of_the_origin(self):
        scope = ct.Scope(["https://app.example.com"])
        # Same host, different origin: a downgrade or another service on
        # the same host is not what was authorized.
        self.assertFalse(scope.allows("http://app.example.com/login"))
        self.assertFalse(scope.allows("https://app.example.com:8443/admin"))

    def test_explicit_port_origin(self):
        scope = ct.Scope(["http://localhost:3000"])
        self.assertTrue(scope.allows("http://localhost:3000/api"))
        self.assertFalse(scope.allows("http://localhost:3001/api"))
        self.assertFalse(scope.allows("http://localhost/api"))

    def test_lookalike_hosts_refused(self):
        scope = ct.Scope(["https://app.example.com"])
        self.assertFalse(scope.allows("https://app.example.com.evil.test/"))
        self.assertFalse(scope.allows("https://evilapp.example.com/"))
        self.assertFalse(scope.allows("https://api.app.example.com/"))

    def test_subdomains_keep_scheme_and_port(self):
        scope = ct.Scope(["https://example.com"], allow_subdomains=True)
        self.assertTrue(scope.allows("https://api.example.com/v1"))
        self.assertFalse(scope.allows("http://api.example.com/v1"))
        self.assertFalse(scope.allows("https://api.example.com:8443/v1"))
        self.assertFalse(scope.allows("https://example.com.evil.test/"))

    def test_websocket_schemes_map_to_their_origin(self):
        scope = ct.Scope(["https://app.example.com"])
        self.assertTrue(scope.allows("wss://app.example.com/socket"))
        self.assertFalse(scope.allows("ws://app.example.com/socket"))
        self.assertFalse(scope.allows("wss://other.example.com/socket"))

    def test_non_http_and_malformed_refused(self):
        scope = ct.Scope(["https://app.example.com"])
        self.assertFalse(scope.allows("file:///etc/passwd"))
        self.assertFalse(scope.allows("https://app.example.com:notaport/"))
        self.assertTrue(scope.allows("about:blank"))

    def test_ipv6_origin_round_trips(self):
        origin, host = ct.normalize_origin("http://[::1]:3000")
        self.assertEqual(origin, "http://[::1]:3000")
        self.assertEqual(host, "::1")
        self.assertTrue(ct.Scope([origin]).allows("http://[::1]:3000/api"))

    def test_origin_with_credentials_refused(self):
        with self.assertRaises(ValueError):
            ct.normalize_origin("https://user:pass@app.example.com")


class HeaderConfinementTests(unittest.TestCase):
    def setUp(self):
        self.scope = ct.Scope(["https://app.example.com"])
        self.extra = {"Authorization": "Bearer secret", "X-Api-Key": "k"}

    def test_extra_headers_added_in_scope(self):
        merged = ct.scoped_request_headers(
            "https://app.example.com/api", {"Accept": "application/json"},
            self.extra, self.scope)
        self.assertEqual(merged["Authorization"], "Bearer secret")
        self.assertEqual(merged["Accept"], "application/json")

    def test_extra_headers_withheld_out_of_scope(self):
        # set_extra_http_headers would send these to every CDN/analytics
        # request the page makes; confinement must not.
        for url in ("https://cdn.example.net/app.js",
                    "http://app.example.com/api",
                    "https://app.example.com:8443/api"):
            merged = ct.scoped_request_headers(
                url, {"Accept": "*/*"}, self.extra, self.scope)
            self.assertNotIn("Authorization", merged, url)
            self.assertNotIn("X-Api-Key", merged, url)

    def test_stale_extra_header_stripped_out_of_scope(self):
        merged = ct.scoped_request_headers(
            "https://cdn.example.net/",
            {"authorization": "Bearer secret", "Accept": "*/*"},
            self.extra, self.scope)
        self.assertEqual(merged, {"Accept": "*/*"})


class FakeFrame:
    def __init__(self, parent=None):
        self.parent_frame = parent


class FakeRequest:
    def __init__(self, url, navigation=False, frame=None, headers=None,
                 resource_type=None, navigation_error=False):
        self.url = url
        self._navigation = navigation
        self.frame = frame if frame is not None else FakeFrame()
        self.headers = headers or {}
        self.resource_type = resource_type
        self._navigation_error = navigation_error

    def is_navigation_request(self):
        if self._navigation_error:
            raise RuntimeError("request detached")
        return self._navigation


class FakeRoute:
    def __init__(self):
        self.aborted = None
        self.continued = None

    def abort(self, error_code=None):
        self.aborted = error_code

    def continue_(self, headers=None):
        self.continued = headers


class RouteHandlerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.scope = ct.Scope(["https://app.example.com"])
        self.recorder = ct.Recorder(Path(self.tmp.name), 1024, scope=self.scope)
        self.handler = ct.make_route_handler(
            self.scope, {"Authorization": "Bearer secret"}, self.recorder)

    def tearDown(self):
        self.recorder.close()
        self.tmp.cleanup()

    def test_out_of_scope_main_frame_navigation_blocked(self):
        route = FakeRoute()
        self.handler(route, FakeRequest(
            "https://evil.test/phish?token=abc", navigation=True))
        self.assertEqual(route.aborted, "blockedbyclient")
        self.assertIsNone(route.continued)
        self.assertIsNotNone(self.recorder.scope_violation)
        self.assertNotIn("token=abc", self.recorder.scope_violation)

    def test_out_of_scope_subresource_continues_without_headers(self):
        route = FakeRoute()
        self.handler(route, FakeRequest("https://cdn.example.net/app.js"))
        self.assertIsNone(route.aborted)
        self.assertNotIn("Authorization", route.continued)

    def test_in_scope_navigation_continues_with_headers(self):
        route = FakeRoute()
        self.handler(route, FakeRequest(
            "https://app.example.com/dashboard", navigation=True))
        self.assertIsNone(route.aborted)
        self.assertEqual(route.continued["Authorization"], "Bearer secret")

    def test_out_of_scope_iframe_navigation_not_blocked(self):
        route = FakeRoute()
        frame = FakeFrame(parent=FakeFrame())
        self.handler(route, FakeRequest(
            "https://embed.example.net/widget", navigation=True, frame=frame))
        self.assertIsNone(route.aborted)
        self.assertNotIn("Authorization", route.continued)


    def test_navigation_check_failure_fails_closed_for_documents(self):
        # If Playwright cannot say whether this is a navigation, an
        # out-of-scope document must not slip through on the error path.
        route = FakeRoute()
        self.handler(route, FakeRequest(
            "https://evil.test/phish", navigation_error=True,
            resource_type="document"))
        self.assertEqual(route.aborted, "blockedbyclient")
        self.assertIsNone(route.continued)

    def test_navigation_check_failure_unknown_type_fails_closed(self):
        route = FakeRoute()
        self.handler(route, FakeRequest(
            "https://evil.test/phish", navigation_error=True))
        self.assertEqual(route.aborted, "blockedbyclient")

    def test_navigation_check_failure_subresource_still_loads(self):
        # A known subresource is not a navigation even when the
        # navigation probe fails: it loads, still without credentials.
        route = FakeRoute()
        self.handler(route, FakeRequest(
            "https://cdn.example.net/app.js", navigation_error=True,
            resource_type="script"))
        self.assertIsNone(route.aborted)
        self.assertNotIn("Authorization", route.continued)


class ContextKwargsTests(unittest.TestCase):
    def _args(self, **overrides):
        values = {"width": 1440, "height": 900, "har_content": "embed",
                  "ignore_https_errors": False, "storage_state": None}
        values.update(overrides)
        return type("Args", (), values)()

    def test_service_workers_blocked_so_routing_cannot_be_bypassed(self):
        # Playwright does not route requests a service worker
        # intercepts: with SWs allowed, scope confinement and header
        # stripping silently stop applying to SW-handled traffic.
        with tempfile.TemporaryDirectory() as tmp:
            kwargs = ct.build_context_kwargs(self._args(), Path(tmp))
        self.assertEqual(kwargs["service_workers"], "block")
        self.assertEqual(kwargs["record_har_path"],
                         str(Path(tmp) / "network.har"))
        self.assertEqual(kwargs["record_har_content"], "embed")

    def test_storage_state_passed_through_and_must_exist(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            state.write_text("{}")
            kwargs = ct.build_context_kwargs(
                self._args(storage_state=str(state)), Path(tmp))
            self.assertEqual(kwargs["storage_state"], str(state))
            with self.assertRaises(FileNotFoundError):
                ct.build_context_kwargs(
                    self._args(storage_state=str(Path(tmp) / "nope.json")),
                    Path(tmp))

    def test_dry_run_plan_reports_blocked_service_workers(self):
        with tempfile.TemporaryDirectory() as tmp:
            import contextlib
            import io
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = ct.main([
                    "--url", "https://app.example.com",
                    "--out", str(Path(tmp) / "capture"),
                    "--dry-run",
                ])
            self.assertEqual(code, ct.EXIT_OK)
            plan = json.loads(buf.getvalue())
            self.assertEqual(plan["service_workers"], "block")


class RecorderConfinementTests(unittest.TestCase):
    def test_out_of_scope_ws_and_sse_frames_not_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            scope = ct.Scope(["https://app.example.com"])
            recorder = ct.Recorder(Path(tmp), 1024, scope=scope)
            ws = type("WS", (), {"url": "wss://other.example.com/socket"})()
            recorder.ws_frame(ws, "received", "secret-frame")
            recorder.sse([{"url": "https://other.example.com/events",
                           "data": "secret-event"}])
            recorder.close()
            self.assertEqual(
                (Path(tmp) / "websocket.jsonl").read_text(), "")
            self.assertEqual((Path(tmp) / "sse.jsonl").read_text(), "")
            self.assertEqual(recorder.counts["scope_denials"], 2)

    def test_screenshot_name_confined_to_outdir(self):
        with tempfile.TemporaryDirectory() as tmp:
            outdir = Path(tmp) / "capture"
            outdir.mkdir()
            path = ct.screenshot_path(outdir, "../../escape.png")
            self.assertEqual(path.parent, outdir.resolve())
            self.assertEqual(path.name, "escape.png")
            with self.assertRaises(ValueError):
                ct.screenshot_path(outdir, "..")


class RecordSanitizingTests(unittest.TestCase):
    def test_url_for_record_strips_credentials_and_query(self):
        cleaned = ct.url_for_record(
            "https://user:pass@app.example.com/cb?token=abc#frag")
        self.assertEqual(cleaned, "https://app.example.com/cb")

    def test_start_url_outside_origin_scope_is_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = ct.main([
                "--url", "https://other.example.com",
                "--origin", "https://app.example.com",
                "--out", str(Path(tmp) / "capture"),
                "--dry-run",
            ])
            self.assertEqual(code, ct.EXIT_USAGE)

    def test_dry_run_plan_does_not_echo_url_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            import contextlib
            import io
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = ct.main([
                    "--url", "https://app.example.com/cb?token=abc",
                    "--out", str(Path(tmp) / "capture"),
                    "--dry-run",
                ])
            self.assertEqual(code, ct.EXIT_OK)
            plan = json.loads(buf.getvalue())
            self.assertNotIn("token=abc", json.dumps(plan))


if __name__ == "__main__":
    unittest.main()

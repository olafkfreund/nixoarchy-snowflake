"""CI Watch cards and manifest without live GitHub requests."""
import importlib.machinery
import importlib.util
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

REPO = Path(__file__).resolve().parent.parent
EXAMPLE = REPO / "plugins/examples/ci-watch"
sys.path.insert(0, str(REPO / "app"))
import plugins  # noqa: E402
import stages  # noqa: E402

loader = importlib.machinery.SourceFileLoader("ci_watch_run", str(EXAMPLE / "run"))
spec = importlib.util.spec_from_loader(loader.name, loader)
ci_watch = importlib.util.module_from_spec(spec)
loader.exec_module(ci_watch)

RUN = {
    "id": 30433642,
    "head_sha": "abcdef0123456789abcdef0123456789abcdef01",
    "status": "completed",
    "conclusion": "success",
    "created_at": "2024-01-01T00:00:00Z",
    "html_url": "https://example.com/untrusted-run-link",
}
RUN_URL = "https://github.com/olafkfreund/nixoarchy-snowflake/actions/runs/30433642"


class CIWatchTest(unittest.TestCase):
    def card(self, payload=None, *, error=None, status=200, body=None):
        with mock.patch.object(ci_watch.http.client, "HTTPSConnection") as connect, \
                redirect_stdout(io.StringIO()) as output:
            conn = connect.return_value
            conn.request.side_effect = error
            response = conn.getresponse.return_value.__enter__.return_value
            response.status = status
            response.read.return_value = json.dumps(payload).encode() if body is None else body
            ci_watch.main()
        card = stages.validate(json.loads(output.getvalue()))
        self.assertIsNotNone(card)
        self.assertEqual((card["kind"], card["title"], len(card["items"])), ("headlines", "Nixi CI", 1))
        return card["items"][0], connect

    def test_manifest_accepts_check_ci(self):
        plugin = next(p for p in plugins.scan([EXAMPLE.parent]) if p.id == "ci-watch")
        self.assertIsNone(plugin.error)
        stage = plugin.manifest["stage"]
        self.assertEqual(stage["phrases"], ["check CI"])
        self.assertEqual(stage["argv"], ["run"])
        self.assertTrue(os.access(EXAMPLE / "run", os.X_OK))
        self.assertIs(stage["network"], True)
        self.assertEqual(stage["cache_seconds"], 30)
        self.assertFalse(stage.get("reads"))

    def test_anonymous_request_and_validated_run_link(self):
        item, connect = self.card({"workflow_runs": [RUN]})
        self.assertEqual(item, {
            "title": "Passed · abcdef0", "source": "GitHub Actions",
            "at": 1704067200, "url": RUN_URL,
            "ci": {"status": "success", "label": "Passed", "tone": "good", "commit": "abcdef0"},
        })
        connect.assert_called_once()
        self.assertEqual(connect.call_args.args, ("api.github.com",))
        self.assertTrue(0 < connect.call_args.kwargs["timeout"] <= 2)
        request = connect.return_value.request
        request.assert_called_once()
        method, target = request.call_args.args
        self.assertEqual(method, "GET")
        url = urlsplit(target)
        self.assertEqual(url.path, "/repos/olafkfreund/nixoarchy-snowflake/actions/runs")
        self.assertEqual(parse_qs(url.query), {"branch": ["main"], "event": ["push"], "per_page": ["1"]})
        self.assertNotIn("authorization", {key.lower() for key in request.call_args.kwargs["headers"]})

    def test_run_status_labels_and_missing_timestamp(self):
        cases = [("completed", key, key, label) for key, label in ci_watch.CONCLUSIONS.items()]
        cases += [("queued", None, "queued", "Queued"), ("in_progress", None, "running", "Running")]
        self.assertEqual(set(stages.CI_STATES), {case[2] for case in cases} | {"unavailable"})
        for status, conclusion, key, label in cases:
            with self.subTest(status=status, conclusion=conclusion):
                run = dict(RUN, status=status, conclusion=conclusion, created_at=None, head_sha=RUN["head_sha"].upper())
                item, _ = self.card({"workflow_runs": [run]})
                self.assertEqual((item["title"], item["at"], item["url"]),
                                 (f"{label} · ABCDEF0", None, RUN_URL))
                self.assertEqual((item["ci"]["status"], item["ci"]["label"], item["ci"]["commit"]),
                                 (key, label, "ABCDEF0"))

    def test_malformed_ci_keeps_validated_headline_fields(self):
        row = {"title": "Passed · abcdef0", "source": "GitHub Actions", "at": None, "url": RUN_URL}
        stage = {"v": 1, "kind": "headlines", "title": "Nixi CI"}
        for ci in ([], {"status": []}, {"status": "invented", "commit": "abcdef0"},
                   {"status": "success", "commit": "abcdefgh"}, {"status": "unavailable"}):
            with self.subTest(ci=ci):
                got = stages.validate(dict(stage, items=[dict(row, ci=ci)]))
                self.assertEqual(got["items"], [row])
        ci = {"status": "success", "commit": "abcdef0"}
        self.assertEqual(stages.validate(dict(stage, items=[dict(row, ci=ci), row]))["items"], [row, row])
        self.assertIsNone(stages.validate(dict(stage, items=[dict(row, ci=ci)]), plugin_ok=lambda _: True))

    def test_unavailable_has_no_run_link(self):
        unavailable = {"title": "CI status unavailable", "source": "GitHub Actions", "at": None,
                       "ci": {"status": "unavailable", "label": "CI status unavailable", "tone": "neutral"}}
        for runs in ([], [None], [{}], *([dict(RUN, **fields)] for fields in (
            {"id": "30433642"}, {"id": True}, {"id": 0}, {"head_sha": "invalid"},
            {"status": "unknown"}, {"conclusion": ["success"]}, {"conclusion": None},
            {"status": "queued", "conclusion": "success"},
        ))):
            with self.subTest(runs=runs):
                self.assertEqual(self.card({"workflow_runs": runs})[0], unavailable)
        for response in (
            {"error": TimeoutError()}, {"error": OSError()}, {"status": 403},
            {"body": b"invalid JSON"}, {"body": b" " * (ci_watch.BODY_LIMIT + 1)},
        ):
            with self.subTest(response=list(response)):
                self.assertEqual(self.card(**response)[0], unavailable)


if __name__ == "__main__":
    unittest.main()

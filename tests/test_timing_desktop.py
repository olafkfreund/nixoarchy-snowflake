"""#198 step 5: the time to the agent's first desktop action (O2). The bridge's `desktop: true` comes with
olafkfreund/nixi-nixarchy#259; until that ships nothing sends it, and nothing here may need it."""

import json
from unittest import mock

from test_speakable import _ServerEnv
from nixi_env import TurnLines  # (#253: run_bridge reads the reader queue)

RID = "00000000-0000-4000-8000-000000000000:7"


class DesktopTimingTest(_ServerEnv):
    def tool_events(self, *bridge_events):
        """What run_bridge hands the page for these bridge lines."""
        s = self.server
        events = []
        lines = [json.dumps(e) + "\n" for e in (*bridge_events, {"type": "done"})]
        with mock.patch.object(s.BRIDGE, "start", return_value=mock.Mock(q=TurnLines(lines))), \
                mock.patch.object(s.BRIDGE, "send"):
            s.run_bridge("x", lambda **kw: events.append(kw))
        return [e for e in events if e["t"] == "tool"]

    def report(self, **stages):
        s = self.server
        with mock.patch.object(s, "last_request_timing", None), mock.patch.object(s, "claude_bin", return_value=None), \
                mock.patch.object(s.eleven, "has_key", return_value=False):
            s.update_request_timing({"begin": True, "input": "typed", "route": "agent", "request_id": RID})
            s.update_request_timing({"input": "typed", "route": "agent", "request_id": RID, **stages})
            return s.diagnostics(), dict(s.last_request_timing)

    def test_the_bridge_flag_reaches_the_page(self):
        tool = {"type": "tool", "title": "Type text", "toolCallId": "d2"}
        got = self.tool_events({**tool, "status": "pending", "desktop": True},
                               {**tool, "status": "completed", "desktop": True})
        self.assertEqual([(e["status"], e.get("desktop")) for e in got], [("pending", True), ("completed", True)])

    def test_without_the_flag_the_event_is_as_before(self):
        """Today's bridge: no `desktop` field at all."""
        got = self.tool_events({"type": "tool", "title": "Bash", "status": "completed"})
        self.assertEqual(got, [{"t": "tool", "name": "Bash", "detail": "", "id": "", "input": None, "status": "completed"}])

    def test_only_a_boolean_true_counts(self):
        for value in (False, "true", 1, "yes", None, [True], {"desktop": True}):
            got = self.tool_events({"type": "tool", "title": "Bash", "status": "completed", "desktop": value})
            self.assertNotIn("desktop", got[0], repr(value))

    def test_the_stage_is_stored_and_printed(self):
        report, timing = self.report(visible=40, desktop=1234)
        self.assertEqual(timing["desktop"], 1234)
        self.assertRegex(report, r"first desktop action\s+1234 ms")

    def test_no_line_when_the_agent_did_not_act(self):
        report, timing = self.report(visible=40)
        self.assertNotIn("desktop", timing)
        self.assertNotIn("first desktop action", report)
        self.assertRegex(report, r"first visible\s+40 ms")              # the other stages are as before

    def test_only_a_number_is_kept(self):
        for value in ("private sample", True, 1.5, -1, None, [3]):
            report, timing = self.report(desktop=value)
            self.assertNotIn("desktop", timing, repr(value))
            self.assertNotIn("first desktop action", report)
            self.assertNotIn("private sample", report)

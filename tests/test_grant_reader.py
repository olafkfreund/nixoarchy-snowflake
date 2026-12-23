"""#253: the companion half of A4: the grant card, one bridge reader and stop_all."""

from test_speakable import _ServerEnv  # imports server under a temp HOME and nixi_env runtime


class GrantEnvTest(_ServerEnv):
    def test_bridge_gets_the_grant_card_switch(self):
        self.assertEqual(self.server.Bridge().env()["NIXI_GRANT_CARD"], "1")

    def test_grant_card_switch_is_passed(self):
        self.assertNotIn("NIXI_GRANT_CARD", self.server.Bridge.NOT_PASSED)

    def test_answers_are_the_bridge_strings(self):
        # A4's bridge.js stdin handler takes answer "allow" or "deny" (feat/251-grant-broker); a change is this one edit.
        self.assertEqual(self.server.GRANT_ANSWERS, {"allow": "allow", "deny": "deny"})

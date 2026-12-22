import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import privacy


class Privacy(unittest.TestCase):
    def test_kind(self):
        for cls, title, category in [
            ("KeePassXC", "", "a password manager"), ("pinentry", "", "a credential prompt"),
            ("gcr-prompter", "", "a credential prompt"), ("polkit", "", "a credential prompt"),
            ("hyprlock", "", "a credential prompt"), ("editor", "robotplanner", None),
            ("browser", "Incognito", "a private browsing window"),
            ("browser", "OTP", "a credential or one-time code"),
            ("browser", "PayPal", "a banking or payment page"), ("editor", "notes", None),
        ]:
            with self.subTest(cls=cls, title=title):
                self.assertEqual(privacy.kind(cls, title), category)

    def test_unfocused_overlap(self):
        monitors = [dict(activeWorkspace={"name": "2"}, specialWorkspace={"name": "special:x"})]
        for workspace, pinned, refused in [("2", False, True), ("special:x", False, True),
                                            ("3", False, False), ("3", True, True)]:
            client = dict(address="0x1", initialClass="", initialTitle="", workspace={"name": workspace}, pinned=pinned, mapped=True,
                          at=[-800, 40], size=[80, 90], title="vault", **{"class": "bitwarden"})
            rows, names = privacy.visible([client], monitors)
            self.assertEqual(bool(privacy.refuse((-820, 30, 70, 70), rows, names)), refused)
            self.assertIsNone(privacy.refuse((0, 0, 100, 100), rows, names))

    def test_initial_identity(self):
        for field, value in [("initialClass", "pinentry"), ("initialTitle", "Incognito")]:
            with self.subTest(field=field):
                client = dict(address="0x1", mapped=True, pinned=False, workspace={"name":"1"},
                              at=[0, 0], size=[10, 10], initialClass="", initialTitle="", title="notes")
                client.update({"class":"editor", field:value})
                rows, names = privacy.visible([client], [dict(activeWorkspace={"name":"1"}, specialWorkspace={"name":""})])
                self.assertTrue(privacy.refuse((0, 0, 5, 5), rows, names))


if __name__ == "__main__":
    unittest.main()

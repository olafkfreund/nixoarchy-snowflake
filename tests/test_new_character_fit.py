"""Browser fit and live-motion checks for the six faces added in #155."""
import shutil
import unittest

from test_character_fit import BROWSER, CharacterBrowserFixture


@unittest.skipUnless(shutil.which("node") and BROWSER, "needs node and chromium")
class NewCharacterFit(CharacterBrowserFixture, unittest.TestCase):
    def _face(self, face):
        result = self.node("new", face)
        self.assertEqual(result.returncode, 0, f"{face}\n{result.stdout}{result.stderr}")

    def test_moth(self):
        self._face("moth")

    def test_deep_sea_diver(self):
        self._face("deep-sea-diver")

    def test_pocket_storm(self):
        self._face("pocket-storm")

    def test_porcelain_ghost(self):
        self._face("porcelain-ghost")

    def test_ember(self):
        self._face("ember")

    def test_wax_seal(self):
        self._face("wax-seal")


if __name__ == "__main__":
    unittest.main()

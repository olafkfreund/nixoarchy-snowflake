"""The visual style on the page (#301, tests/style_fit.mjs), in a dark and a light theme, and the picture pairs of its gallery.

Headless Chromium with the GPU switched off, never a desktop browser (#138). Skipped without node and chromium."""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
STYLE = REPO / "app/static/style"
spec = importlib.util.spec_from_file_location("nixi_gallery", STYLE / "gallery.py")
gallery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gallery)
sys.path.insert(0, str(STYLE))
import check  # noqa: E402

FITS = [p for names, verdict, _ in check.rows((STYLE / "surfaces.md").read_text()) if verdict == "Fits" for n in names for p in check.pictures(n, check.gallery())]


@unittest.skipUnless(shutil.which("node") and (shutil.which("chromium") or shutil.which("chromium-browser")), "needs node and chromium")
class StyleFit(unittest.TestCase):
    @staticmethod
    def fit(theme, names):
        with gallery.page() as (cdp, url):
            r = subprocess.run(["node", str(REPO / "tests/style_fit.mjs"), str(cdp), url, theme, *names],
                               capture_output=True, text=True, timeout=240)
        return r.returncode, r.stdout + r.stderr

    def test_every_surface_that_fits(self):                 # both themes at once, each in two halves
        self.assertIn("visit", FITS)
        jobs = [(theme, FITS[i::2]) for theme in gallery.THEMES for i in (0, 1)]
        with ThreadPoolExecutor(len(jobs) if (os.cpu_count() or 1) > 8 else 2) as pool:
            for (theme, names), (code, out) in zip(jobs, pool.map(lambda j: self.fit(*j), jobs)):
                with self.subTest(theme=theme, names=names):
                    self.assertEqual(code, 0, out)


def png(*rows):
    """A tiny RGB PNG; each row is (filter, bytes)."""
    chunk = lambda k, b: len(b).to_bytes(4) + k + b + zlib.crc32(k + b).to_bytes(4)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", (len(rows[0][1]) // 3).to_bytes(4) + len(rows).to_bytes(4) + bytes([8, 2, 0, 0, 0]))
            + chunk(b"IDAT", zlib.compress(b"".join(bytes([f]) + bytes(r) for f, r in rows))) + chunk(b"IEND", b""))


class Sheet(unittest.TestCase):
    def test_changed_and_missing_pictures_are_named(self):
        grey, near, far = (png((0, [100] * 6), (0, [n] * 6)) for n in (100, 108, 109))
        with tempfile.TemporaryDirectory() as t:
            out = Path(t)
            for d, files in (("before", {"a": grey, "b": grey, "d": grey}), ("after", {"a": near, "b": far, "c": grey, "d": grey})):
                (out / d).mkdir()
                for n, data in files.items():
                    (out / d / f"{n}.png").write_bytes(data)
            self.assertEqual(gallery.sheet(out), (["b.png"], ["c.png"]))

    def test_every_png_filter_is_undone(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "x.png"
            p.write_bytes(png((0, [10, 20, 30, 40, 50, 60]), (1, [10, 20, 30, 30, 30, 30]), (2, [0] * 6), (3, [5, 10, 15, 15, 15, 15]), (4, [0] * 6)))
            self.assertEqual(gallery.pixels(p), (2, 5, bytes([10, 20, 30, 40, 50, 60]) * 5))


if __name__ == "__main__":
    unittest.main()

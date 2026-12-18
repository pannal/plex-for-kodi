"""
Writing a compiled window checks its size in bytes.

TemplateEngine.write() waits until the written file's size matches what it wrote. It
compared st_size (bytes) with len() of the text (characters), so any template with a
non-ASCII character (a bullet separator, a translated label) never matched: the write
retried for ~5 s, then raised OSError and the theme failed to render.
"""

import os
import shutil
import tempfile
import time

from tests.base import make_engine

from .base import KodiTestCase

BULLET = chr(0x2022)


class TemplateWriteTest(KodiTestCase):
    def test_non_ascii_window_is_written_without_waiting(self):
        target = tempfile.mkdtemp(prefix="um4k-write-")
        try:
            engine = make_engine(target)
            text = "<window><label>$INFO[MusicPlayer.Album, " + BULLET + " ]</label></window>"
            start = time.monotonic()
            self.assertTrue(engine.write("utf8", text))
            self.assertLess(time.monotonic() - start, 1.0)
            with open(os.path.join(target, "script-plex-utf8.xml"), encoding="utf-8") as fp:
                self.assertEqual(fp.read(), text)
        finally:
            shutil.rmtree(target, ignore_errors=True)

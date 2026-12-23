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
from pathlib import Path
from unittest import mock

from .base import MEDIA_DIR, KodiTestCase, make_engine

BULLET = chr(0x2022)


class TemplateWriteTest(KodiTestCase):
    def test_read_only_upgrade_adds_missing_artwork_without_overwriting_profile_images(self):
        from lib import util
        from lib.templating import core

        with (
            tempfile.TemporaryDirectory() as install,
            tempfile.TemporaryDirectory() as profile,
            mock.patch.dict(os.environ, INSTALLATION_DIR_AVOID_WRITE='1'),
            mock.patch.object(core, 'PROFILE', profile),
            mock.patch.object(os, 'symlink', side_effect=OSError('Symlinks unavailable')),
        ):
            target = os.path.join(install, '1080i')
            indicators = Path(install, 'media', 'script.plex', 'indicators')
            indicators.mkdir(parents=True)
            old_glow = indicators / 'seekbar-glow.png'
            old_glow.write_bytes(b'original glow')
            make_engine(target)

            copied = Path(profile, 'resources', 'skins', 'Main', 'media', 'script.plex', 'indicators')
            self.assertEqual((copied / old_glow.name).read_bytes(), old_glow.read_bytes())
            (copied / old_glow.name).write_bytes(b'custom glow')
            glow = indicators / 'seekbar-glow-v2.png'
            shutil.copyfile(Path(MEDIA_DIR, 'script.plex', 'indicators', glow.name), glow)
            util.setSetting('theme_version', 204)
            util.setSetting('profile_media_version', 204)
            make_engine(target)

            self.assertEqual((copied / glow.name).read_bytes(), glow.read_bytes())
            self.assertEqual((copied / old_glow.name).read_bytes(), b'custom glow')

    def test_failed_glow_copy_allows_window_updates_and_retries_on_next_start(self):
        from lib import util
        from lib.templating import core

        with (
            tempfile.TemporaryDirectory() as install,
            tempfile.TemporaryDirectory() as profile,
            mock.patch.dict(os.environ, INSTALLATION_DIR_AVOID_WRITE='1'),
            mock.patch.object(core, 'PROFILE', profile),
        ):
            target = os.path.join(install, '1080i')
            glow = Path('script.plex', 'indicators', 'seekbar-glow-v2.png')
            source = Path(install, 'media', glow)
            source.parent.mkdir(parents=True)
            source.write_bytes(b'new artwork')
            copied = Path(profile, 'resources/skins/Main/media', glow)
            copied.parent.mkdir(parents=True)
            util.setSetting('theme_version', 204)
            with mock.patch.object(shutil, 'copy2', side_effect=PermissionError('Read-only artwork')):
                engine = make_engine(target)
            self.assertTrue(engine.write('seek_dialog', '<window />'))
            self.assertFalse(copied.exists())

            # Rendering completed even though the profile temporarily rejected the new image.
            util.setSetting('theme_version', util.THEME_VERSION)
            make_engine(target)
            self.assertEqual(copied.read_bytes(), source.read_bytes())

    def test_rebuilding_an_identical_window_preserves_the_existing_file(self):
        with tempfile.TemporaryDirectory() as target:
            engine = make_engine(target)
            xml = '<window><label>Title</label></window>'
            engine.write('same', xml)
            path = os.path.join(target, 'script-plex-same.xml')
            os.utime(path, (1, 1))
            engine.write('same', xml)
            self.assertEqual(os.stat(path).st_mtime, 1)
            engine.write('same', xml.replace('Title', 'Other'))
            with open(path, encoding='utf-8') as window:
                self.assertIn('Other', window.read())

    def test_an_extra_window_from_another_theme_does_not_force_a_rebuild(self):
        from lib.templating import render

        with tempfile.TemporaryDirectory() as target:
            engine = make_engine(target)
            expected = engine.templates_for('modern-2027')
            for name in expected + ['old-theme-only']:
                engine.write(name, '<window />')
            with mock.patch.object(render, 'engine', engine), \
                    mock.patch.object(render, 'getSetting', side_effect=lambda name, default=None: {
                        'theme_version': render.THEME_VERSION,
                        'last_resolution': 'x'.join(map(str, render.DISPLAY_RESOLUTION)),
                        'panel_dither': 'test-mode',
                        'last_template_theme': 'modern-2027',
                    }.get(name, default)), \
                    mock.patch.object(render.panel_texture, 'mode', return_value='test-mode'), \
                    mock.patch.object(engine, 'apply') as apply:
                render.render_templates(theme='modern-2027')
            apply.assert_not_called()

    def test_a_window_missing_its_generated_file_forces_a_rebuild(self):
        # a removed window plus an added one keeps the file count equal: the check is by name
        # (the case pannal/plex-for-kodi PR #299 by mvanbaak fixed upstream)
        from lib.templating import render

        with tempfile.TemporaryDirectory() as target:
            engine = make_engine(target)
            expected = engine.templates_for('modern-2027')
            for name in expected[1:] + ['old-theme-only']:
                engine.write(name, '<window />')
            with mock.patch.object(render, 'engine', engine), \
                    mock.patch.object(render, 'getSetting', side_effect=lambda name, default=None: {
                        'theme_version': render.THEME_VERSION,
                        'last_resolution': 'x'.join(map(str, render.DISPLAY_RESOLUTION)),
                        'panel_dither': 'test-mode',
                        'last_template_theme': 'modern-2027',
                    }.get(name, default)), \
                    mock.patch.object(render.panel_texture, 'mode', return_value='test-mode'), \
                    mock.patch.object(engine, 'apply') as apply:
                render.render_templates(theme='modern-2027')
            apply.assert_called_once()

    def test_upgrade_regenerates_modern2027_windows_from_the_previous_cache_version(self):
        from lib.templating import render

        with tempfile.TemporaryDirectory() as target:
            engine = make_engine(target)
            for name in engine.templates_for('modern-2027'):
                engine.write(name, '<window />')
            with mock.patch.object(render, 'engine', engine), \
                    mock.patch.object(render, 'getSetting', side_effect=lambda name, default=None: {
                        'theme_version': 103,
                        'last_resolution': 'x'.join(map(str, render.DISPLAY_RESOLUTION)),
                        'panel_dither': 'test-mode',
                        'last_template_theme': 'modern-2027',
                    }.get(name, default)), \
                    mock.patch.object(render.panel_texture, 'mode', return_value='test-mode'), \
                    mock.patch.object(render, 'ProgressDialog'):
                render.render_templates(theme='modern-2027')
            with open(os.path.join(target, 'script-plex-posters-small.xml'), encoding='utf-8') as window:
                self.assertIn('id="304"', window.read())

    def test_upgrade_from_theme_version_204_regenerates_modern2027_seek_dialog(self):
        from lib.templating import render

        for theme in ('modern-2027', 'modern-2027-compact'):
            with self.subTest(theme=theme), tempfile.TemporaryDirectory() as target:
                engine = make_engine(target)
                for name in engine.templates_for(theme):
                    engine.write(name, '<window><old-cached-osd /></window>')
                settings = {
                    'theme_version': 204,
                    'last_resolution': 'x'.join(map(str, render.DISPLAY_RESOLUTION)),
                    'panel_dither': 'test-mode',
                    'last_template_theme': theme,
                }
                with (
                    mock.patch.object(render, 'engine', engine),
                    mock.patch.object(render, 'getSetting', side_effect=settings.get),
                    mock.patch.object(render.panel_texture, 'mode', return_value='test-mode'),
                    mock.patch.object(render, 'ProgressDialog'),
                ):
                    render.render_templates(theme=theme)
                with open(os.path.join(target, 'script-plex-seek_dialog.xml'), encoding='utf-8') as window:
                    xml = window.read()
                self.assertNotIn('old-cached-osd', xml)
                self.assertIn('F25A5A64', xml)
                self.assertIn('<onright>100</onright>', xml)
                self.assertIn('seekbar-glow-v2.png', xml)
                self.assertNotIn('$ADDON[script.plexmod 35649]', xml)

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

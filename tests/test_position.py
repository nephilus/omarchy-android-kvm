import tempfile
import unittest
from pathlib import Path

from position import position


class PositionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / 'config.toml'

    def test_keeps_comments_private_settings_and_symlinks(self):
        original = b"# android-edge = 'top'\r\n  android-edge = 'right' # phone\r\n[usb-aoa]\r\nserial = 'abc'\r\n"
        self.file.write_bytes(original)
        self.file.chmod(0o600)
        link = self.file.with_name('link')
        link.symlink_to(self.file)
        for edge in ('left', 'top', 'bottom', 'right'):
            position(link, edge)
            self.assertEqual(position(link), edge)
            self.assertEqual(self.file.read_bytes(), original.replace(b'right', edge.encode()))
            self.assertTrue(link.is_symlink())
            self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)

    def test_missing_key_defaults_to_right_and_is_added_outside_tables(self):
        original = '[scrcpy]\nandroid-edge = "bottom"\n'
        self.file.write_text(original)
        self.assertEqual(position(self.file), 'right')
        position(self.file, 'right')
        self.assertEqual(self.file.read_text(), original)
        position(self.file, 'left')
        self.assertEqual(self.file.read_text(), 'android-edge = "left"\n' + original)

    def test_rejects_unsafe_edits_without_replacing_the_file(self):
        for text, edge in [
            ('android-edge = "right"', 'top\nextra = 42'),
            ('[usb-aoa', 'bottom'),
            ('note = """\nandroid-edge = "top"\n"""\nandroid-edge = "right"', 'left'),
        ]:
            self.file.write_text(text)
            with self.assertRaises(ValueError):
                position(self.file, edge)
            self.assertEqual(self.file.read_text(), text)

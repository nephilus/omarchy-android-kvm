import tempfile
import tomllib
import unittest
from pathlib import Path

from settings import DeviceError, detect_usb, settings


class SettingsTest(unittest.TestCase):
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
            settings(link, 'android-edge', edge)
            self.assertEqual(settings(link)['edge'], edge)
            self.assertEqual(self.file.read_bytes(), original.replace(b'right', edge.encode()))
            self.assertTrue(link.is_symlink())
            self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)

    def test_missing_key_defaults_to_right_and_is_added_outside_tables(self):
        original = '[scrcpy]\nandroid-edge = "bottom"\n'
        self.file.write_text(original)
        self.assertEqual(settings(self.file)['edge'], 'right')
        settings(self.file, 'android-edge', 'right')
        self.assertEqual(self.file.read_text(), original)
        settings(self.file, 'android-edge', 'left')
        self.assertEqual(self.file.read_text(), 'android-edge = "left"\n' + original)

    def test_rejects_unsafe_edits_without_replacing_the_file(self):
        for text, edge in [
            ('android-edge = "right"', 'top\nextra = 42'),
            ('[usb-aoa', 'bottom'),
            ('note = """\nandroid-edge = "top"\n"""\nandroid-edge = "right"', 'left'),
        ]:
            self.file.write_text(text)
            with self.assertRaises(ValueError):
                settings(self.file, 'android-edge', edge)
            self.assertEqual(self.file.read_text(), text)

    def test_selecting_another_device_limits_modes_and_keeps_endpoint_private(self):
        profiles = """device = 'Fold' # phone
[devices.Fold]
serial = 'secret1'
vendor-id = 0x04e8
height = 1968
width = 2184
network-address = 'private:5555'
[devices.2nd]
serial = 'secret2'
"""
        self.file.write_text(profiles)
        first = settings(self.file)
        self.assertEqual(first['devices'], ['Fold', '2nd'])
        self.assertEqual(set(first['modes']), {'usb', 'wired', 'wireless', 'off'})
        self.assertNotIn('secret', repr(first))
        self.assertNotIn('private', repr(first))
        other = settings(self.file, 'device', '2nd')
        self.assertEqual(other['device'], '2nd')
        self.assertEqual(set(other['modes']), {'wired', 'off'})
        changed = profiles.replace("'Fold'", "'2nd'")
        self.assertEqual(self.file.read_text(), changed)
        self.assertFalse(settings(self.file, 'clipboard', 'false')['clipboard'])
        self.assertEqual(self.file.read_text(), 'clipboard = false\n' + changed)
        self.assertTrue(settings(self.file, 'clipboard', 'true')['clipboard'])
        self.assertEqual(self.file.read_text(), 'clipboard = true\n' + changed)

    def test_legacy_phone_is_unchanged_until_add_and_keeps_all_its_links(self):
        original = b"""# preferences
android-edge = 'bottom'
network-address = 'private:1234'
clipboard = false
[scrcpy]
audio-enabled = false
[usb-aoa]
vendor-id = 0x04e8
serial = 'private1'
width = 2184
height = 1968
""".replace(b'\n', b'\r\n')
        self.file.write_bytes(original)
        current = settings(self.file)
        self.assertEqual(current['devices'], ['Phone'])
        self.assertEqual(self.file.read_bytes(), original)
        added = settings(self.file, 'add', {'name': 'Tab', 'serial': 'private2'})
        self.assertEqual(added, current | {'devices': ['Phone', 'Tab']})
        self.assertNotIn('private', repr(added))
        text = self.file.read_bytes()
        self.assertIn(b'# preferences\r\n', text)
        self.assertNotIn(b'\n', text.replace(b'\r\n', b''))
        config = tomllib.loads(text.decode())
        self.assertEqual(config['devices']['Phone'], tomllib.loads(original.decode())['usb-aoa']
                         | {'network-address': 'private:1234'})
        self.assertEqual(config['scrcpy'], {'audio-enabled': False})
        self.assertEqual(settings(self.file, 'device', 'Tab')['modes'], ['off', 'wired'])

    def test_remove_inactive_then_last_does_not_leave_an_unpinned_target(self):
        self.file.write_text("wired-serial = 'abc'\nandroid-edge = 'left'\n")
        phone = dict(name='Other', serial='xyz', vendor='04e8', size='1080 × 2400',
                     address='adb-other-123._adb-tls-connect._tcp')
        settings(self.file, 'add', phone)
        selected = settings(self.file, 'device', 'Other')
        self.assertEqual(set(selected['modes']), {'off', 'wired', 'usb', 'wireless'})
        before = self.file.read_bytes()
        with self.assertRaisesRegex(DeviceError, 'selectFirst'):
            settings(self.file, 'remove', 'Other')
        self.assertEqual(self.file.read_bytes(), before)
        self.assertEqual(settings(self.file, 'remove', 'Phone'), selected | {'devices': ['Other']})
        saved = tomllib.loads(self.file.read_text())['devices']['Other']
        self.assertEqual(saved, {'serial': 'xyz', 'vendor-id': 0x04e8, 'width': 1080,
                                 'height': 2400, 'network-address': phone['address']})
        empty = settings(self.file, 'remove', 'Other')
        self.assertEqual(empty['devices'], [])
        self.assertEqual(empty['modes'], ['off'])
        self.assertEqual(tomllib.loads(self.file.read_text()), {'android-edge': 'left'})
        self.assertEqual(settings(self.file, 'add', phone)['device'], 'Other')

    def test_single_legacy_removal_preserves_unrelated_preferences(self):
        self.file.write_text("network-address = 'private:1111'\n[scrcpy]\n"
                             "serial = 'private:1111'\naudio-enabled = false\n"
                             "[usb-aoa]\nserial = 'private'\nvendor-id = 1\nwidth = 60\nheight = 50\n")
        self.assertEqual(settings(self.file, 'remove', 'Phone')['modes'], ['off'])
        self.assertEqual(tomllib.loads(self.file.read_text()), {'scrcpy': {'audio-enabled': False}})

    def test_invalid_or_duplicate_add_never_replaces_a_working_profile(self):
        first = {'name': 'Fold', 'serial': 'secret', 'address': '192.168.0.1:1234'}
        self.assertEqual(settings(self.file, 'add', first)['device'], 'Fold')
        before = self.file.read_bytes()
        for changes in [{'name': 'fold'}, {'name': '<img>'}, {'serial': 'secret'},
                        {'serial': 'host:1234'}, {'serial': 'emulator-01'}, {'address': 'host:0'},
                        {'address': 'host:65536'}, {'address': 'private:1\nx = 4'},
                        {'vendor': '0000', 'size': '1080x2400'}, {'vendor': 'abcd', 'size': '4x2400'},
                        {'size': '1080x2400'}, {'vendor': '04e8'}]:
            with self.subTest(changes=changes), self.assertRaises(DeviceError):
                settings(self.file, 'add', {'name': 'Tab', 'serial': 'second'} | changes)
            self.assertEqual(self.file.read_bytes(), before)

    def test_usb_detection_counts_phones_not_interfaces_and_rejects_ambiguity(self):
        bus = self.file.parent
        for port, interface in [('1-1', 'USB keyboard'), ('1-2', 'MTP'), ('1-3', 'ADB Interface')]:
            (bus / port).mkdir()
            (bus / port / 'serial').write_text(port)
            (bus / port / 'idVendor').write_text('04e8\n')
            (bus / (port + ':1.0')).mkdir()
            (bus / (port + ':1.0') / 'interface').write_text(interface)
            if port == '1-1':
                with self.assertRaisesRegex(DeviceError, 'noUsb'):
                    detect_usb(bus)
            if port == '1-2':
                (bus / '1-2:1.1').mkdir()
                (bus / '1-2:1.1/interface').write_text('ADB Interface')
                self.assertEqual(detect_usb(bus), {'serial': '1-2', 'vendor': '04e8'})
        with self.assertRaisesRegex(DeviceError, 'multipleUsb'):
            detect_usb(bus)

    def test_unknown_or_unsafe_device_never_defaults_to_another_phone(self):
        original = 'device = "Phone"\n[devices.Phone]\nserial = "pin"\n'
        self.file.write_text(original)
        for key, value in [('device', 'Missing'), ('clipboard', 'yes'), ('serial', 'other')]:
            with self.assertRaises(ValueError):
                settings(self.file, key, value)
            self.assertEqual(self.file.read_text(), original)
        for text in [original.replace('"Phone"', '"Missing"'),
                     original + '[devices."<img>"]\nserial = "another"',
                     'wired-serial = "a"\n' + original]:
            self.file.write_text(text)
            with self.assertRaises(ValueError):
                settings(self.file)

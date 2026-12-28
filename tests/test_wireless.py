from pathlib import Path
import subprocess
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from settings import DeviceError, settings
from wireless import CONNECT, PAIR, display_name, identify, nearby


SERVICE = 'adb-First-abc.' + CONNECT
REQUEST = dict(address='192.168.1.5:33001', service=SERVICE, pairing='33111', code='012345')


class DiscoveryTest(unittest.TestCase):
    def test_pairing_can_appear_before_or_after_connect_and_disappear(self):
        records = {(3, PAIR, 'adb-first'): ('192.168.1.5', 33111, '')}
        self.assertEqual(nearby(records, {}), [])
        records[3, CONNECT, 'adb-First-abc'] = ('192.168.1.5', 33001, 'Fold')
        records[3, CONNECT, 'adb-Second-xyz'] = ('192.168.1.6', 33002, 'Tab')
        records[4, PAIR, 'adb-other'] = ('192.168.1.6', 33888, '')
        saved = {'Work': {'network-address': SERVICE}}
        first, second = nearby(records, saved)
        self.assertEqual((first['saved'], first['pairing'], first['port']), ('Work', 33111, 33001))
        self.assertEqual((second['saved'], second['pairing']), ('', 0))
        del records[3, PAIR, 'adb-first']
        records[3, PAIR, 'adb-second'] = ('192.168.1.6', 33222, '')
        self.assertEqual([r['pairing'] for r in nearby(records, saved)], [0, 33222])
        records[3, PAIR, 'adb-stale'] = ('192.168.1.6', 33333, '')
        self.assertEqual(nearby(records, saved)[1]['pairing'], 0)

    def test_rejects_markup_and_control_characters_from_advertisements(self):
        self.assertEqual(display_name([b'model=Pixel 8 Pro']), 'Pixel 8 Pro')
        for label in (b'<img src="https://invalid">', b'unsafe\nname', b'a' * 33):
            self.assertEqual(display_name([b'model=' + label]), 'Android')


class PairTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.reply = 'Enter pairing code: Successfully paired to 192.168.1.5:33111 [guid=adb-First-abc]'
        self.serial = 'First'
        runner = patch('wireless.subprocess.run', side_effect=self.adb)
        runner.start()
        self.addCleanup(runner.stop)

    def adb(self, cmd, *, input, env, **kwargs):
        self.calls.append(cmd)
        self.assertNotIn(REQUEST['code'], cmd)
        self.assertEqual(env['ADB_MDNS_AUTO_CONNECT'], '0')
        socket = Path(env['ADB_SERVER_SOCKET'].removeprefix('localfilesystem:'))
        if cmd[-1] == 'start-server':
            socket.touch()
        elif cmd[-1] == 'kill-server':
            socket.unlink()
        else:
            self.assertTrue(socket.exists())
        output = ''
        if cmd[1] == 'pair':
            self.assertEqual(cmd[2], '192.168.1.5:33111')
            self.assertEqual(input, '012345\n')
            output = self.reply
        elif cmd[1] == 'connect':
            self.assertEqual(cmd[2], REQUEST['address'])
        elif cmd[1] == '-s':
            self.assertEqual(cmd[2], REQUEST['address'])
            output = self.serial if cmd[-1] == 'ro.serialno' else 'Test Phone'
        return subprocess.CompletedProcess(cmd, 0, output)

    def test_leading_zero_code_stays_private_and_only_connect_service_is_saved(self):
        profile = identify(REQUEST)
        self.assertEqual(profile, dict(address=SERVICE, model='Test Phone', serial='First', expected=''))
        self.assertEqual(self.calls[-1], ['adb', 'kill-server'])

    def test_already_paired_manual_address_skips_pair_but_checks_serial(self):
        profile = identify({'address': REQUEST['address']})
        self.assertEqual((profile['address'], profile['serial']), (REQUEST['address'], 'First'))
        self.assertFalse(any('pair' in argv for argv in self.calls))
        self.serial = 'unknown'
        with self.assertRaisesRegex(DeviceError, 'identityFailed'):
            identify({'address': REQUEST['address']})

    def test_rejected_code_or_other_guid_cannot_lead_to_connect(self):
        for response, error in [('Failed: wrong code', 'pairFailed'),
                                (self.reply.replace('First', 'Second'), 'identityMismatch')]:
            self.reply = response
            with self.assertRaisesRegex(DeviceError, error):
                identify(REQUEST)
            self.assertFalse(any('connect' in argv for argv in self.calls))
            self.assertEqual(self.calls[-1], ['adb', 'kill-server'])

    def test_invalid_input_does_not_start_adb(self):
        for changes in [dict(address='0.0.0.0:55'), dict(address='127.0.0.1:55'),
                        dict(address='192.168.1.5:65536'), dict(address='host:55'),
                        dict(service='adb-bad.' + PAIR), dict(pairing='0'), dict(pairing='33001'),
                        dict(pairing='65536'), dict(code='12345'), dict(code='1234567'), dict(code='123 56')]:
            with self.subTest(changes=changes), self.assertRaises(DeviceError):
                identify(REQUEST | changes)
        self.assertEqual(self.calls, [])


class EnrollmentTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'config.toml'
        self.phone = dict(model='Test Phone', serial='First', address=SERVICE)

    def test_existing_aoa_is_preserved_and_a_second_identical_model_is_not_selected(self):
        self.path.write_text("android-edge = 'left'\nclipboard = false\n[usb-aoa]\n"
                             "vendor-id = 0x4e8\nserial = 'First'\nwidth = 1080\nheight = 2400\n")
        first = settings(self.path, 'enroll', self.phone)
        self.assertEqual(first['saved'], 'Phone')
        self.assertEqual(first['modes'], ['off', 'wired', 'usb', 'wireless'])
        self.assertEqual(first, settings(self.path, 'enroll', self.phone))
        second = self.phone | dict(serial='Second', address='192.168.1.10:34567')
        result = settings(self.path, 'enroll', second)
        self.assertEqual((result['device'], result['saved']), ('Phone', 'Test-Phone'))
        third = settings(self.path, 'enroll', self.phone | dict(serial='Third', address='192.168.1.6:34678'))
        self.assertEqual(third['saved'], 'Test-Phone-2')
        self.assertNotIn('192.168', repr(third))
        self.assertNotIn('First', repr(third))
        changed = settings(self.path, 'connect', 'Test-Phone')
        self.assertEqual(changed['device'], 'Test-Phone')
        self.assertEqual(changed['modes'], ['off', 'wired', 'wireless'])
        updated = settings(self.path, 'enroll', self.phone | dict(address='192.168.1.5:31000'))
        self.assertEqual((updated['edge'], updated['clipboard'], updated['device']), ('left', False, 'Test-Phone'))
        self.assertEqual(tomllib.loads(self.path.read_text())['devices']['Phone'], {
            'serial': 'First', 'network-address': '192.168.1.5:31000', 'vendor-id': 0x4e8,
            'width': 1080, 'height': 2400})

    def test_reused_endpoint_stale_selection_and_non_wireless_connect_do_not_overwrite(self):
        created = settings(self.path, 'enroll', self.phone)
        self.assertEqual(created['device'], 'Test-Phone')
        settings(self.path, 'add', dict(name='Tablet', serial='Tablet'))
        original = self.path.read_bytes()
        for changes in [dict(serial='Other'), dict(expected='Tablet'), dict(serial='Tablet')]:
            with self.assertRaisesRegex(DeviceError, 'identityMismatch'):
                settings(self.path, 'enroll', self.phone | changes)
        with self.assertRaisesRegex(DeviceError, 'invalidConnect'):
            settings(self.path, 'connect', 'Tablet')
        self.assertEqual(original, self.path.read_bytes())

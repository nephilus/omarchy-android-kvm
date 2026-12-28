"""Browse Android's two TLS services while the menu is open. Only a click starts ADB."""

from ipaddress import IPv4Address
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib

from settings import DeviceError, SERIAL, config_path, profiles, settings


CONNECT = '_adb-tls-connect._tcp'
PAIR = '_adb-tls-pairing._tcp'
INSTANCE = re.compile(r'adb-[a-zA-Z0-9_-]{1,59}')


def display_name(txt):
    # Older Android versions advertise only an opaque instance name (often the serial).
    for entry in txt[:16]:
        key, _, value = bytes(entry).partition(b'=')
        if key in (b'product_model', b'model', b'given_name'):
            label = value.decode('utf-8', 'ignore').strip()
            if re.fullmatch(r'[\w .()+-]{1,32}', label):
                return label
    return 'Android'


def nearby(records, devices):
    # Pairing and connection ports differ. Never take a code for the first
    # pairing service on the LAN, or mix advertisements from two interfaces.
    hosts = {}
    for (interface, kind, instance), (host, port, label) in records.items():
        hosts.setdefault((interface, host), {CONNECT: [], PAIR: []})[kind].append((instance, port, label))
    rows = []
    for (_, host), services in hosts.items():
        if len(services[CONNECT]) != 1:
            continue
        instance, port, label = services[CONNECT][0]
        service = f'{instance}.{CONNECT}'
        pairing = services[PAIR][0][1] if len(services[PAIR]) == 1 else 0
        saved = next((name for name, phone in devices.items()
                      if phone.get('network-address') in (service, f'{host}:{port}')), '')
        rows.append(dict(host=host, port=port, service=service, label=label, saved=saved,
                         pairing=pairing if pairing != port else 0))
    return sorted(rows, key=lambda row: (row['label'], row['host']))


def watch(devices):
    # D-Bus owns the subscriptions: closing the menu drops the connection and
    # the browser objects. No subprocess, timer or ADB server to leave behind.
    import avahi
    import dbus
    from dbus.mainloop.glib import DBusGMainLoop
    from gi.repository import GLib

    bus = dbus.SystemBus(mainloop=DBusGMainLoop())
    server = dbus.Interface(bus.get_object(avahi.DBUS_NAME, '/'), avahi.DBUS_INTERFACE_SERVER + '2')
    loop = GLib.MainLoop()
    bus.watch_name_owner(avahi.DBUS_NAME, lambda owner: None if owner else loop.quit())
    records = {}
    pending = {}

    def publish():
        print(json.dumps(nearby(records, devices)), flush=True)

    def removed(interface, proto, instance, kind, domain, flags):
        key = interface, kind, instance
        pending.pop(key, None)
        if records.pop(key, None):
            publish()

    def added(interface, proto, instance, kind, domain, flags):
        if (not INSTANCE.fullmatch(instance) or kind not in (PAIR, CONNECT)
                or len(pending) + len(records) >= 64):
            return
        key = interface, kind, instance
        ticket = pending[key] = object()

        def resolved(iface, protocol, name, service, zone, hostname, family, ip, port, txt, result):
            if pending.get(key) is not ticket:
                return  # Gone or replaced while address resolution was in flight.
            del pending[key]
            if port and valid_host(ip):
                records[key] = (str(ip), int(port), display_name(txt))
                publish()

        def failed(error):
            if pending.get(key) is ticket:
                del pending[key]

        server.ResolveService(interface, proto, instance, kind, domain, avahi.PROTO_INET, 0,
                              reply_handler=resolved, error_handler=failed)

    for kind in (CONNECT, PAIR):
        path = server.ServiceBrowserPrepare(avahi.IF_UNSPEC, avahi.PROTO_INET, kind, 'local', 0)
        browser = dbus.Interface(bus.get_object(avahi.DBUS_NAME, path), avahi.DBUS_INTERFACE_SERVICE_BROWSER)
        browser.connect_to_signal('ItemNew', added)
        browser.connect_to_signal('ItemRemove', removed)
        browser.connect_to_signal('Failure', lambda error: loop.quit())
        browser.Start()
    publish()
    loop.run()


def valid_host(host):
    try:
        ip = IPv4Address(str(host))
    except ValueError:
        return False
    return not (ip.is_loopback or ip.is_multicast or ip.is_unspecified or ip.is_reserved)


def identify(fields):
    address = fields['address']
    host, _, port = address.rpartition(':')
    pairing = fields.get('pairing', '')
    code = fields.get('code')
    service = fields.get('service', '')
    if not valid_host(host) or not re.fullmatch('[0-9]{1,5}', port) or not 0 < int(port) <= 65535:
        raise DeviceError('invalidConnect')
    if service and not (service.endswith('.' + CONNECT) and INSTANCE.fullmatch(service.removesuffix('.' + CONNECT))):
        raise DeviceError('invalidConnect')
    if code is not None:
        if not re.fullmatch('[0-9]{6}', code):
            raise DeviceError('invalidCode')
        if not re.fullmatch('[0-9]{1,5}', pairing) or not 0 < int(pairing) <= 65535 or int(pairing) == int(port):
            raise DeviceError('invalidPairPort')

    # Use the user's normal Android key, but neither the KVM's server nor
    # the SDK's shared server. The pairing code only travels over stdin.
    with tempfile.TemporaryDirectory(prefix='kvm-', dir=os.getenv('XDG_RUNTIME_DIR')) as tmp:
        env = dict(os.environ, ADB_SERVER_SOCKET=f'localfilesystem:{tmp}/adb.sock',
                   ADB_MDNS='0', ADB_MDNS_AUTO_CONNECT='0')
        env.pop('ADB_TRACE', None)

        def adb(*args, secret=None):
            return subprocess.run(['adb', *args], input=secret or '', env=env, timeout=8,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  text=True, errors='replace', check=True).stdout.strip()

        try:
            adb('--one-device', 'usb:0-0', 'start-server')
            if code is not None:
                result = adb('pair', f'{host}:{pairing}', secret=code + '\n')
                # Some platform-tools return success even on a rejected code.
                if 'Successfully paired to ' not in result:
                    raise DeviceError('pairFailed')
                guid = re.search(r'\[guid=([^\]]+)\]', result)
                if service and guid and service != f'{guid[1]}.{CONNECT}':
                    raise DeviceError('identityMismatch')
            adb('connect', address)
            serial = adb('-s', address, 'shell', 'getprop', 'ro.serialno')
            if not SERIAL.fullmatch(serial) or serial.lower() == 'unknown' or serial.endswith('._tcp'):
                raise DeviceError('identityFailed')
            model = adb('-s', address, 'shell', 'getprop', 'ro.product.model')
        except FileNotFoundError as error:
            raise DeviceError('noAdb') from error
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as error:
            raise DeviceError('pairFailed' if 'pair' in error.cmd else 'identityFailed') from error
        finally:
            if Path(tmp, 'adb.sock').exists():
                adb('kill-server')
    return dict(serial=serial, model=model, address=service or address, expected=fields.get('saved', ''))


if __name__ == '__main__':
    path = config_path()
    if sys.argv[1:] == ['watch']:
        watch(profiles(tomllib.loads(path.read_text()) if path.exists() else {}))
        sys.exit(1)  # The browser failed; a normal close terminates the process.
    if sys.argv[1:] != ['pair']:
        sys.exit(1)
    try:
        phone = identify(json.loads(sys.stdin.readline(4096)))
        result = settings(path, 'enroll', phone)
    except DeviceError as error:
        result = {'error': str(error)}
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError):
        result = {'error': 'settingsFailed'}
    print(json.dumps(result))

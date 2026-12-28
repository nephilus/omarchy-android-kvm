"""Edit android-kvm profiles. Never return stored serials or addresses to the menu."""

import json
import os
from pathlib import Path
import re
import sys
import tempfile
import tomllib


EDGES = ('left', 'right', 'top', 'bottom')
NAME = re.compile(r'[A-Za-z0-9_-]{1,18}')
SERIAL = re.compile(r'(?!emulator-)[A-Za-z0-9][A-Za-z0-9_.-]{0,127}')
AOA = ('vendor-id', 'width', 'height')
LEGACY = ('network-address', 'wired-serial', 'usb-aoa')


class DeviceError(ValueError):
    """A translation key, never raw device or configuration data."""


def config_path():
    base = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')
    return base / 'android-kvm/config.toml'


def detect_usb(bus=Path('/sys/bus/usb/devices')):
    # Only an explicit Detect request reads USB descriptors. No ADB or discovery daemon.
    phones = {}
    for interface in bus.glob('*:*/interface'):
        try:
            if not re.search(r'\b(adb|mtp|android)\b', interface.read_text(), re.I):
                continue
            device = bus / interface.parent.name.split(':')[0]
            serial = (device / 'serial').read_text().strip()
            vendor = (device / 'idVendor').read_text().strip()
        except (OSError, UnicodeError):
            continue  # An unplug can remove the descriptors mid-read.
        if SERIAL.fullmatch(serial) and re.fullmatch(r'[0-9a-fA-F]{4}', vendor):
            phones[device] = {'serial': serial, 'vendor': vendor}
    if len(phones) != 1:
        raise DeviceError('multipleUsb' if phones else 'noUsb')
    return next(iter(phones.values()))


def profiles(config):
    devices = config.get('devices', {})
    if devices or 'device' in config:
        if (not isinstance(devices, dict) or config.get('device') not in devices
                or any(not NAME.fullmatch(n) for n in devices)
                or config.keys() & set(LEGACY) or 'serial' in config.get('scrcpy', {})):
            raise ValueError('Invalid device selection')
        return devices

    # Give an existing single-phone setup a name without rewriting it on read.
    phone = dict(config.get('usb-aoa', {}))
    if 'wired-serial' in config:
        phone['serial'] = config['wired-serial']
    if 'network-address' in config:
        phone['network-address'] = config['network-address']
    return {'Phone': phone} if phone else {}


def menu(config):
    edge = config.get('android-edge', 'right')
    clipboard = config.get('clipboard', True)
    if edge not in EDGES or not isinstance(clipboard, bool):
        raise ValueError('Invalid KVM settings')
    devices = profiles(config)
    name = config.get('device', 'Phone' if devices else '')
    phone = devices.get(name, {})
    modes = ['off']
    if phone.get('serial'):
        modes.append('wired')
        if all(key in phone for key in AOA):
            modes.append('usb')
    if phone.get('network-address'):
        modes.append('wireless')
    wireless = [key for key, profile in devices.items() if profile.get('network-address')]
    return dict(edge=edge, clipboard=clipboard, device=name, devices=list(devices), wireless=wireless, modes=modes)


def new_phone(fields, devices, release):
    name, serial = fields['name'], fields['serial']
    if not NAME.fullmatch(name):
        raise DeviceError('invalidName')
    if any(name.lower() == old.lower() for old in devices):
        raise DeviceError('duplicateName')
    if not SERIAL.fullmatch(serial) or serial.endswith('._tcp'):
        raise DeviceError('invalidSerial')
    if any(phone.get('serial') == serial for phone in devices.values()):
        raise DeviceError('duplicateSerial')
    phone = {'serial': serial}
    address = fields.get('address', '')
    if address:
        service = re.fullmatch(r'[A-Za-z0-9_-]+\._adb-tls-connect\._tcp', address)
        endpoint = re.fullmatch(r'(?:[A-Za-z0-9][\w.-]*|\[[0-9a-fA-F:]+\]):([0-9]{1,5})', address, re.ASCII)
        if len(address) > 255 or not (service or endpoint and 0 < int(endpoint[1]) <= 65535):
            raise DeviceError('invalidAddress')
        phone['network-address'] = address
    if 'vendor' in fields or 'size' in fields:
        vendor = re.fullmatch(r'(?:0[xX])?([0-9a-fA-F]{1,4})', fields.get('vendor', ''))
        size = re.fullmatch(r'([0-9]{1,5})\s*[xX×]\s*([0-9]{1,5})', fields.get('size', ''))
        if not vendor or not int(vendor[1], 16) or not size or min(map(int, size.groups())) <= release:
            raise DeviceError('invalidAoa')
        phone.update({'vendor-id': int(vendor[1], 16), 'width': int(size[1]), 'height': int(size[2])})
    return name, phone


def without_phone(text, name, last):
    """Drop only the requested table and its target keys. Verify the result before saving."""
    section = ''
    target = f'devices.{name}' if name else 'usb-aoa'
    kept = []
    for line in text.splitlines(keepends=True):
        header = re.match(r'\s*\[([^\]]+)\]', line)
        if header:
            section = '.'.join(part.strip().strip('"\'') for part in header[1].split('.'))
            if last and section == 'devices':
                continue
        key = line.partition('=')[0].strip().strip('"\'')
        if section == target and (header or key in (*AOA, 'serial', 'network-address')):
            continue
        if not section and ((last and key == 'device') or (not name and key in LEGACY)):
            continue
        if not name and section == 'scrcpy' and key == 'serial':
            continue
        kept.append(line)
    return ''.join(kept)


def table(name, phone, newline):
    lines = ['', f'[devices.{name}]']
    for key, value in phone.items():
        literal = f'0x{value:04x}' if key == 'vendor-id' else json.dumps(value)
        lines.append(f'{key} = {literal}')
    return newline.join(lines) + newline


def enrollment(value, devices):
    """Merge by verified serial, never by model, position in the list, or IP alone."""
    serial, address = value['serial'], value['address']
    if not SERIAL.fullmatch(serial) or serial.endswith('._tcp'):
        raise DeviceError('identityFailed')
    matches = []
    for name, phone in devices.items():
        same_address = phone.get('network-address') == address
        if same_address and phone.get('serial', serial) != serial:
            raise DeviceError('identityMismatch')
        if same_address or phone.get('serial') == serial:
            matches.append(name)
    if len(matches) > 1 or (value.get('expected') and matches != [value['expected']]):
        raise DeviceError('identityMismatch')
    if matches:
        name = matches[0]
        return name, devices[name] | {'serial': serial, 'network-address': address}

    base = re.sub(r'[^a-zA-Z0-9_-]+', '-', value['model']).strip('-_')[:18] or 'Android'
    name = base
    taken = {key.lower() for key in devices}
    number = 1
    while name.lower() in taken:
        number += 1
        suffix = f'-{number}'
        name = base[:18 - len(suffix)] + suffix
    return new_phone(dict(name=name, serial=serial, address=address), devices, 0)


def edit_profiles(text, config, action, value, newline):
    devices = profiles(config)
    selected = config.get('device', 'Phone' if devices else '')
    if action == 'remove':
        if value not in devices:
            raise ValueError('Unknown device')
        if value == selected and len(devices) > 1:
            raise DeviceError('selectFirst')
    else:
        if action == 'enroll':
            name, phone = enrollment(value, devices)
            if phone == devices.get(name):
                return text, name
        else:
            name, phone = new_phone(value, devices, config.get('release-pixels', 4))
        if selected and selected != name and not devices[selected].get('serial'):
            raise DeviceError('missingSerial')

    named = 'device' in config
    if not named and devices:
        # Migrate only on an explicit edit, never switch targets.
        old = devices[selected]
        scrcpy = config.get('scrcpy', {})
        if 'serial' in scrcpy and scrcpy['serial'] not in (old.get('serial'), old.get('network-address')):
            raise ValueError('Ambiguous scrcpy target')
        scrcpy.pop('serial', None)
        for key in LEGACY:
            config.pop(key, None)
        text = without_phone(text, None, False)
        if action != 'remove' and name != selected:
            text += table(selected, old, newline)

    if action != 'remove':
        if not named:
            config['device'] = selected or name
            text = f'device = "{config["device"]}"{newline}' + text
        elif name in devices:
            text = without_phone(text, name, False)
        devices[name] = phone
        config['devices'] = devices
        return text + table(name, phone, newline), name

    if named:
        del devices[value]
        text = without_phone(text, value, not devices)
        if not devices:
            del config['device'], config['devices']
    return text, None


def settings(path, key=None, value=None):
    path = path.resolve()
    text = path.read_bytes().decode() if path.exists() else ''
    config = tomllib.loads(text)
    current = menu(config)
    if key is None:
        return current

    newline = '\r\n' if '\r\n' in text else '\n'
    if key in ('add', 'remove', 'enroll'):
        updated_text, saved = edit_profiles(text, config, key, value, newline)
        if key == 'enroll' and updated_text == text:
            return current | {'saved': saved}
        text = updated_text
    else:
        if key == 'connect':
            if value not in current['wireless']:
                raise DeviceError('invalidConnect')
            key = 'device'
        if key == 'clipboard' and value in ('true', 'false'):
            value = value == 'true'
            old, new = r'(?:true|false)', json.dumps(value)
        elif ((key == 'android-edge' and value in EDGES)
              or (key == 'device' and value in current['devices'])):
            old, new = r'''(["'])[\w-]+\2''', rf'\g<2>{value}\g<2>'
        else:
            raise ValueError('Invalid KVM preference')
        if current[{'android-edge': 'edge'}.get(key, key)] == value:
            return current
        if key in config:
            text = re.sub(
                rf'''(?m)^([ \t]*["']?{key}["']?[ \t]*=[ \t]*){old}''',
                rf'\g<1>{new}', text, count=1,
            )
        else:
            text = f'{key} = {json.dumps(value)}{newline}{text}'
        config[key] = value

    # A matching line could be inside a multiline string. Never change other data.
    updated = tomllib.loads(text)
    if updated != config:
        raise ValueError('Could not safely update KVM settings')
    result = menu(updated)
    if key == 'enroll':
        result['saved'] = saved
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with tmp:
            tmp.write(text.encode())
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return result


if __name__ == '__main__':
    path = config_path()
    try:
        if sys.argv[1:] == ['detect']:
            result = detect_usb()
        elif sys.argv[1:] == ['add']:
            result = settings(path, 'add', json.loads(sys.stdin.readline(4096)))
        else:
            result = settings(path, *sys.argv[1:])
    except DeviceError as error:
        result = {'error': str(error)}
    except (ValueError, OSError, KeyError, TypeError):
        sys.exit(1)
    print(json.dumps(result))

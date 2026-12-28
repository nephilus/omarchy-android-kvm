# Android KVM for Omarchy

Share your laptop's keyboard and mouse with an Android phone. Click the phone
icon in the Omarchy bar to choose the connection mode and the screen edge that
leads to your phone.

## Install

The widget controls `android-kvm.service`. Use the
[Linux x86-64 release of the Android KVM fork](https://github.com/nephilus/android-kvm/releases/latest),
not the upstream daemon. No Rust toolchain or source checkout is needed.
Install Python 3.11 or newer. ADB modes also need
`adb`, `scrcpy` and `wl-clipboard` for text sharing on Wayland.
For automatic wireless discovery, install `avahi`, `python-dbus` and
`python-gobject` and make sure `avahi-daemon.service` is running. USB and
manual entry don't require Avahi.

1. [Install the daemon, updater and user service](https://github.com/nephilus/android-kvm/blob/feat/usb-aoa-fallback/README.md#install-on-omarchy).
2. Install the widget and choose where it appears on the bar:

   ```sh
   omarchy plugin add https://github.com/nephilus/omarchy-android-kvm.git --enable
   ```

3. Open the phone icon → **Manage devices**. An existing single phone appears
   as **Phone**. For USB, choose **Add manually**. For wireless, [pair over Wi-Fi](#pair-over-wi-fi).

## Phone position

Choose **← Left**, **↑ Above**, **↓ Below** or **→ Right** under **Phone position**.
The highlighted arrow shows the current setting. The default is **Right**.

If your phone sits on the left, select **←**. Push the pointer past the
laptop's left edge to control the phone. Push back through the phone's right
edge to return.

The widget saves `android-edge` in `~/.config/android-kvm/config.toml`. Changing
position briefly restarts an active KVM in the same mode. If KVM is **Off**, it
stays off. The position survives restarts.

## Connection modes

| Mode | What happens |
| --- | --- |
| **USB AOA** (default) | Data cable, keyboard and mouse only. No debugging or pairing. |
| **USB ADB** | Same cable. Enable **USB debugging** and accept the laptop's RSA key on the phone. |
| **Wireless ADB** | Enable **Wireless debugging** and pair the laptop with that phone once. |
| **Off** | Stop edge capture and the KVM's private ADB server. |

The KVM never switches links on its own. Unavailable modes are dimmed.
**USB AOA** and **Off** stop KVM's ADB server, not other ADB servers or the
phone's debugging switches. If a separate ADB server already owns the USB
interface, release it before selecting USB ADB.

### Share clipboard

In either ADB mode, **Share clipboard** is on by default. Copy text on Android
while controlling it, then paste on the laptop. In the other direction, copy
on the laptop and press **Ctrl+V** while controlling Android. Nothing is sent
just by crossing the edge. Only plain text fits this link (under 256 KiB).
Clipboard history can retain passwords and codes. Turn off **Share clipboard**
to keep both clipboards separate. This preference applies to all devices.

## Manage devices

Open the phone icon → **Manage devices**. The checkmark marks the selected
phone. Select another name to switch. KVM keeps the current connection mode
if supported, otherwise it turns **Off**. If already off, it stays off.

### Pair over Wi-Fi

**Pair opens the code field on the laptop. It cannot open the pairing
screen on Android.** If the widget says **Waiting for pairing screen…**,
open the code screen on the phone in step 3.

1. **Phone:** Connect to the same Wi-Fi as the laptop. Open **Developer
   options → Wireless debugging**, turn it on and note the IP address.
2. **Laptop:** In **Manage devices → Available devices**, click **Pair**
   beside the matching IP address. The phone may be listed as **Android**.
3. **Phone:** Tap **Pair device with pairing code** on the Wireless debugging
   screen. Leave the dialog open.
4. **Laptop:** Enter the six digits in the widget and click **Pair** to save
   the phone. No terminal or QR code is needed.

Pairing doesn't switch devices or modes. The first saved phone is selected
automatically. Pairing a known phone updates its profile and keeps its USB
settings.

### Connect or reconnect

With **Wireless debugging** on, open **Manage devices → My devices** and
click **Connect** next to the phone. Cross the configured screen edge to
control it. You don't need another code while Android trusts the laptop.

- **Already paired but not listed under My devices?** Select the phone under
  **Available devices** and click **Already paired? Save phone**.
- **Android forgot the laptop?** Open **Pair device with pairing code** on
  the phone, then click **Pair again** under **Available devices**.

The widget listens for local IPv4 mDNS announcements only while the list
or wireless pairing screen is open. Discovery doesn't start ADB or probe
each phone. Pairing uses a temporary private ADB server, checks the phone's
serial and saves the connection service, not the pairing port or code.

### If the phone doesn't appear

If multicast is blocked, choose **Add manually → Pair by address**.
Use the IP and **connection port** from the main Wireless debugging screen,
then the separate **pairing port** and code from the pairing dialog. Both
devices must be able to reach each other. If the IP or connection port
changes, repeat with **Already paired? Save phone** to update it.

### Add USB or an existing profile

Choose **Add manually** to save a profile without changing modes.

- Choose a short name (letters A–Z, digits, `_` or `-`, up to 18 characters).
  Enter the serial from **About phone**, or plug in one unlocked phone and
  click **Detect**. This reads USB descriptors once, without starting ADB.
  If detection fails, try **File transfer** or enter the details manually.
- For **USB AOA**, enable it and enter the display size in pixels, e.g.
  `1080x2400`. Detect fills the USB vendor ID; you can also enter the four
  hex digits before the colon in `lsusb` (e.g. `04e8`).
- For an already paired phone, optionally enter the connection address or
  `_adb-tls-connect._tcp` service name. Leave it blank for USB only.

### Remove or unpair

**Remove:** Click **−** next to the phone, then **Remove**. Select a different
phone first if removing the active one from a list. Removing the last phone
stops KVM. No other phone takes over automatically.

**Unpair:** Removing a local profile does not revoke trust. On Android, go to
**Wireless debugging → Paired devices → laptop → Forget**. For USB, **Revoke
USB debugging authorizations** forgets all computers on that phone. USB AOA
has no pairing to revoke.

Profiles live in `~/.config/android-kvm/config.toml`. Adding a second phone
converts the original single-phone settings to a named **Phone** profile.
For a wireless-only legacy setup, add `wired-serial` for the existing phone
before adding another. See the [configuration example](https://github.com/nephilus/android-kvm/blob/feat/usb-aoa-fallback/README.md#multiple-phones).

## Update

```sh
android-kvm-update
omarchy plugin update nephilus.android-kvm
```

The first command verifies and installs the latest daemon release. Return
control to the laptop first. If the binary changes, KVM restarts in the same
mode or stays **Off**. The second command updates just the widget. If you're
using a source build, [migrate to the binary release](https://github.com/nephilus/android-kvm/blob/feat/usb-aoa-fallback/README.md#install-on-omarchy)
before using `android-kvm-update`.

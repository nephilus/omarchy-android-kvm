# Android KVM for Omarchy

Share your laptop's keyboard and mouse with an Android phone. Click the phone
icon in the Omarchy bar to choose the connection mode and the screen edge that
leads to your phone.

## Install

The widget controls `android-kvm.service`. It needs the
[`feat/usb-aoa-fallback` branch of the Android KVM fork](https://github.com/nephilus/android-kvm/tree/feat/usb-aoa-fallback),
not the upstream daemon. The position selector requires Python 3.11 or newer.

1. [Configure USB AOA](https://github.com/nephilus/android-kvm/blob/feat/usb-aoa-fallback/README.md#usb-without-debugging)
   for your phone. Add `network-address` only if you want wireless control.
2. [Set up the user service and Omarchy drop-in](https://github.com/nephilus/android-kvm/blob/feat/usb-aoa-fallback/README.md#omarchy-bar-widget).
3. Install the widget and choose where it appears on the bar:

   ```sh
   omarchy plugin add https://github.com/nephilus/omarchy-android-kvm.git --enable
   ```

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
| **USB only** (default) | Uses a USB data cable. No USB debugging, ADB or scrcpy required. |
| **Auto (USB first)** | Tries USB each time you cross the edge, then the configured wireless phone if USB is unavailable. |
| **Wireless only** | Uses wireless ADB and skips USB. |
| **Off** | Stops the service so crossing the edge does nothing. |

For **Auto** and **Wireless only**, pair the phone with ADB first and enable
**Wireless debugging** on Android. Switching to **USB only** or **Off** stops
the KVM's own ADB server without changing the phone's debugging setting.

Modes do not time out. Starting the service outside the widget defaults to
**USB only**.

## Update

```sh
omarchy plugin update nephilus.android-kvm
```

This updates the widget, not the daemon. If the old menu still appears, run
`omarchy restart shell` to reload it.

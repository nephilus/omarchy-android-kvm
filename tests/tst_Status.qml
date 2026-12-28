import QtTest
import "../Status.js" as Status

TestCase {
  name: "KvmStatus"

  function test_selected_transport_keeps_its_checkmark_during_control() {
    compare(Status.decode("wired"), { mode: "wired", label: "wired" })
    compare(Status.decode("usb usb\n"), { mode: "usb", label: "usingUsb" })
    compare(Status.decode("wired adb"), { mode: "wired", label: "usingWired" })
    compare(Status.decode("wireless adb"), { mode: "wireless", label: "usingWireless" })
  }

  function test_unknown_or_markup_status_cannot_reach_the_tooltip() {
    const markup = '<img src="https://example.invalid/tracker">'
    for (const value of ["", markup, "usb " + markup, "auto", "auto adb", "wired usb", "usb adb"]) {
      compare(Status.decode(value), { mode: "off", label: "off" })
    }
  }
}

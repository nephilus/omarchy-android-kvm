import QtTest
import "../Status.js" as Status

TestCase {
  name: "KvmStatus"

  function test_auto_keeps_its_checkmark_while_reporting_the_actual_link() {
    compare(Status.decode("auto"), { mode: "auto", label: "auto" })
    compare(Status.decode("auto usb\n"), { mode: "auto", label: "usingUsb" })
    compare(Status.decode("auto adb"), { mode: "auto", label: "usingWireless" })
  }

  function test_unknown_or_markup_status_cannot_reach_the_tooltip() {
    const markup = '<img src="https://example.invalid/tracker">'
    for (const value of ["", markup, "usb " + markup, "auto adb\n" + markup, "usb adb"]) {
      compare(Status.decode(value), { mode: "off", label: "off" })
    }
  }
}

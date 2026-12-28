// Never forward file contents to a shared tooltip or translation lookup.
function decode(text) {
  const line = text.trim()
  switch (line) {
  case "usb":
  case "wired":
  case "wireless":
    return { mode: line, label: line }
  case "usb usb": return { mode: "usb", label: "usingUsb" }
  case "wired adb": return { mode: "wired", label: "usingWired" }
  case "wireless adb": return { mode: "wireless", label: "usingWireless" }
  default: return { mode: "off", label: "off" }
  }
}

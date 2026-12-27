// Never forward file contents to a shared tooltip or translation lookup.
function decode(text) {
  const line = text.trim()
  switch (line) {
  case "usb":
  case "auto":
  case "wireless":
    return { mode: line, label: line }
  case "usb usb": return { mode: "usb", label: "usingUsb" }
  case "auto usb": return { mode: "auto", label: "usingUsb" }
  case "auto adb": return { mode: "auto", label: "usingWireless" }
  case "wireless adb": return { mode: "wireless", label: "usingWireless" }
  default: return { mode: "off", label: "off" }
  }
}

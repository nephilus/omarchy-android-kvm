import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Status.js" as Status

BarWidget {
  id: root
  moduleName: "nephilus.android-kvm"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  readonly property string runtimeDir: Quickshell.env("XDG_RUNTIME_DIR")
  readonly property var modes: ["usb", "wired", "wireless", "off"]
  readonly property bool editable: !root.busy && !settings.running && !settings.failed
  property bool managing: false
  property string pendingRemoval: ""
  property var status: Status.decode("")
  property bool popupOpen: false
  property bool busy: false
  property bool failed: false

  onPopupOpenChanged: {
    managing = false
    if (popupOpen && !busy && !settings.running) settings.run()
  }

  function close() { popupOpen = false }

  function choose(mode) {
    if (busy || !modes.includes(mode) || !settings.data.modes.includes(mode)) return
    if (mode === status.mode && !failed) return close()
    applyMode(mode)
  }

  function removeDevice(name) {
    if (name === settings.data.device && status.mode !== "off") {
      // Don't leave a running daemon controlling a phone we've forgotten.
      pendingRemoval = name
      applyMode("off")
    } else {
      settings.run("remove", name)
    }
  }

  function applyMode(mode) {
    busy = true
    failed = false
    if (mode === "off") {
      control.exec(["systemctl", "--user", "stop", "android-kvm.service"])
    } else {
      request.setText("ANDROID_KVM_MODE=" + mode + "\n")
    }
  }

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  // Read on opening, not on a timer. The daemon reads this same file at startup.
  Process {
    id: settings
    readonly property string helper: decodeURIComponent(String(Qt.resolvedUrl("settings.py")).replace(/^file:\/\//, ""))
    readonly property string wirelessHelper: decodeURIComponent(String(Qt.resolvedUrl("wireless.py")).replace(/^file:\/\//, ""))
    readonly property var unavailable: ({ edge: "", device: "", devices: [], wireless: [], clipboard: false, modes: ["off"] })
    property var data: unavailable
    property string action: ""
    property string input: ""
    property bool failed: false
    stdinEnabled: true
    stdout: StdioCollector { id: result; waitForEnd: true }

    function run(key = "", value = "") {
      if (running || root.busy) return
      action = key
      failed = false
      const args = key === "pair" ? ["python3", "-BEs", wirelessHelper] : ["python3", "-I", helper]
      if (key) args.push(key)
      // Keep the pairing code and profile details off the command line.
      if (key === "add" || key === "pair") input = JSON.stringify(value)
      else if (value) args.push(value)
      exec(args)
    }

    onStarted: {
      if (input) write(input + "\n")
      input = ""
    }

    onExited: function(code, exitStatus) {
      input = ""
      failed = code !== 0 || exitStatus !== 0
      if (failed) {
        data = unavailable
        root.managing = false
        return
      }
      const response = JSON.parse(result.text)
      if (response.error || action === "detect") {
        if (manager.item) manager.item.receive(response)
        return
      }
      data = response
      if (action === "add" || action === "remove" || action === "pair") {
        if (manager.item) manager.item.showList(response.saved || "")
        return
      }
      if (action === "connect") return root.applyMode("wireless")
      if (!action) return
      const mode = root.status.mode
      if (mode === "off") root.close()
      else root.applyMode(data.modes.includes(mode) ? mode : "off")
    }
  }

  FileView {
    id: current
    path: root.runtimeDir + "/android-kvm.status"
    watchChanges: true
    printErrors: false
    onFileChanged: reload()
    onLoaded: root.status = Status.decode(text())
    onLoadFailed: root.status = Status.decode("")
  }

  FileView {
    id: request
    // The service consumes this file. Unload it so an identical next request is written.
    path: root.busy ? root.runtimeDir + "/android-kvm.mode" : ""
    preload: false
    atomicWrites: true
    printErrors: false
    onSaved: {
      if (root.failed) root.busy = false
      else manualStart.running = true
    }
    onSaveFailed: { root.failed = true; root.busy = false }
  }

  // Manual mode changes shouldn't exhaust systemd's crash-loop limit.
  Process {
    id: manualStart
    command: ["systemctl", "--user", "reset-failed", "android-kvm.service"]
    onExited: control.exec(["systemctl", "--user", "restart", "android-kvm.service"])
  }

  Process {
    id: control
    onExited: function(code, exitStatus) {
      current.reload()
      const remove = root.pendingRemoval
      root.pendingRemoval = ""
      if (code !== 0 || exitStatus !== 0) {
        root.failed = true
        request.setText("") // Don't leave wireless enabled for a future start.
        return
      }
      root.busy = false
      if (remove) settings.run("remove", remove)
      else root.close()
    }
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.status.mode === "off" ? "󰄢" : root.status.mode === "wireless" ? "󰠕"
        : root.status.mode === "wired" ? "󰄜" : "󰄡"
    active: root.status.label !== root.status.mode
    activeColor: Commons.Color.accent
    dimmed: root.status.mode === "off" || root.busy
    tooltipText: strings.t("tooltip").arg(strings.t(root.status.label))
    onPressed: root.popupOpen = !root.popupOpen
  }

  KeyboardPanel {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(root.managing ? 340 : 260))
    contentHeight: popup.fittedContentHeight(column.implicitHeight)
    focusTarget: column

    Column {
      id: column
      width: parent.width
      spacing: Style.space(4)
      Keys.onEscapePressed: {
        if (manager.item) manager.item.back()
        else root.close()
      }

      Loader {
        id: manager
        width: parent.width
        active: root.managing
        visible: active
        sourceComponent: DeviceMenu {
          dataModel: settings.data
          catalog: strings
          wirelessHelper: settings.wirelessHelper
          status: root.status
          enabled: root.editable
          onDismissed: {
            root.managing = false
            column.forceActiveFocus()
          }
          onRequest: (action, value) => settings.run(action, value)
          onRemoval: name => root.removeDevice(name)
        }
      }

      Text {
        visible: !root.managing
        width: parent.width
        leftPadding: Style.spacing.controlPaddingX
        textFormat: Text.PlainText
        text: strings.t("title")
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.subtitle
        font.bold: true
      }

      Repeater {
        model: root.managing ? [] : root.modes
        delegate: PopupMenuRow {
          required property string modelData
          text: strings.t(modelData)
          checked: root.status.mode === modelData
          enabled: !root.busy && !settings.running && settings.data.modes.includes(modelData)
          opacity: enabled || settings.running ? 1 : 0.4
          onTriggered: root.choose(modelData)
        }
      }

      Toggle {
        visible: !root.managing && (root.status.mode === "wired" || root.status.mode === "wireless")
        width: parent.width
        height: Style.spacing.popupRowHeight + Style.space(8)
        enabled: root.editable
        label: strings.t("clipboard")
        checked: settings.data.clipboard
        foreground: Commons.Color.popups.text
        titleSize: Style.font.body
        onClicked: settings.run("clipboard", checked ? "false" : "true")
      }

      PanelSeparator {
        visible: !root.managing
        foreground: Commons.Color.popups.text
      }

      PanelSectionHeader {
        visible: !root.managing
        leftPadding: Style.spacing.controlPaddingX
        foreground: Commons.Color.popups.text
        text: strings.t("position")
      }

      ButtonGroup {
        visible: !root.managing
        anchors.horizontalCenter: parent.horizontalCenter
        enabled: root.editable && settings.data.edge !== ""
        foreground: Commons.Color.popups.text
        background: "transparent"
        fontSize: Style.font.icon
        value: settings.data.edge
        options: [
          { value: "left", label: "←", tooltip: strings.t("left") },
          { value: "top", label: "↑", tooltip: strings.t("top") },
          { value: "bottom", label: "↓", tooltip: strings.t("bottom") },
          { value: "right", label: "→", tooltip: strings.t("right") }
        ]
        onChanged: function(edge) {
          if (edge !== settings.data.edge) settings.run("android-edge", edge)
        }
      }

      PanelSeparator {
        visible: !root.managing
        foreground: Commons.Color.popups.text
      }

      PopupMenuRow {
        visible: !root.managing
        enabled: root.editable
        text: strings.t("manage")
        submenu: true
        onTriggered: root.managing = true
      }

      Text {
        visible: root.failed || settings.failed
        width: parent.width
        leftPadding: Style.spacing.controlPaddingX
        rightPadding: leftPadding
        textFormat: Text.PlainText
        wrapMode: Text.WordWrap
        text: strings.t(settings.failed ? "settingsFailed" : "failed")
        color: Commons.Color.urgent
        font.family: Style.font.family
        font.pixelSize: Style.font.body
      }
    }
  }
}

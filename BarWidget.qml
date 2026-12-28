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
  readonly property var modes: ["usb", "auto", "wireless", "off"]
  property var status: Status.decode("")
  property bool popupOpen: false
  property bool busy: false
  property bool failed: false

  onPopupOpenChanged: if (popupOpen && !position.running) position.run("")

  function close() { popupOpen = false }

  function choose(mode) {
    if (busy || !modes.includes(mode)) return
    if (mode === status.mode && !failed) return close()
    applyMode(mode)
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
    id: position
    readonly property string helper: decodeURIComponent(String(Qt.resolvedUrl("position.py")).replace(/^file:\/\//, ""))
    property string edge: ""
    property bool saving: false
    property bool failed: false
    stdout: StdioCollector { id: result }

    function run(value) {
      saving = value !== ""
      failed = false
      const args = ["python3", "-I", helper]
      if (saving) args.push(value)
      exec(args)
    }

    onExited: function(code, exitStatus) {
      failed = code !== 0 || exitStatus !== 0
      if (failed) {
        if (!saving) edge = ""
        return
      }
      edge = result.text.trim()
      if (!saving) return
      if (root.status.mode === "off") root.close()
      else root.applyMode(root.status.mode)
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
      if (code !== 0 || exitStatus !== 0) {
        root.failed = true
        request.setText("") // Don't leave wireless enabled for a future start.
        return
      }
      root.busy = false
      root.close()
    }
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.status.mode === "off" ? "󰄢" : root.status.mode === "wireless" ? "󰠕"
        : root.status.mode === "auto" ? "󰄜" : "󰄡"
    active: root.status.label !== root.status.mode
    activeColor: Commons.Color.accent
    dimmed: root.status.mode === "off" || root.busy
    tooltipText: strings.t("tooltip").arg(strings.t(root.status.label))
    onPressed: root.popupOpen = !root.popupOpen
  }

  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(240))
    contentHeight: popup.fittedContentHeight(column.implicitHeight)

    Column {
      id: column
      width: parent.width
      spacing: Style.space(4)

      Text {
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
        model: root.modes
        delegate: PopupMenuRow {
          required property string modelData
          text: strings.t(modelData)
          checked: root.status.mode === modelData
          enabled: !root.busy && !position.running
          onTriggered: root.choose(modelData)
        }
      }

      PanelSeparator { foreground: Commons.Color.popups.text }

      PanelSectionHeader {
        leftPadding: Style.spacing.controlPaddingX
        foreground: Commons.Color.popups.text
        text: strings.t("position")
      }

      ButtonGroup {
        anchors.horizontalCenter: parent.horizontalCenter
        enabled: !root.busy && !position.running && position.edge !== ""
        foreground: Commons.Color.popups.text
        background: "transparent"
        fontSize: Style.font.icon
        value: position.edge
        options: [
          { value: "left", label: "←", tooltip: strings.t("left") },
          { value: "top", label: "↑", tooltip: strings.t("top") },
          { value: "bottom", label: "↓", tooltip: strings.t("bottom") },
          { value: "right", label: "→", tooltip: strings.t("right") }
        ]
        onChanged: function(edge) {
          if (edge !== position.edge) position.run(edge)
        }
      }

      Text {
        visible: root.failed || position.failed
        width: parent.width
        leftPadding: Style.spacing.controlPaddingX
        rightPadding: leftPadding
        textFormat: Text.PlainText
        wrapMode: Text.WordWrap
        text: strings.t(position.failed ? "positionFailed" : "failed")
        color: Commons.Color.urgent
        font.family: Style.font.family
        font.pixelSize: Style.font.body
      }
    }
  }
}

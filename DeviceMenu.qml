import QtQuick
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Column {
  id: menu
  required property var dataModel
  required property var catalog
  required property string wirelessHelper
  required property var status
  property bool adding: false
  property string removing: ""
  property string errorKey: ""
  property string savedName: ""
  property var target: null
  readonly property bool listing: !adding && !removing && !target
  readonly property var nearby: discovery.item ? discovery.item.phones : []
  readonly property bool needsSelection: removing === dataModel.device && dataModel.devices.length > 1
  spacing: Style.space(6)

  signal dismissed()
  signal request(string action, var value)
  signal removal(string name)

  function back() {
    if (!enabled) return
    if (listing) dismissed()
    else showList()
  }

  function showList(name = "") {
    adding = false
    removing = ""
    target = null
    errorKey = ""
    savedName = name
    forceActiveFocus()
  }

  function pair(phone) {
    target = phone
    adding = false
    errorKey = ""
  }

  function receive(result) {
    errorKey = result.error || ""
    if (!errorKey && form.item) {
      form.item.serial.text = result.serial
      form.item.vendor.text = result.vendor
    }
  }

  // Subscription lifetime follows the two views that can use discovery.
  Loader {
    id: discovery
    active: menu.enabled && (menu.listing || !!menu.target?.service)
    visible: false
    sourceComponent: Process {
      id: browser
      property var phones: []
      property bool failed: false
      command: ["python3", "-BEs", menu.wirelessHelper, "watch"]
      running: true
      stdout: SplitParser {
        onRead: line => browser.phones = JSON.parse(line)
      }
      onExited: {
        phones = []
        failed = true
      }
    }
  }

  component Section: PanelSectionHeader {
    leftPadding: Style.spacing.controlPaddingX
    foreground: Commons.Color.popups.text
  }

  component DeviceField: TextField {
    onTextChanged: menu.errorKey = ""
  }

  component Note: Text {
    width: parent.width
    leftPadding: Style.spacing.controlPaddingX
    rightPadding: leftPadding
    textFormat: Text.PlainText
    wrapMode: Text.WordWrap
    color: Commons.Color.popups.text
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }

  Row {
    width: parent.width
    Button {
      id: backButton
      text: Commons.I18n.rightToLeft ? "›" : "‹"
      fontSize: Style.font.subtitle
      foreground: Commons.Color.popups.text
      tooltipText: menu.catalog.t("back")
      onClicked: menu.back()
    }
    Note {
      width: parent.width - backButton.width
      anchors.verticalCenter: parent.verticalCenter
      leftPadding: 0
      font.pixelSize: Style.font.subtitle
      font.bold: true
      text: menu.removing ? menu.catalog.t("removeTitle").arg(menu.removing)
          : menu.target ? menu.catalog.t("pairDevice")
          : menu.catalog.t(menu.adding ? "addDevice" : "manage")
    }
  }

  Note {
    visible: menu.listing && !!menu.savedName
    text: menu.catalog.t("saved").arg(menu.savedName)
    color: Commons.Color.accent
  }
  Section {
    visible: menu.listing && menu.dataModel.devices.length > 0
    text: menu.catalog.t("mine")
  }

  ListView {
    visible: menu.listing
    width: parent.width
    height: Math.min(count, 5) * Style.spacing.popupRowHeight
    clip: true
    model: menu.dataModel.devices
    delegate: Row {
      id: entry
      required property string modelData
      width: ListView.view.width
      height: Style.spacing.popupRowHeight
      PopupMenuRow {
        width: parent.width - minus.width - (connectButton.visible ? connectButton.width : 0)
        text: entry.modelData
        checked: entry.modelData === menu.dataModel.device
        onTriggered: {
          if (checked) menu.dismissed()
          else menu.request("device", entry.modelData)
        }
      }
      Button {
        id: connectButton
        visible: menu.dataModel.wireless.includes(entry.modelData)
        height: parent.height
        readonly property bool controlling: entry.modelData === menu.dataModel.device && menu.status.label === "usingWireless"
        enabled: !controlling
        text: menu.catalog.t(controlling ? "active" : "connect")
        foreground: Commons.Color.accent
        focusable: true
        onClicked: menu.request("connect", entry.modelData)
      }
      Button {
        id: minus
        height: parent.height
        text: "−"
        tooltipText: menu.catalog.t("remove")
        foreground: Commons.Color.popups.text
        onClicked: menu.removing = entry.modelData
      }
    }
  }

  PanelSeparator {
    visible: menu.listing && menu.dataModel.devices.length > 0
    foreground: Commons.Color.popups.text
  }

  Section {
    visible: menu.listing
    text: menu.catalog.t("available")
  }
  ListView {
    id: available
    visible: menu.listing && count > 0
    width: parent.width
    height: Math.min(count, 4) * Style.spacing.popupRowHeight
    clip: true
    model: menu.nearby.filter(phone => !phone.saved || (phone.pairing && phone.saved !== menu.savedName))
    delegate: Row {
      id: candidate
      required property var modelData
      width: ListView.view.width
      height: Style.spacing.popupRowHeight
      Button {
        width: parent.width - pairButton.width
        height: parent.height
        leftAlign: true
        text: menu.catalog.t("phoneAt").arg(candidate.modelData.saved || candidate.modelData.label).arg(candidate.modelData.host)
        foreground: Commons.Color.popups.text
        onClicked: menu.pair(candidate.modelData)
      }
      Button {
        id: pairButton
        height: parent.height
        text: menu.catalog.t(candidate.modelData.saved ? "pairAgain" : "pair")
        foreground: Commons.Color.accent
        focusable: true
        onClicked: menu.pair(candidate.modelData)
      }
    }
  }
  Note {
    visible: menu.listing && !available.count
    text: menu.catalog.t(discovery.item?.failed ? "browseFailed" : "scanning")
    opacity: 0.75
  }
  PanelSeparator {
    visible: menu.listing
    foreground: Commons.Color.popups.text
  }
  PopupMenuRow {
    visible: menu.listing
    text: menu.catalog.t("addDevice")
    submenu: true
    onTriggered: menu.adding = true
  }

  Loader {
    width: parent.width
    visible: active
    active: !!menu.target
    sourceComponent: Column {
      id: pairing
      spacing: menu.spacing
      readonly property bool manual: !menu.target?.service
      // Resolve the selected service again on every change. Android opens a
      // different port each time the pairing dialog appears.
      readonly property var phone: menu.nearby.find(p => p.service === menu.target?.service && p.host === menu.target?.host)
      readonly property string address: manual ? endpoint.text.trim() : phone ? phone.host + ":" + phone.port : ""
      readonly property string port: manual ? pairPort.text : phone?.pairing ? String(phone.pairing) : ""
      Component.onCompleted: (manual ? endpoint : code).forceActiveFocus()

      function submit(trusted) {
        if (!menu.enabled || !address || (!trusted && (!port || !code.acceptableInput))) return
        const details = { address: address, service: menu.target.service || "", saved: menu.target.saved || "" }
        if (!trusted) {
          details.code = code.text
          details.pairing = port
        }
        code.clear()
        menu.errorKey = ""
        menu.request("pair", details)
      }

      Note {
        visible: !pairing.manual
        text: menu.catalog.t("phoneAt").arg(menu.target?.saved || menu.target?.label || "").arg(menu.target?.host || "")
        color: Commons.Color.accent
      }
      Note {
        text: menu.catalog.t(pairing.manual ? "manualHint" : "pairHint")
      }
      DeviceField {
        id: endpoint
        visible: pairing.manual
        width: parent.width
        placeholderText: menu.catalog.t("connectAddress")
        maximumLength: 21
        onAccepted: pairPort.forceActiveFocus()
      }
      DeviceField {
        id: pairPort
        visible: pairing.manual
        width: parent.width
        placeholderText: menu.catalog.t("pairPort")
        maximumLength: 5
        validator: RegularExpressionValidator { regularExpression: /[0-9]{1,5}/ }
        onAccepted: code.forceActiveFocus()
      }
      DeviceField {
        id: code
        width: parent.width
        placeholderText: menu.catalog.t("code")
        password: true
        passwordMaskDelay: 0
        font.letterSpacing: text.length ? Math.round(Style.font.body * 0.25) : 0
        maximumLength: 6
        inputMethodHints: Qt.ImhDigitsOnly | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
        validator: RegularExpressionValidator { regularExpression: /[0-9]{6}/ }
        onAccepted: pairing.submit(false)
      }
      Button {
        width: parent.width
        enabled: !!pairing.address && !!pairing.port && code.acceptableInput
        text: menu.catalog.t(!menu.enabled ? "verifying" : !pairing.manual && !pairing.port ? "waiting" : "pair")
        opacity: enabled ? 1 : 0.6
        foreground: Commons.Color.accent
        focusable: true
        bordered: true
        onClicked: pairing.submit(false)
      }
      Button {
        width: parent.width
        visible: menu.enabled && !code.text && !menu.target?.saved
        enabled: !!pairing.address
        opacity: enabled ? 1 : 0.6
        text: menu.catalog.t("alreadyPaired")
        foreground: Commons.Color.popups.text
        focusable: true
        onClicked: pairing.submit(true)
      }
    }
  }

  // Destroy the input fields, including their undo history, when leaving Add.
  Loader {
    id: form
    width: parent.width
    visible: active
    active: menu.adding
    sourceComponent: Column {
      property alias serial: serialField
      property alias vendor: vendorField
      spacing: menu.spacing
      Component.onCompleted: nameField.forceActiveFocus()

      PopupMenuRow {
        text: menu.catalog.t("byAddress")
        submenu: true
        onTriggered: menu.pair({})
      }
      PanelSeparator {
        foreground: Commons.Color.popups.text
      }

      DeviceField {
        id: nameField
        width: parent.width
        placeholderText: menu.catalog.t("name")
        maximumLength: 18
        onAccepted: serialField.forceActiveFocus()
      }
      Row {
        width: parent.width
        spacing: menu.spacing
        DeviceField {
          id: serialField
          width: parent.width - detect.width - parent.spacing
          placeholderText: menu.catalog.t("serial")
          maximumLength: 128
          onAccepted: address.forceActiveFocus()
        }
        Button {
          id: detect
          height: serialField.height
          text: menu.catalog.t("detect")
          tooltipText: menu.catalog.t("detectHint")
          foreground: Commons.Color.popups.text
          bordered: true
          focusable: true
          onClicked: menu.request("detect", "")
        }
      }
      DeviceField {
        id: address
        width: parent.width
        maximumLength: 255
        placeholderText: menu.catalog.t("address")
      }
      Note {
        visible: address.activeFocus
        text: menu.catalog.t("addressHint")
        font.pixelSize: Style.font.caption
        opacity: 0.8
      }
      Toggle {
        id: aoa
        width: parent.width
        height: Style.spacing.popupRowHeight + Style.space(8)
        label: menu.catalog.t("usb")
        foreground: Commons.Color.popups.text
        titleSize: Style.font.body
        onClicked: {
          checked = !checked
          menu.errorKey = ""
        }
      }
      Row {
        visible: aoa.checked
        width: parent.width
        spacing: menu.spacing
        DeviceField {
          id: vendorField
          width: (parent.width - parent.spacing) / 2
          maximumLength: 6
          placeholderText: menu.catalog.t("vendor")
          onAccepted: sizeField.forceActiveFocus()
        }
        DeviceField {
          id: sizeField
          width: vendorField.width
          maximumLength: 17
          placeholderText: menu.catalog.t("size")
        }
      }
      Button {
        width: parent.width
        text: menu.catalog.t("save")
        focusable: true
        bordered: true
        foreground: Commons.Color.accent
        onClicked: {
          const phone = { name: nameField.text.trim(), serial: serialField.text.trim(), address: address.text.trim() }
          if (aoa.checked) {
            phone.vendor = vendorField.text.trim()
            phone.size = sizeField.text.trim()
          }
          menu.request("add", phone)
        }
      }
    }
  }

  Note {
    visible: !!menu.removing
    text: menu.catalog.t(menu.needsSelection ? "selectFirst" : "removeHint")
  }
  Note {
    visible: !!menu.removing && menu.dataModel.devices.length === 1
    text: menu.catalog.t("removeLast")
  }
  Button {
    visible: !!menu.removing && !menu.needsSelection
    width: parent.width
    text: menu.catalog.t("remove")
    bordered: true
    foreground: Commons.Color.urgent
    onClicked: menu.removal(menu.removing)
  }
  Note {
    visible: !!menu.errorKey
    color: Commons.Color.urgent
    text: menu.errorKey ? menu.catalog.t(menu.errorKey) : ""
  }
}

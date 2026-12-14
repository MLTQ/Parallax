import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts

ApplicationWindow {
    id: win
    width: 1120; height: 704
    minimumWidth: 880; minimumHeight: 650
    visible: true
    title: "Parallax"
    color: "#17191d"
    Material.theme: Material.Dark
    Material.accent: theme.accent
    Material.roundedScale: theme.radius
    font.family: "Inter"
    readonly property color panel: "#202227"
    readonly property color line: "#3b3d42"
    readonly property color muted: "#aaa9aa"
    readonly property color ink: "#f3eee7"
    readonly property color warm: "#edbd91"
    readonly property var s: backend.state
    readonly property bool busy: !!s.action
    property double power: 1.6
    readonly property int outputScale: backend.upscale ? 2 : 1
    property bool half: false
    property int mode: 0
    property bool quitting: false
    property double requestedTime: 3.125
    property var previousSource: ""
    onSChanged: {
        if (s.source !== undefined && String(s.source) !== String(previousSource)) {
            requestedTime = s.time
            previousSource = String(s.source)
        }
        if (s.action === "" && quitting) close()
    }
    function tc(t) {
        var sec = Math.floor(Math.max(0, t || 0))
        return String(Math.floor(sec / 60)).padStart(2, "0") + ":" + String(sec % 60).padStart(2, "0")
    }
    function fpsText() { return Number(s.fps).toLocaleString(Qt.locale(), 'f', Number.isInteger(s.fps) ? 0 : 2) }
    function startExport() { if (!busy) backend.exportVideo(power, half) }
    function doPreview() { if (!busy) backend.preview(requestedTime, power) }
    onClosing: function(close) {
        if (busy) { close.accepted = false; quitDialog.open() }
    }
    Shortcut { sequence: "Ctrl+O"; context: Qt.ApplicationShortcut; onActivated: backend.browse() }
    Shortcut { sequence: "Ctrl+Return"; context: Qt.ApplicationShortcut; onActivated: win.startExport() }
    Shortcut { sequence: "Space"; context: Qt.ApplicationShortcut; onActivated: win.doPreview() }
    Shortcut { sequence: "?"; context: Qt.ApplicationShortcut; onActivated: help.open() }
    Shortcut { sequence: "Q"; context: Qt.ApplicationShortcut; onActivated: win.close() }

    component Copy: Text {
        color: win.ink; font.family: win.font.family; font.pixelSize: 14; verticalAlignment: Text.AlignVCenter
        renderType: Text.NativeRendering
    }
    component Micro: Copy {
        font.family: "monospace"; font.pixelSize: 11; color: win.muted; font.letterSpacing: 0.7
    }
    component Rule: Rectangle { color: win.line; implicitHeight: 1; Layout.fillWidth: true }
    component Action: Button {
        id: button
        property bool primary: false
        property bool selected: false
        property bool quiet: false
        property int typeSize: 13
        hoverEnabled: true
        padding: 11; topPadding: 6; bottomPadding: 6
        leftInset: 0; rightInset: 0; topInset: 0; bottomInset: 0
        implicitHeight: 34; implicitWidth: contentItem.implicitWidth + leftPadding + rightPadding + 2
        opacity: enabled ? 1 : .48
        contentItem: Text {
            text: button.text; font.family: win.font.family; font.pixelSize: button.typeSize
            font.weight: Font.DemiBold
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
            color: button.primary ? theme.accentForeground : button.selected || button.hovered ? win.ink : "#c5c2bf"
        }
        background: Rectangle {
            radius: Math.min(5, theme.radius)
            color: button.primary ? (button.hovered ? Qt.lighter(theme.accent, 1.12) : theme.accent)
                 : button.down || button.selected ? "#44464c" : button.hovered ? "#35373c" : button.quiet ? "transparent" : "#292b31"
            border.width: button.visualFocus || (!button.quiet && !button.primary) ? 1 : 0
            border.color: button.visualFocus ? theme.accent : win.line
        }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
    }
    component Track: Slider {
        id: control
        leftPadding: 6; rightPadding: 6; implicitHeight: 26
        background: Rectangle {
            x: control.leftPadding; y: (control.height - height)/2
            width: control.availableWidth; height: 3; color: "#494a4f"
            Rectangle { width: parent.width * control.visualPosition; height: parent.height; color: win.warm }
        }
        handle: Rectangle {
            x: control.leftPadding + control.visualPosition * (control.availableWidth-width)
            y: (control.height-height)/2; width: 10; height: 15
            radius: Math.min(2, theme.radius); color: control.visualFocus ? theme.accent : "#f4dbbe"
        }
    }

    ColumnLayout {
        anchors.fill: parent; spacing: 0
        LayoutMirroring.enabled: Qt.application.layoutDirection === Qt.RightToLeft
        LayoutMirroring.childrenInherit: true
        Rectangle {
            Layout.fillWidth: true; implicitHeight: 70; color: "#1c1e22"
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 27; anchors.rightMargin: 27; spacing: 13
                Image { source: "qrc:/parallax.svg"; sourceSize: Qt.size(40,40); Layout.preferredWidth: 40; Layout.preferredHeight: 40 }
                Copy { text: "Parallax"; font.pixelSize: 23; font.weight: Font.DemiBold; font.letterSpacing: -0.8 }
                Rectangle { Layout.leftMargin: 4; Layout.rightMargin: 4; width: 1; height: 21; color: win.line }
                Copy { text: qsTr("Stereo video studio"); color: win.muted; font.pixelSize: 13 }
                Item { Layout.fillWidth: true }
                Action { text: qsTr("Shortcuts"); quiet: true; onClicked: help.open() }
                Action { text: qsTr("Open video…"); enabled: !busy; onClicked: backend.browse() }
            }
        }
        Rule {}
        RowLayout {
            Layout.fillWidth: true; Layout.fillHeight: true; spacing: 0
            ColumnLayout {
                Layout.fillWidth: true; Layout.fillHeight: true
                Layout.margins: 24; spacing: 14
                RowLayout {
                    Layout.fillWidth: true; spacing: 10
                    ColumnLayout {
                        Layout.fillWidth: true; spacing: 4
                        Micro { text: win.s.sample ? qsTr("SAMPLE FOOTAGE") : qsTr("SOURCE FOOTAGE"); color: win.warm }
                        Copy { Layout.fillWidth: true; font.pixelSize: 29; font.weight: Font.Medium; font.letterSpacing: -1.2
                               text: win.s.file; elide: Text.ElideMiddle }
                    }
                    Micro { text: qsTr("%1 FPS").arg(win.fpsText()); font.pixelSize: 12 }
                }
                Rectangle {
                    id: monitor
                    Layout.fillWidth: true; Layout.fillHeight: true; color: "#101113"
                    border.color: win.line; border.width: 1; clip: true
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 1; spacing: 0
                        Rectangle {
                            Layout.fillWidth: true; implicitHeight: 43; color: "#23252a"
                            RowLayout {
                                anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 7; spacing: 2
                                Micro { text: qsTr("MONITOR"); Layout.fillWidth: true }
                                Repeater {
                                    model: [qsTr("Source"), qsTr("Depth"), qsTr("Stereo")]
                                    Action { required property string modelData; required property int index
                                             objectName: index === 1 ? "depthTab" : ""; text: modelData; quiet: true; selected: win.mode === index; typeSize: 12
                                             implicitHeight: 27; onClicked: win.mode = index }
                                }
                            }
                        }
                        Item {
                            id: viewport
                            Layout.fillWidth: true; Layout.fillHeight: true
                            Image {
                                anchors.fill: parent
                                source: [win.s.source || "", win.s.depth || "", win.s.stereo || ""][win.mode]
                                fillMode: Image.PreserveAspectFit; cache: false; smooth: true
                            }
                            Copy {
                                anchors.centerIn: parent; visible: !String(win.s.source || "")
                                text: win.s.action === "preview" ? qsTr("Rendering frame…") : qsTr("Preview unavailable")
                                color: win.muted
                            }
                        }
                        Rectangle {
                            Layout.fillWidth: true; color: "#1c1d21"; implicitHeight: 46
                            RowLayout {
                                anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 14; spacing: 12
                                Micro { text: win.tc(win.requestedTime); color: win.ink }
                                Track {
                                    id: timeline
                                    Layout.fillWidth: true; enabled: !busy
                                    Accessible.name: qsTr("Preview time")
                                    from: 0; to: Math.max(0.001, (win.s.duration || 0) - 1/(win.s.fps || 24))
                                    value: win.requestedTime
                                    onMoved: win.requestedTime = value
                                }
                                Micro { text: win.tc(win.s.duration) }
                            }
                        }
                    }
                    DropArea {
                        anchors.fill: parent
                        onDropped: function(drop) { if (!busy && drop.hasUrls) backend.load(drop.urls[0]) }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    ColumnLayout {
                        Layout.fillWidth: true; spacing: 3
                        Copy {
                            text: qsTr("Frame preview"); font.weight: Font.DemiBold
                        }
                        Copy {
                            Layout.fillWidth: true; font.pixelSize: 12; color: win.muted; elide: Text.ElideRight
                            text: Math.abs(win.requestedTime - win.s.time) > .01 || Math.abs(win.power - win.s.strength) > .01 || backend.upscale !== win.s.previewUpscaled ? qsTr("Settings changed · render to update the preview.") : win.s.sample ? qsTr("Sintel excerpt · © Blender Foundation") : qsTr("Choose a time to inspect a frame.")
                        }
                    }
                    Action { text: qsTr("Render frame"); enabled: !busy; onClicked: win.doPreview() }
                }
            }
            Rectangle { width: 1; Layout.fillHeight: true; color: win.line }
            Rectangle {
                Layout.preferredWidth: win.width < 1000 ? 282 : 317
                Layout.fillHeight: true; color: win.panel
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 22; spacing: 10
                    Copy { text: qsTr("Stereo settings"); font.pixelSize: 21; font.weight: Font.DemiBold; font.letterSpacing: -.6 }
                    Rule {}
                    Copy { text: qsTr("Depth strength"); font.weight: Font.DemiBold }
                    RowLayout {
                        Layout.fillWidth: true
                        Track { Layout.fillWidth: true; enabled: !busy; from: 0; to: 4; stepSize: .1; value: win.power
                                Accessible.name: qsTr("Depth strength"); onMoved: win.power = value }
                        Micro { text: qsTr("%1%").arg(win.power.toLocaleString(Qt.locale(), 'f', 1)); color: win.warm; font.pixelSize: 13 }
                    }
                    Copy {
                        Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 12; color: win.muted
                        text: qsTr("Increase the distance between the two eye views for a stronger 3D effect.")
                    }
                    Rule {}
                    Copy { text: qsTr("Side-by-side layout"); font.weight: Font.DemiBold }
                    RowLayout {
                        Layout.fillWidth: true; spacing: 6
                        Action { Layout.fillWidth: true; text: qsTr("Full SBS"); selected: !win.half; enabled: !busy; onClicked: win.half = false }
                        Action { Layout.fillWidth: true; text: qsTr("Half SBS"); selected: win.half; enabled: !busy; onClicked: win.half = true }
                    }
                    Copy { Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 12; color: win.muted
                           text: win.half ? qsTr("Packs both eyes into one frame width.") : qsTr("Preserves the full width of each eye.") }
                    Rule {}
                    RowLayout {
                        Layout.fillWidth: true; spacing: 6
                        Copy { Layout.fillWidth: true; text: qsTr("AI upscaling"); font.weight: Font.DemiBold }
                        Action { text: qsTr("Off"); selected: !backend.upscale; enabled: !busy
                                 onClicked: backend.upscale = false }
                        Action { objectName: "upscale2x"; text: qsTr("2×"); selected: backend.upscale; enabled: !busy
                                 Accessible.name: qsTr("2× AI upscaling"); onClicked: backend.upscale = true }
                    }
                    Rule {}
                    GridLayout {
                        Layout.fillWidth: true; columns: 2; columnSpacing: 8; rowSpacing: 8
                        Copy { text: qsTr("Output"); color: win.muted; font.pixelSize: 12 }
                        Micro { Layout.fillWidth: true; horizontalAlignment: Text.AlignRight; objectName: "outputSize"; text: (win.s.width * win.outputScale * (win.half ? 1 : 2)) + " × " + (win.s.height * win.outputScale); color: win.ink }
                        Copy { text: qsTr("Format"); color: win.muted; font.pixelSize: 12 }
                        Micro { Layout.fillWidth: true; horizontalAlignment: Text.AlignRight; text: "MP4 / H.264"; color: win.ink }
                        Copy { text: qsTr("Audio"); color: win.muted; font.pixelSize: 12 }
                        Micro { Layout.fillWidth: true; horizontalAlignment: Text.AlignRight; text: win.s.audio ? "AAC" : qsTr("Silent"); color: win.ink }
                    }
                    Item { Layout.fillHeight: true }
                    Copy {
                        Layout.fillWidth: true; visible: !!win.s.issue
                        text: win.s.issue || ""; color: "#ffb59e"; font.pixelSize: 12
                        wrapMode: Text.Wrap; maximumLineCount: 4; elide: Text.ElideRight
                        ToolTip.visible: errHover.hovered; ToolTip.text: text; HoverHandler { id: errHover }
                    }
                    ProgressBar { Layout.fillWidth: true; visible: busy; value: win.s.progress; indeterminate: win.s.action !== "export" || win.s.progress === 0 }
                    Action { Layout.fillWidth: true; visible: !!win.s.result && !busy; text: qsTr("Play export"); onClicked: backend.openResult() }
                    Action {
                        Layout.fillWidth: true; implicitHeight: 43; primary: !busy; typeSize: 14
                        text: busy ? qsTr("Cancel") : qsTr("Export 3D video…")
                        onClicked: busy ? backend.cancel() : win.startExport()
                    }
                }
            }
        }
        Rule {}
        Rectangle {
            Layout.fillWidth: true; implicitHeight: 36; color: "#1b1d21"
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 25; anchors.rightMargin: 24; spacing: 8
                Rectangle { width: 7; height: 7; radius: 4; color: win.s.issue ? "#eb9c7f" : busy ? win.warm : "#9eb79f" }
                Copy {
                    font.pixelSize: 12
                    text: win.s.issue ? qsTr("Attention needed") : win.s.action === "export" ? qsTr("Exporting · %1%").arg(Math.floor(win.s.progress * 100))
                          : win.s.action === "inspect" ? qsTr("Reading video…") : win.s.action === "preview" ? qsTr("Rendering frame…") : win.s.notice || qsTr("Ready")
                }
                Item { Layout.fillWidth: true }
                Micro { text: (win.s.device ? win.s.device + "  /  " : "") + "Depth Anything V2 Small"; font.pixelSize: 10 }
            }
        }
    }
    Dialog {
        id: quitDialog; width: 370; anchors.centerIn: parent; modal: true; title: qsTr("Cancel processing and quit?")
        standardButtons: Dialog.Yes | Dialog.No
        onAccepted: { win.quitting = true; backend.cancel() }
    }
    Dialog {
        id: help; width: 350; anchors.centerIn: parent; modal: true; title: qsTr("Keyboard shortcuts")
        standardButtons: Dialog.Close
        contentItem: GridLayout {
            columns: 2; rowSpacing: 10; columnSpacing: 30
            Repeater {
                model: [qsTr("Open video"), "Ctrl + O", qsTr("Render frame"), "Space", qsTr("Export 3D video"), "Ctrl + Enter", qsTr("Show shortcuts"), "?", qsTr("Quit"), "Q"]
                Copy { required property string modelData; text: modelData }
            }
        }
    }
}

import QtQuick

Rectangle {
    id: root
    color: "#050507"
    property int stage

    Image {
        id: mark
        anchors.centerIn: parent
        source: "images/mark.png"
        sourceSize: Qt.size(192, 192)
        opacity: root.stage >= 1 ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 240; easing.type: Easing.OutCubic } }
    }

    // Real progress: the line grows with each startup stage the desktop reports.
    Rectangle {
        anchors.top: mark.bottom
        anchors.topMargin: 48
        anchors.horizontalCenter: parent.horizontalCenter
        width: 192
        height: 1
        color: "#242430"

        Rectangle {
            height: 1
            width: parent.width * Math.min(root.stage, 6) / 6
            color: "#D4AF37"
            Behavior on width { NumberAnimation { duration: 240; easing.type: Easing.OutCubic } }
        }
    }
}

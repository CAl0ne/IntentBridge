import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Effects

Item {
    id: root
    width: 688; height: 100
    property real panelExtent: 430
    property bool panelAbove: false
    property real reveal: backend.expanded ? 1 : 0
    Behavior on reveal {
        enabled: backend.motionEnabled
        NumberAnimation { duration: 160; easing.type: Easing.OutCubic }
    }
    readonly property var detail: backend.detail
    readonly property string displayedSession: detail.session || ""
    onDisplayedSessionChanged: if (detailScroll && detailScroll.contentItem) detailScroll.contentItem.contentY = 0
    readonly property var notice: backend.islandNotice
    readonly property bool showingNotice: backend.noticeActive && !backend.expanded
    readonly property real visibleWidth: capsule.width + 48
    readonly property real visibleTop: capsule.y - 24
    readonly property real visibleHeight: capsule.height + 48
    onVisibleWidthChanged: backend.updateMask()
    onVisibleTopChanged: backend.updateMask()
    onVisibleHeightChanged: backend.updateMask()
    readonly property color foreground: "#f2f3f5"
    readonly property color secondary: "#aeb5c2"
    readonly property int motion: backend.motionEnabled ? 160 : 0
    function stateColor(state) {
        return state === "done" ? "#a5d6b0" : state === "failed" ? "#ffadb5" : state === "waiting" ? "#f3cc8c" : "#a9caff"
    }
    component QuietButton: Button {
        id: control
        font.family: "Microsoft YaHei UI"; font.pixelSize: 13
        implicitHeight: 32; implicitWidth: Math.max(48, contentItem.implicitWidth + 20)
        padding: 8; focusPolicy: Qt.StrongFocus
        Accessible.name: text
        contentItem: Text {
            text: control.text; font: control.font; color: control.enabled ? root.foreground : "#737b89"
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
        background: Rectangle {
            radius: 9
            color: control.down ? "#414754" : control.hovered ? "#343943" : "transparent"
            border.width: control.activeFocus ? 1 : 0; border.color: "#a9caff"
            Behavior on color { ColorAnimation { duration: root.motion } }
        }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
    }
    component BodyText: Text {
        color: root.secondary; font.family: "Microsoft YaHei UI"; font.pixelSize: 13
        wrapMode: Text.Wrap; textFormat: Text.PlainText
    }
    component ReadingText: TextArea {
        readOnly: true; selectByMouse: true; wrapMode: TextEdit.Wrap
        color: root.foreground; font.family: "Microsoft YaHei UI"; font.pixelSize: 13
        textFormat: TextEdit.PlainText; background: null
        padding: 0; implicitHeight: contentHeight + 4
        Accessible.name: text
    }

    Rectangle {
        id: capsule
        objectName: "capsule"
        x: (root.width-width)/2
        y: root.panelAbove ? root.panelExtent + 88 - height : 24
        property real compactWidth: root.showingNotice ? 460 : 260
        Behavior on compactWidth { NumberAnimation { duration: backend.motionEnabled ? 280 : 0; easing.type: Easing.OutCubic } }
        readonly property real closedWidth: Math.min(root.width-48, compactWidth)
        width: closedWidth + (root.width-48-closedWidth) * root.reveal
        height: 52 + (root.panelExtent + 12) * root.reveal
        radius: backend.expanded ? 22 : 26; antialiasing: true; clip: true
        Behavior on radius { NumberAnimation { duration: root.motion } }
        border.width: 1; border.color: "#4b505a"
        gradient: Gradient {
            GradientStop { position: 0; color: "#30343d" }
            GradientStop { position: 1; color: "#24272f" }
        }
        layer.enabled: true
        layer.effect: MultiEffect {
            shadowEnabled: true; shadowColor: "#000000"; shadowOpacity: 0.48
            shadowBlur: 0.65; blurMax: 24; shadowVerticalOffset: 6
        }
        RowLayout {
            anchors.left: parent.left; anchors.right: parent.right
            anchors.leftMargin: 16; anchors.rightMargin: 16
            y: root.panelAbove ? parent.height - 52 : 0; height: 52; spacing: 9
            Item {
                Layout.preferredWidth: backend.expanded ? 48 : Math.max(48,capsuleAction.implicitWidth)
                Layout.fillHeight: true
                Column {
                    anchors.centerIn: parent; width: 48; spacing: 5
                    Text {
                        width: parent.width; horizontalAlignment: Text.AlignHCenter
                        objectName: "capsuleStatus"
                        text: root.showingNotice ? root.notice.kind === "done" ? "完成" : root.notice.kind === "question" ? "待答" : "卡点" : root.detail.capsuleStatus || root.detail.count || "—"
                        color: root.stateColor(root.showingNotice ? root.notice.state : root.detail.state); font.pixelSize: 12; font.family: "Microsoft YaHei UI"
                    }
                    Rectangle {
                        width: parent.width; height: 3; radius: 1.5; color: "#4b505c"
                        Rectangle { width: parent.width * (root.showingNotice ? root.notice.fraction || 0 : root.detail.fraction || 0); height: 3; radius: 1.5; color: root.stateColor(root.showingNotice ? root.notice.state : root.detail.state)
                            Behavior on width { NumberAnimation { duration: root.motion } }
                        }
                    }
                }
                MouseArea {
                    anchors.fill: parent; cursorShape: Qt.SizeAllCursor
                    onPressed: function(mouse) { let point = mapToItem(root, mouse.x, mouse.y); backend.startMove(point.x, point.y); }
                    onPositionChanged: if (pressed) backend.movePointer()
                    onReleased: backend.endMove()
                    onCanceled: backend.endMove()
                    onDoubleClicked: backend.resetPosition()
                    ToolTip.visible: containsMouse; hoverEnabled: true
                    ToolTip.text: "拖动调整位置，双击恢复默认"
                }
            }
            QuietButton {
                objectName: "chatTitle"; Layout.fillWidth: true; Layout.minimumWidth: 36
                implicitHeight: root.showingNotice ? 44 : 32
                topPadding: root.showingNotice ? 4 : 8; bottomPadding: topPadding
                text: root.showingNotice ? root.notice.heading + " · " + root.notice.title : (root.detail.title || "需求助手")
                Accessible.description: root.showingNotice ? root.notice.message : "查看当前对话总结和进度"
                contentItem: Item {
                    Column {
                        objectName: "capsuleText"; anchors.centerIn: parent; width: parent.width; spacing: 2
                        Text { width: parent.width; text: root.showingNotice ? root.notice.heading + " · " + root.notice.title : root.detail.title || "需求助手"; horizontalAlignment: Text.AlignHCenter; color: root.showingNotice ? root.secondary : root.foreground; font.family: "Microsoft YaHei UI"; font.pixelSize: root.showingNotice ? 11 : 13; elide: Text.ElideRight; textFormat: Text.PlainText }
                        Text { width: parent.width; visible: root.showingNotice || root.detail.capsuleStatus === "已收到"; text: root.showingNotice ? root.notice.message || "" : "等待 Codex 判断"; horizontalAlignment: Text.AlignHCenter; color: root.showingNotice ? root.foreground : root.secondary; font.family: "Microsoft YaHei UI"; font.pixelSize: root.showingNotice ? 13 : 11; elide: Text.ElideRight; textFormat: Text.PlainText }
                    }
                }
                onClicked: root.showingNotice ? backend.openNotice() : backend.showDetails()
            }
            Rectangle { visible: backend.expanded; Layout.preferredWidth: 1; Layout.preferredHeight: 18; color: "#4b505a" }
            QuietButton { id: capsuleAction; objectName: "expandButton"; text: backend.expanded ? "收起" : root.showingNotice ? "查看" : backend.pendingQuestions > 0 ? "待答 " + backend.pendingQuestions : "展开"; onClicked: root.showingNotice ? backend.openNotice() : backend.toggleExpanded() }
            QuietButton { objectName: "attachButton"; visible: backend.expanded; text: backend.attached ? "独立" : "贴附"; onClicked: backend.toggleAttachment() }
            QuietButton { objectName: "closeButton"; visible: backend.expanded; text: "隐藏到托盘"; onClicked: backend.hideToTray() }
        }
    }

    Rectangle {
        id: panel
        objectName: "conversationPanel"
        parent: capsule
        // Reveal the final text layout through the capsule clip, even with long prompts.
        width: root.width-48; height: root.panelExtent
        x: (capsule.width-width)/2; y: root.panelAbove ? capsule.height-64-height : 64
        visible: root.reveal > 0.001; enabled: backend.expanded
        opacity: root.reveal
        color: "transparent"
        ColumnLayout {
            anchors.fill: parent; anchors.margins: 18; spacing: 12
            RowLayout {
                Layout.fillWidth: true; spacing: 8
                QuietButton { visible: backend.currentPage !== "list"; text: "‹ 对话"; onClicked: backend.showList() }
                Text {
                    text: backend.currentPage === "list" ? "对话" : "需求总结"
                    color: root.foreground; font.family: "Microsoft YaHei UI"; font.pixelSize: 17; font.weight: Font.DemiBold
                }
                Text { visible: backend.currentPage === "list"; text: backend.chats.length; color: root.secondary; font.pixelSize: 12 }
                Item { Layout.fillWidth: true }
                QuietButton {
                    text: backend.followLatest ? "跟随当前对话 ✓" : "跟随当前对话"
                    Accessible.description: "随 Codex 主窗口切换。关闭后可固定查看一个对话。"
                    onClicked: backend.setFollow(!backend.followLatest)
                    background: Rectangle { radius: 9; color: backend.followLatest ? "#334359" : parent.hovered ? "#343943" : "transparent"; border.color: parent.activeFocus ? "#a9caff" : "transparent" }
                }
            }
            BodyText {
                Layout.fillWidth: true; visible: backend.currentPage === "list"
                text: backend.connectionNotice || "选择对话查看需求与进度"
            }
            ListView {
                id: conversations; objectName: "conversationList"
                Layout.fillWidth: true; Layout.fillHeight: true
                visible: backend.currentPage === "list"; clip: true; spacing: 6
                model: backend.chats; boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                delegate: ItemDelegate {
                    id: chatRow
                    required property var modelData
                    width: conversations.width; height: 78
                    hoverEnabled: true
                    Accessible.name: modelData.title + "，" + modelData.status + "，" + modelData.count
                    onClicked: backend.selectChat(modelData.session)
                    background: Rectangle {
                        radius: 11
                        color: chatRow.down ? "#3a4352" : chatRow.hovered ? "#323945" : chatRow.modelData.selected ? "#2e3744" : "#282d36"
                        border.width: 1; border.color: chatRow.activeFocus ? "#a9caff" : chatRow.modelData.selected ? "#53657f" : "transparent"
                        Behavior on color { ColorAnimation { duration: root.motion } }
                    }
                    contentItem: Item {
                        RowLayout {
                            anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8; spacing: 12
                            Rectangle { Layout.preferredWidth: 6; Layout.preferredHeight: 6; radius: 3; color: root.stateColor(chatRow.modelData.state) }
                            ColumnLayout {
                                Layout.fillWidth: true; spacing: 7
                                Text { Layout.fillWidth: true; text: chatRow.modelData.title; color: root.foreground; font.family: "Microsoft YaHei UI"; font.pixelSize: 14; elide: Text.ElideRight; textFormat: Text.PlainText }
                                Text { Layout.fillWidth: true; text: chatRow.modelData.status + " · " + chatRow.modelData.shortId; color: root.secondary; font.family: "Microsoft YaHei UI"; font.pixelSize: 12; elide: Text.ElideRight }
                            }
                            ColumnLayout {
                                Layout.preferredWidth: 50; spacing: 8
                                Text { Layout.alignment: Qt.AlignRight; text: chatRow.modelData.count; color: root.secondary; font.pixelSize: 12 }
                                Rectangle { width: 50; height: 3; radius: 1.5; color: "#4b505c"
                                    Rectangle { width: parent.width * chatRow.modelData.fraction; height: 3; radius: 1.5; color: root.stateColor(chatRow.modelData.state) }
                                }
                            }
                        }
                    }
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                }
                Text { anchors.centerIn: parent; visible: conversations.count === 0; text: "在 Codex 发起任务后\n对话会出现在这里"; horizontalAlignment: Text.AlignHCenter; color: root.secondary; font.pixelSize: 14 }
            }
            ScrollView {
                id: detailScroll; objectName: "detailScroll"
                Layout.fillWidth: true; Layout.fillHeight: true; visible: backend.currentPage === "details" && !root.detail.empty; clip: true
                contentWidth: availableWidth
                ColumnLayout {
                    width: detailScroll.availableWidth; spacing: 14
                    Text { Layout.fillWidth: true; text: root.detail.title || "等待对话"; color: root.foreground; font.pixelSize: 19; font.weight: Font.DemiBold; font.family: "Microsoft YaHei UI"; wrapMode: Text.Wrap; textFormat: Text.PlainText }
                    BodyText { Layout.fillWidth: true; text: (root.detail.status || "") + " · " + (root.detail.count || "—") + " 阶段"; color: root.stateColor(root.detail.state) }
                    BodyText { Layout.fillWidth: true; text: root.detail.action || ""; visible: !(root.detail.stages || []).some(s => s.status === "running" && (!s.detail || s.detail === root.detail.action)) }
                    Repeater {
                        model: root.detail.stages || []
                        delegate: ColumnLayout {
                            required property var modelData
                            Layout.fillWidth: true; spacing: 3
                            BodyText {
                                Layout.fillWidth: true
                                text: ({done:"已完成",running:"进行中",waiting:"等待",failed:"异常",pending:"待开始"}[modelData.status] || "") + "  ·  " + modelData.name
                                color: root.stateColor(modelData.status)
                            }
                            BodyText {
                                objectName: "stageDetail"
                                Layout.fillWidth: true; Layout.leftMargin: 12
                                text: modelData.detail || (modelData.status === "running" ? root.detail.action || "" : "")
                                visible: text.length > 0
                            }
                        }
                    }
                    BodyText {
                        objectName: "recentActivity"
                        Layout.fillWidth: true
                        text: root.detail.liveNote ? "最近活动  ·  " + root.detail.liveNote : ""
                        visible: text.length > 0 && root.detail.liveNote !== root.detail.action && root.detail.state === "running"
                    }
                    BodyText { Layout.fillWidth: true; text: root.detail.timingText || ""; visible: text.length > 0; font.pixelSize: 12 }
                    Rectangle { Layout.fillWidth: true; height: 1; color: "#424853" }
                    ColumnLayout {
                        Layout.fillWidth: true; spacing: 8; visible: !!(root.detail.question && root.detail.question.text)
                        Text { objectName: "answerInCodexHint"; text: "请在 Codex 回答这个关键问题"; color: "#f3cc8c"; font.pixelSize: 14; font.family: "Microsoft YaHei UI" }
                        ReadingText { objectName: "currentQuestionText"; Layout.fillWidth: true; text: root.detail.question ? root.detail.question.text || "" : "" }
                        BodyText { Layout.fillWidth: true; text: root.detail.question ? root.detail.question.why || "" : "" }
                        BodyText { Layout.fillWidth: true; text: root.detail.question && root.detail.question.example ? "回答示例：" + root.detail.question.example : ""; visible: text.length > 0 }
                    }
                    BodyText { Layout.fillWidth: true; text: (root.detail.needs || []).join("\n"); visible: text.length > 0 }
                    Text { text: root.detail.stale ? "上一版整理稿 · 等待更新" : "整理后的需求"; color: root.foreground; font.pixelSize: 14; font.family: "Microsoft YaHei UI" }
                    BodyText { Layout.fillWidth: true; text: root.detail.flow || "等待整理"; color: "#a9caff" }
                    ReadingText { objectName: "summaryText"; Layout.fillWidth: true; text: root.detail.prompt || root.detail.summary || "等待 Codex 汇总已确认的要求。" }
                    BodyText { Layout.fillWidth: true; text: (root.detail.facts || []).length ? "已确认要求\n" + root.detail.facts.map(x => "• " + x).join("\n") : ""; visible: text.length > 0 }
                    BodyText { Layout.fillWidth: true; text: (root.detail.acceptance || []).length ? "验收标准\n" + root.detail.acceptance.map(x => "• " + x).join("\n") : ""; visible: text.length > 0 }
                    BodyText { Layout.fillWidth: true; text: (root.detail.assumptions || []).length ? "待验证假设\n" + root.detail.assumptions.map(x => "• " + x).join("\n") : ""; visible: text.length > 0 }
                    BodyText { Layout.fillWidth: true; text: root.detail.blocker ? "当前卡点：" + root.detail.blocker : ""; visible: text.length > 0; color: "#f3cc8c" }
                    Text { text: "最新原话"; color: root.foreground; font.pixelSize: 14; font.family: "Microsoft YaHei UI" }
                    ReadingText { Layout.fillWidth: true; text: root.detail.original || "暂无输入"; color: root.secondary }
                    BodyText { Layout.fillWidth: true; text: "对话 " + (root.detail.session || ""); font.pixelSize: 11 }
                }
            }
            BodyText {
                objectName: "emptyConversation"
                Layout.fillWidth: true; Layout.fillHeight: true
                horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                visible: backend.currentPage === "details" && !!root.detail.empty
                text: root.detail.empty ? root.detail.title : ""
            }
            RowLayout {
                Layout.fillWidth: true
                BodyText {
                    Layout.fillWidth: true; font.pixelSize: 11
                    text: backend.currentPage === "list" ? "仅显示插件已记录的对话 · 阶段数不代表耗时" : root.detail.empty ? "" : "在 Codex 回答关键问题，这里同步需求总结"
                }
                QuietButton { visible: backend.currentPage === "details"; text: "复制整理稿"; enabled: !!root.detail.canCopy; onClicked: backend.copyDraft() }
                QuietButton { visible: backend.currentPage === "list"; text: "位置复位"; onClicked: backend.resetPosition() }
            }
        }
    }
    Shortcut { sequence: "Escape"; onActivated: { if (backend.expanded) backend.toggleExpanded() } }
}

"""
DM-MC02 Viewer — 主窗口
整合串口连接、姿态仪表盘、数值面板、实时波形
"""
import sys
import os
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QIcon, QAction
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QLabel, QPushButton, QComboBox, QStatusBar,
    QGroupBox, QSplitter, QFrame, QMessageBox, QSizePolicy,
)
from serial_worker import SerialWorker
from protocol import IMUData, VOFAData
from widgets import AttitudeIndicator, CompassWidget, DataPanel
from waveform import WaveformDisplay


# ---- 暗色主题样式表 ----
DARK_STYLE = """
QMainWindow {
    background-color: #1a1c23;
}
QWidget {
    background-color: #1a1c23;
    color: #d0d0d0;
    font-family: "Microsoft YaHei", "Segoe UI", sans-serif;
    font-size: 12px;
}
QGroupBox {
    border: 1px solid #333840;
    border-radius: 8px;
    margin-top: 10px;
    padding-top: 16px;
    background-color: #1e2028;
    font-weight: bold;
    color: #a0a0b0;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
}
QPushButton {
    background-color: #2a2d37;
    border: 1px solid #3a3d47;
    border-radius: 6px;
    padding: 6px 16px;
    color: #ccc;
    font-weight: bold;
}
QPushButton:hover {
    background-color: #353a45;
    border-color: #4a4d57;
}
QPushButton:pressed {
    background-color: #1e2129;
}
QPushButton#connectBtn {
    background-color: #1a6b3c;
    border-color: #208a4e;
    color: #fff;
    font-weight: bold;
    padding: 8px 24px;
}
QPushButton#connectBtn:hover {
    background-color: #208a4e;
}
QPushButton#disconnectBtn {
    background-color: #8b2020;
    border-color: #a83030;
    color: #fff;
    font-weight: bold;
    padding: 8px 24px;
}
QPushButton#disconnectBtn:hover {
    background-color: #a83030;
}
QComboBox {
    background-color: #2a2d37;
    border: 1px solid #3a3d47;
    border-radius: 5px;
    padding: 5px 10px;
    color: #d0d0d0;
    min-width: 100px;
}
QComboBox:hover {
    border-color: #4a4d57;
}
QComboBox::drop-down {
    border: none;
    width: 20px;
}
QComboBox QAbstractItemView {
    background-color: #2a2d37;
    border: 1px solid #3a3d47;
    selection-background-color: #3a6fc5;
    color: #d0d0d0;
}
QLabel#titleLabel {
    font-size: 16px;
    font-weight: bold;
    color: #ffffff;
}
QLabel#statusLabel {
    color: #888;
    font-size: 11px;
}
QFrame#separator {
    background-color: #333840;
    max-height: 1px;
}
QSplitter::handle {
    background-color: #2a2d37;
    width: 2px;
}
QStatusBar {
    background-color: #14161c;
    border-top: 1px solid #2a2d37;
    color: #888;
}
"""


class MainWindow(QMainWindow):
    """DM-MC02 Viewer 主窗口"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle('DM-MC02 Studio — 云台数据监测')
        self.resize(1400, 860)
        self.setMinimumSize(1100, 700)

        # 状态
        self._connected = False
        self._frame_count = 0

        # 创建串口工作线程
        self._serial_worker = SerialWorker()
        self._serial_worker.connected.connect(self._on_connected)
        self._serial_worker.disconnected.connect(self._on_disconnected)
        self._serial_worker.error.connect(self._on_error)
        self._serial_worker.imu_data.connect(self._on_imu_data)
        self._serial_worker.frame_rate_update.connect(self._on_frame_rate)
        self._serial_worker.raw_bytes_update.connect(self._on_raw_bytes_update)

        self._setup_ui()
        self._refresh_ports()

        # 定时刷新可用串口列表
        self._port_timer = QTimer(self)
        self._port_timer.timeout.connect(self._refresh_ports)
        self._port_timer.start(3000)

    def _setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(10, 8, 10, 6)
        main_layout.setSpacing(6)

        # ===== 顶部工具栏 =====
        toolbar = QHBoxLayout()

        # 标题
        title = QLabel('DM-MC02 Studio')
        title.setObjectName('titleLabel')
        toolbar.addWidget(title)

        toolbar.addSpacing(20)

        # 串口选择
        toolbar.addWidget(QLabel('串口:'))
        self._port_combo = QComboBox()
        self._port_combo.setMinimumWidth(120)
        toolbar.addWidget(self._port_combo)

        # 波特率
        toolbar.addWidget(QLabel('波特率:'))
        self._baud_combo = QComboBox()
        self._baud_combo.addItems(['921600', '460800', '115200'])
        self._baud_combo.setCurrentText('921600')
        self._baud_combo.setMinimumWidth(90)
        toolbar.addWidget(self._baud_combo)

        toolbar.addSpacing(10)

        # 刷新按钮
        refresh_btn = QPushButton('刷新')
        refresh_btn.clicked.connect(self._refresh_ports)
        toolbar.addWidget(refresh_btn)

        # 连接按钮
        self._connect_btn = QPushButton('●  连接设备')
        self._connect_btn.setObjectName('connectBtn')
        self._connect_btn.clicked.connect(self._toggle_connection)
        toolbar.addWidget(self._connect_btn)

        toolbar.addStretch()

        # 数据统计
        self._stats_label = QLabel('等待连接...')
        self._stats_label.setObjectName('statusLabel')
        toolbar.addWidget(self._stats_label)

        main_layout.addLayout(toolbar)

        # 分割线
        sep = QFrame()
        sep.setObjectName('separator')
        sep.setFrameShape(QFrame.HLine)
        main_layout.addWidget(sep)

        # ===== 主内容区 =====
        splitter = QSplitter(Qt.Horizontal)

        # ---- 左侧面板：仪表 + 数值 ----
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 4, 4, 0)
        left_layout.setSpacing(6)

        # 姿态仪表盘
        att_group = QGroupBox('姿态仪表')
        att_layout = QVBoxLayout(att_group)
        self._attitude_indicator = AttitudeIndicator()
        att_layout.addWidget(self._attitude_indicator)
        left_layout.addWidget(att_group)

        # 航向罗盘
        compass_group = QGroupBox('航向')
        compass_layout = QVBoxLayout(compass_group)
        self._compass = CompassWidget()
        compass_layout.addWidget(self._compass)
        left_layout.addWidget(compass_group)

        # 数值面板
        data_group = QGroupBox('实时数据')
        data_layout = QVBoxLayout(data_group)
        self._data_panel = DataPanel()
        data_layout.addWidget(self._data_panel)
        left_layout.addWidget(data_group)

        # 数据面板中 stretch factor 让仪表盘获得更多空间
        splitter.addWidget(left_panel)

        # ---- 右侧面板：波形 ----
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(4, 4, 0, 0)
        right_layout.setSpacing(6)

        wave_group = QGroupBox('实时波形')
        wave_layout = QVBoxLayout(wave_group)
        self._waveform = WaveformDisplay()
        wave_layout.addWidget(self._waveform)
        right_layout.addWidget(wave_group)

        splitter.addWidget(right_panel)

        # 默认比例：仪表盘 40%，波形 60%
        splitter.setSizes([560, 840])

        main_layout.addWidget(splitter, 1)

        # ===== 状态栏 =====
        self._status_bar = QStatusBar()
        self.setStatusBar(self._status_bar)
        self._status_label = QLabel('● 未连接')
        self._status_label.setStyleSheet('color: #f04040; font-size: 11px; padding: 2px 8px;')
        self._status_bar.addWidget(self._status_label)

        self._port_info_label = QLabel('')
        self._port_info_label.setStyleSheet('color: #666; font-size: 10px;')
        self._status_bar.addWidget(self._port_info_label)

    # ===== 端口操作 =====

    def _refresh_ports(self):
        """刷新可用串口列表"""
        current = self._port_combo.currentText()
        self._port_combo.clear()

        ports = SerialWorker.find_dm_mc02()
        if ports:
            for p in ports:
                prefix = '⚡ ' if p.get('likely_dm_mc02') else ''
                desc = p.get('description', '')
                label = f"{prefix}{p['name']}"
                if desc:
                    label += f" ({desc[:25]})"
                self._port_combo.addItem(label, p['name'])
        else:
            self._port_combo.addItem('未发现串口')

        if current:
            idx = self._port_combo.findText(current)
            if idx >= 0:
                self._port_combo.setCurrentIndex(idx)

    def _toggle_connection(self):
        """切换连接状态"""
        if self._connected:
            self._disconnect()
        else:
            self._connect()

    def _connect(self):
        """连接设备"""
        port_name = self._port_combo.currentData() or self._port_combo.currentText().split()[0].strip('⚡ ')
        if not port_name or port_name.startswith('未发现'):
            QMessageBox.warning(self, '提示', '请选择有效的串口')
            return

        baud = int(self._baud_combo.currentText())

        self._connect_btn.setText('连接中...')
        self._connect_btn.setEnabled(False)
        self._status_label.setText('⏳ 正在连接...')
        self._status_label.setStyleSheet('color: #ffa040; font-size: 11px; padding: 2px 8px;')

        self._serial_worker.set_port(port_name, baud)
        self._serial_worker.start()

    def _disconnect(self):
        """断开连接"""
        self._serial_worker.stop()
        self._on_disconnected()

    # ===== 信号回调 =====

    def _on_connected(self, port_name: str):
        """连接成功"""
        self._connected = True
        self._frame_count = 0
        self._waveform.clear()

        self._connect_btn.setText('■  断开连接')
        self._connect_btn.setObjectName('disconnectBtn')
        self._connect_btn.setEnabled(True)
        # 重新应用样式
        self._connect_btn.style().unpolish(self._connect_btn)
        self._connect_btn.style().polish(self._connect_btn)

        self._status_label.setText('● 已连接')
        self._status_label.setStyleSheet('color: #40f040; font-size: 11px; padding: 2px 8px;')
        self._port_info_label.setText(port_name)
        self._stats_label.setText('连接成功，等待数据...')

    def _on_disconnected(self):
        """连接断开"""
        self._connected = False

        self._connect_btn.setText('●  连接设备')
        self._connect_btn.setObjectName('connectBtn')
        self._connect_btn.setEnabled(True)
        self._connect_btn.style().unpolish(self._connect_btn)
        self._connect_btn.style().polish(self._connect_btn)

        self._status_label.setText('● 未连接')
        self._status_label.setStyleSheet('color: #f04040; font-size: 11px; padding: 2px 8px;')
        self._stats_label.setText('已断开')

    def _on_error(self, msg: str):
        """错误处理"""
        QMessageBox.critical(self, '错误', msg)
        self._on_disconnected()

    def _on_imu_data(self, imu: IMUData):
        """收到 IMU 数据"""
        self._frame_count += 1

        # 更新姿态仪表盘
        self._attitude_indicator.set_attitude(imu.roll, imu.pitch)
        self._compass.set_yaw(imu.yaw)

        # 更新数值面板
        self._data_panel.update_data(imu)

        # 更新波形
        self._waveform.add_data_point(imu)

        # 更新统计
        if self._frame_count % 50 == 0:
            self._stats_label.setText(
                f'接收: {self._frame_count} 帧 | '
                f'Roll:{imu.roll:+.1f}° Pitch:{imu.pitch:+.1f}° Yaw:{imu.yaw:+.1f}°'
            )

    def _on_frame_rate(self, fps: float):
        """帧率更新"""
        # 帧率已在 DataPanel 中显示
        pass

    def _on_raw_bytes_update(self, raw_bytes: int, buffered_bytes: int, parsed_frames: int):
        """更新原始串口接收统计，便于判断是否收到但未解析。"""
        if parsed_frames == 0 and raw_bytes > 0:
            self._stats_label.setText(
                f'收到原始数据 {raw_bytes} B，未解析到 VOFA 帧 | 缓冲 {buffered_bytes} B'
            )
        elif parsed_frames == 0:
            self._stats_label.setText('连接成功，未收到串口数据')

    def closeEvent(self, event):
        """窗口关闭时停止线程"""
        if self._serial_worker.isRunning():
            self._serial_worker.stop()
        event.accept()


def main():
    """程序入口"""
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setStyleSheet(DARK_STYLE)

    # 设置字体
    font = QFont('Microsoft YaHei', 10)
    app.setFont(font)

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == '__main__':
    main()

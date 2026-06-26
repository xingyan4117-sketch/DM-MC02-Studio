"""
实时波形显示控件
基于 pyqtgraph，GPU 加速，支持多通道同步显示
"""
import numpy as np
from collections import deque
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QCheckBox
from PySide6.QtGui import QColor
import pyqtgraph as pg


# 全局配置 pyqtgraph
pg.setConfigOption('background', '#14161c')
pg.setConfigOption('foreground', '#ccc')
pg.setConfigOption('antialias', True)


class WaveformChannel:
    """单个波形通道"""

    def __init__(self, name: str, color: tuple, units: str = '', visible: bool = True):
        self.name = name
        self.color = color
        self.units = units
        self.visible = visible
        self.data: deque[float] = deque(maxlen=5000)  # 默认 5000 点
        self.time: deque[float] = deque(maxlen=5000)


class WaveformDisplay(QWidget):
    """
    实时波形显示器
    支持最多 8 通道同步绘制
    """

    MAX_HISTORY = 5000  # 保留 5000 个采样点 (~5秒 @ 1kHz)

    def __init__(self, parent=None):
        super().__init__(parent)

        # 通道定义
        self._channels: dict[str, WaveformChannel] = {}
        self._sample_index = 0

        self._setup_default_channels()
        self._setup_ui()

        # 刷新定时器
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._update_plot)
        self._timer.start(33)  # ~30 FPS

    def _setup_default_channels(self):
        """建立默认 IMU 数据通道"""
        self._channels['roll'] = WaveformChannel('Roll', (255, 130, 40), '°')
        self._channels['pitch'] = WaveformChannel('Pitch', (40, 190, 255), '°')
        self._channels['yaw'] = WaveformChannel('Yaw', (60, 255, 60), '°')

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        # ---- 工具栏 ----
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)

        lbl = QLabel('显示:')
        lbl.setStyleSheet('color: #888; font-size: 11px;')
        toolbar.addWidget(lbl)

        self._channel_checks: dict[str, QCheckBox] = {}
        for key, ch in self._channels.items():
            cb = QCheckBox(ch.name)
            cb.setChecked(ch.visible)
            cb.setStyleSheet(f"""
                QCheckBox {{ 
                    color: #{ch.color[0]:02x}{ch.color[1]:02x}{ch.color[2]:02x}; 
                    font-size: 11px; 
                    spacing: 3px;
                }}
            """)
            cb.toggled.connect(lambda checked, k=key: self._toggle_channel(k, checked))
            toolbar.addWidget(cb)
            self._channel_checks[key] = cb

        toolbar.addStretch()

        self._point_label = QLabel('0 pts')
        self._point_label.setStyleSheet('color: #666; font-size: 10px;')
        toolbar.addWidget(self._point_label)

        layout.addLayout(toolbar)

        # ---- pyqtgraph PlotWidget ----
        self._plot = pg.PlotWidget()
        self._plot.showGrid(x=True, y=True, alpha=0.2)
        self._plot.setLabel('left', 'Angle', units='°')
        self._plot.setLabel('bottom', 'Samples')
        self._plot.getPlotItem().getViewBox().setMouseEnabled(x=True, y=True)

        # 为每个通道创建曲线
        self._curves: dict[str, pg.PlotDataItem] = {}
        for key, ch in self._channels.items():
            pen = pg.mkPen(color=ch.color, width=1.5)
            curve = self._plot.plot([], [], pen=pen, name=ch.name)
            self._curves[key] = curve

        # 图例
        legend = self._plot.addLegend(offset=(5, 5))
        legend.setBrush(pg.mkBrush(40, 42, 50, 200))
        for key, curve in self._curves.items():
            legend.addItem(curve, self._channels[key].name)

        layout.addWidget(self._plot)

    def _toggle_channel(self, key: str, visible: bool):
        self._channels[key].visible = visible
        self._curves[key].setVisible(visible)

    def add_data_point(self, imu):
        """添加一个 IMU 数据点"""
        self._sample_index += 1

        values = {
            'roll': imu.roll,
            'pitch': imu.pitch,
            'yaw': imu.yaw,
        }

        for key, val in values.items():
            if key in self._channels:
                ch = self._channels[key]
                ch.data.append(val)
                ch.time.append(self._sample_index)

    def _update_plot(self):
        """定时刷新绘图"""
        has_data = False
        for key, ch in self._channels.items():
            if ch.data and ch.visible:
                has_data = True
                self._curves[key].setData(
                    list(ch.time),
                    list(ch.data)
                )

        if has_data:
            cnt = len(next(iter(self._channels.values())).data)
            self._point_label.setText(f'{cnt} pts')

    def clear(self):
        """清空所有通道数据"""
        self._sample_index = 0
        for ch in self._channels.values():
            ch.data.clear()
            ch.time.clear()
        for curve in self._curves.values():
            curve.clear()

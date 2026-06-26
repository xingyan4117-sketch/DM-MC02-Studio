"""
姿态仪表盘控件  ——  人造地平线 + 航向罗盘
使用 QPainter 纯绘制，无需第三方 3D 库
"""
import math
from PySide6.QtCore import Qt, QRectF, QPointF, QTimer
from PySide6.QtGui import (QPainter, QColor, QPen, QFont, QBrush, 
                           QLinearGradient, QRadialGradient, QFontMetrics,
                           QPainterPath)
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QSizePolicy


class AttitudeIndicator(QWidget):
    """
    人造地平线仪表
    显示 Pitch（俯仰）和 Roll（横滚）
    模仿真实飞机姿态指示器
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._roll = 0.0    # 横滚角 (deg)
        self._pitch = 0.0   # 俯仰角 (deg)
        self.setMinimumSize(280, 280)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_attitude(self, roll: float, pitch: float):
        """设置姿态角"""
        self._roll = roll
        self._pitch = pitch
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        size = min(w, h)
        cx = w / 2
        cy = h / 2
        radius = size / 2 - 10

        # ---- 背景 ----
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(20, 22, 28))
        painter.drawRoundedRect(QRectF(0, 0, w, h), 12, 12)

        # ---- 裁剪到圆形区域 ----
        clip_rect = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)
        painter.save()
        painter.setClipRect(clip_rect)  # 先用矩形裁剪

        # 旋转坐标系
        painter.translate(cx, cy)
        painter.rotate(-self._roll)

        # ---- 天空 (蓝色) ----
        sky_grad = QLinearGradient(0, -radius * 3, 0, 0)
        sky_grad.setColorAt(0.0, QColor(20, 80, 180))
        sky_grad.setColorAt(1.0, QColor(60, 140, 220))

        pitch_offset = self._pitch * (radius / 60.0)  # 每度对应的像素
        painter.setBrush(QBrush(sky_grad))
        painter.drawRect(QRectF(-radius * 2, -radius * 3 + pitch_offset, radius * 4, radius * 3))

        # ---- 地面 (棕色) ----
        ground_grad = QLinearGradient(0, 0, 0, radius * 3)
        ground_grad.setColorAt(0.0, QColor(180, 120, 50))
        ground_grad.setColorAt(1.0, QColor(120, 70, 20))

        painter.setBrush(QBrush(ground_grad))
        painter.drawRect(QRectF(-radius * 2, pitch_offset, radius * 4, radius * 3))

        # ---- 白色地平线 ----
        pen = QPen(QColor(255, 255, 255), 3)
        painter.setPen(pen)
        painter.drawLine(QPointF(-radius * 2, pitch_offset), QPointF(radius * 2, pitch_offset))

        # ---- 俯仰刻度线 ----
        painter.setPen(QPen(QColor(255, 255, 255), 2))
        font = QFont('Consolas', 9)
        painter.setFont(font)

        pitch_per_pixel = 60.0 / radius
        for angle in range(-80, 85, 10):
            y = pitch_offset + angle * (radius / 60.0)
            if abs(y) > radius * 1.2:
                continue

            if angle % 20 == 0:
                line_len = 60
                painter.drawLine(QPointF(-line_len, y), QPointF(-15, y))
                painter.drawLine(QPointF(15, y), QPointF(line_len, y))

                # 刻度数字
                text = str(abs(angle))
                painter.save()
                painter.resetTransform()
                painter.translate(cx, cy)
                painter.rotate(-self._roll)
                fm = QFontMetrics(painter.font())
                tw = fm.horizontalAdvance(text)
                painter.setPen(QColor(255, 255, 255))
                painter.drawText(QPointF(-tw - 20, y + 4), text)
                painter.drawText(QPointF(25, y + 4), text)
                painter.restore()
            else:
                line_len = 30
                painter.drawLine(QPointF(-line_len, y), QPointF(-15, y))
                painter.drawLine(QPointF(15, y), QPointF(line_len, y))

        painter.restore()

        # ---- 外圈边框 ----
        painter.save()
        painter.setPen(QPen(QColor(60, 65, 75), 2))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

        # ---- 固定飞机标志 ----
        painter.setPen(QPen(QColor(255, 200, 50), 3))
        painter.setBrush(QBrush(QColor(255, 200, 50)))

        # 中心点
        painter.drawEllipse(QPointF(cx, cy), 6, 6)

        # 左翼
        painter.drawLine(QPointF(cx - 60, cy), QPointF(cx - 20, cy))
        painter.drawLine(QPointF(cx - 60, cy), QPointF(cx - 50, cy - 5))
        painter.drawLine(QPointF(cx - 60, cy), QPointF(cx - 50, cy + 5))

        # 右翼
        painter.drawLine(QPointF(cx + 20, cy), QPointF(cx + 60, cy))
        painter.drawLine(QPointF(cx + 60, cy), QPointF(cx + 50, cy - 5))
        painter.drawLine(QPointF(cx + 60, cy), QPointF(cx + 50, cy + 5))

        # 机身
        painter.drawLine(QPointF(cx, cy - 15), QPointF(cx, cy - 40))

        # ---- 横滚刻度弧 ----
        painter.setPen(QPen(QColor(200, 200, 200), 1))
        font_small = QFont('Consolas', 8)
        painter.setFont(font_small)

        roll_marks = [(-60, '-60'), (-45, '-45'), (-30, '-30'), (-20, '-20'),
                      (-10, '-10'), (0, '0'), (10, '10'), (20, '20'),
                      (30, '30'), (45, '45'), (60, '60')]

        for angle, label in roll_marks:
            rad = math.radians(angle - 90)
            outer_r = radius - 5
            inner_r = radius - 18

            x1 = cx + outer_r * math.cos(rad)
            y1 = cy + outer_r * math.sin(rad)
            x2 = cx + inner_r * math.cos(rad)
            y2 = cy + inner_r * math.sin(rad)

            if abs(angle) in (0, 45, 60):
                painter.setPen(QPen(QColor(200, 200, 200), 2))
            else:
                painter.setPen(QPen(QColor(130, 130, 130), 1))

            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

            # 标签
            if abs(angle) in (0, 30, 60):
                label_r = radius - 28
                lx = cx + label_r * math.cos(rad)
                ly = cy + label_r * math.sin(rad)
                fm_s = QFontMetrics(font_small)
                lw = fm_s.horizontalAdvance(label)
                painter.drawText(QPointF(lx - lw / 2, ly + 4), label)

        # ---- 滚动指示三角 ----
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor(255, 200, 50)))
        roll_indicator_r = radius + 2
        roll_rad = math.radians(-self._roll - 90)
        tip = QPointF(
            cx + roll_indicator_r * math.cos(roll_rad),
            cy + roll_indicator_r * math.sin(roll_rad)
        )
        angle_perp = roll_rad + math.pi / 2
        base1 = QPointF(
            tip.x() - 8 * math.cos(roll_rad) + 5 * math.cos(angle_perp),
            tip.y() - 8 * math.sin(roll_rad) + 5 * math.sin(angle_perp)
        )
        base2 = QPointF(
            tip.x() - 8 * math.cos(roll_rad) - 5 * math.cos(angle_perp),
            tip.y() - 8 * math.sin(roll_rad) - 5 * math.sin(angle_perp)
        )
        triangle = QPainterPath()
        triangle.moveTo(tip)
        triangle.lineTo(base1)
        triangle.lineTo(base2)
        triangle.closeSubpath()
        painter.drawPath(triangle)

        painter.restore()


class CompassWidget(QWidget):
    """航向罗盘"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._yaw = 0.0
        self.setMinimumSize(200, 60)
        self.setMaximumHeight(70)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_yaw(self, yaw: float):
        self._yaw = yaw
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        cx = w / 2
        cy = h / 2 + 5

        # 背景
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(30, 33, 40))
        painter.drawRoundedRect(QRectF(0, 0, w, h), 8, 8)

        # 刻度带
        strip_w = w - 40
        strip_x = 20

        painter.save()
        painter.setClipRect(QRectF(strip_x, 0, strip_w, h))

        # 绘制刻度（滑动）
        directions = ['N', '', 'NE', '', 'E', '', 'SE', '', 
                      'S', '', 'SW', '', 'W', '', 'NW', '']
        scale = strip_w / 360.0

        for i in range(-2, 19):
            angle = (i * 22.5) % 360
            x = strip_x + ((angle - self._yaw) % 360) * scale
            if x < -50:
                x += strip_w
            if x > strip_x + strip_w + 50:
                x -= strip_w

            x = strip_x + ((angle - self._yaw) % 360 + strip_w / scale / 2) % (strip_w / scale) * scale - strip_w / 2

        # 简化：固定刻度
        visible_range = 180  # 可见范围度数
        center_angle = self._yaw % 360

        for angle_offset in range(-visible_range // 2, visible_range // 2 + 1, 5):
            angle = (center_angle + angle_offset) % 360
            x = cx + angle_offset * scale

            if angle % 45 == 0:
                # 主刻度 + 方向标签
                painter.setPen(QPen(QColor(200, 200, 200), 2))
                painter.drawLine(QPointF(x, cy + 5), QPointF(x, cy - 15))

                dir_idx = int(angle / 22.5) % 16
                label = directions[dir_idx]
                if label:
                    font = QFont('Microsoft YaHei', 10, QFont.Bold)
                    painter.setFont(font)
                    fm = QFontMetrics(font)
                    tw = fm.horizontalAdvance(label)
                    painter.setPen(QColor(255, 200, 50) if label in ('N', 'S', 'E', 'W')
                                   else QColor(180, 180, 180))
                    painter.drawText(QPointF(x - tw / 2, cy - 18), label)
            elif angle % 15 == 0:
                painter.setPen(QPen(QColor(150, 150, 150), 1))
                painter.drawLine(QPointF(x, cy + 3), QPointF(x, cy - 10))
            elif angle % 5 == 0:
                painter.setPen(QPen(QColor(100, 100, 100), 1))
                painter.drawLine(QPointF(x, cy + 3), QPointF(x, cy - 5))

        painter.restore()

        # 中心指示三角
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 80, 60))
        triangle = QPainterPath()
        triangle.moveTo(QPointF(cx, cy - 20))
        triangle.lineTo(QPointF(cx - 6, cy - 8))
        triangle.lineTo(QPointF(cx + 6, cy - 8))
        triangle.closeSubpath()
        painter.drawPath(triangle)


class DataPanel(QWidget):
    """IMU 数值显示面板"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._roll = 0.0
        self._pitch = 0.0
        self._yaw = 0.0
        self._gyro = [0.0, 0.0, 0.0]
        self._acc = [0.0, 0.0, 0.0]
        self._temp = 0.0
        self._fps = 0.0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)

        # ---- 主角度 (大字体) ----
        self._roll_label = self._make_value_row(layout, 'ROLL', '#FF8020')
        self._pitch_label = self._make_value_row(layout, 'PITCH', '#20C0FF')
        self._yaw_label = self._make_value_row(layout, 'YAW', '#40FF40')

        layout.addSpacing(8)

        # ---- 陀螺仪 ----
        title = QLabel('GYRO (deg/s)')
        title.setStyleSheet('color: #888; font-size: 10px; padding-left: 4px;')
        layout.addWidget(title)

        gyro_layout = QHBoxLayout()
        self._gyro_labels = []
        for axis in ['X', 'Y', 'Z']:
            lbl = QLabel(f'{axis}: --')
            lbl.setStyleSheet('color: #bbb; font: 12px "Consolas";')
            gyro_layout.addWidget(lbl)
            self._gyro_labels.append(lbl)
        layout.addLayout(gyro_layout)

        # ---- 加速度计 ----
        title = QLabel('ACCEL (g)')
        title.setStyleSheet('color: #888; font-size: 10px; padding-left: 4px; margin-top: 6px;')
        layout.addWidget(title)

        acc_layout = QHBoxLayout()
        self._acc_labels = []
        for axis in ['X', 'Y', 'Z']:
            lbl = QLabel(f'{axis}: --')
            lbl.setStyleSheet('color: #bbb; font: 12px "Consolas";')
            acc_layout.addWidget(lbl)
            self._acc_labels.append(lbl)
        layout.addLayout(acc_layout)

        layout.addSpacing(8)

        # ---- 温度和帧率 ----
        info_layout = QHBoxLayout()
        self._temp_label = QLabel('TEMP: --°C')
        self._temp_label.setStyleSheet('color: #ffa040; font: 11px "Consolas";')
        self._fps_label = QLabel('FPS: --')
        self._fps_label.setStyleSheet('color: #60d0ff; font: 11px "Consolas";')
        info_layout.addWidget(self._temp_label)
        info_layout.addWidget(self._fps_label)
        info_layout.addStretch()
        layout.addLayout(info_layout)

        layout.addStretch()

    def _make_value_row(self, layout, label_text, color):
        row = QHBoxLayout()
        row.setSpacing(6)

        lbl = QLabel(label_text)
        lbl.setFixedWidth(50)
        lbl.setStyleSheet(f'color: {color}; font: bold 11px "Consolas";')

        val = QLabel('--.--°')
        val.setStyleSheet(f'color: #fff; font: bold 28px "Consolas";')

        row.addWidget(lbl)
        row.addWidget(val)
        row.addStretch()
        layout.addLayout(row)
        return val

    def update_data(self, imu):
        """更新所有数值显示"""
        self._roll = imu.roll
        self._pitch = imu.pitch
        self._yaw = imu.yaw
        self._gyro = [imu.gyro_x, imu.gyro_y, imu.gyro_z]
        self._acc = [imu.acc_x, imu.acc_y, imu.acc_z]
        self._temp = imu.temperature
        self._fps = imu.frame_rate

        self._roll_label.setText(f'{imu.roll:+.2f}°')
        self._pitch_label.setText(f'{imu.pitch:+.2f}°')
        self._yaw_label.setText(f'{imu.yaw:+.2f}°')

        for i, lbl in enumerate(self._gyro_labels):
            lbl.setText(f'{["X","Y","Z"][i]}: {self._gyro[i]:+.3f}')

        for i, lbl in enumerate(self._acc_labels):
            lbl.setText(f'{["X","Y","Z"][i]}: {self._acc[i]:+.4f}')

        self._temp_label.setText(f'TEMP: {imu.temperature:.1f}°C')
        self._fps_label.setText(f'FPS: {imu.frame_rate:.0f} Hz')

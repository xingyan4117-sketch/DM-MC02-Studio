"""
串口通信工作线程
在独立 QThread 中异步读写串口，避免阻塞 UI
"""
import struct
import time
from PySide6.QtCore import QThread, Signal, QMutex, QMutexLocker
from PySide6.QtSerialPort import QSerialPort, QSerialPortInfo
from protocol import VOFAParser, VOFAData, IMUData


def _read_serial_chunk(serial: QSerialPort, wait_ms: int = 50) -> bytes:
    """Wait for incoming bytes and return one available chunk."""
    available = serial.bytesAvailable()
    if available <= 0:
        if not serial.waitForReadyRead(wait_ms):
            return b''
        available = serial.bytesAvailable()

    if available <= 0:
        return b''

    data = serial.read(available)
    return bytes(data.data()) if data else b''


class SerialWorker(QThread):
    """串口读写工作线程"""

    # 信号
    connected = Signal(str)          # 连接成功 (port_name)
    disconnected = Signal()          # 断开连接
    error = Signal(str)              # 错误消息
    imu_data = Signal(IMUData)       # IMU 数据
    raw_frame = Signal(VOFAData)     # 原始 VOFA 帧（调试用）
    frame_rate_update = Signal(float)  # 帧率更新
    raw_bytes_update = Signal(int, int, int)  # 总字节数, 缓冲区字节数, 已解析帧数

    def __init__(self, parent=None):
        super().__init__(parent)
        self._serial: QSerialPort | None = None
        self._port_name: str = ""
        self._baud_rate: int = 921600
        self._running: bool = False
        self._mutex = QMutex()
        self._parser = VOFAParser()
        self._read_buffer = bytearray()
        self._frame_count = 0
        self._raw_byte_count = 0
        self._last_stats_time = time.perf_counter()

    def set_port(self, port_name: str, baud_rate: int = 921600):
        """设置串口参数（需在 connect 前调用）"""
        self._port_name = port_name
        self._baud_rate = baud_rate

    def run(self):
        """线程主循环"""
        self._running = True

        # 打开串口
        with QMutexLocker(self._mutex):
            self._serial = QSerialPort()
            self._serial.setPortName(self._port_name)
            self._serial.setBaudRate(self._baud_rate)
            self._serial.setDataBits(QSerialPort.Data8)
            self._serial.setParity(QSerialPort.NoParity)
            self._serial.setStopBits(QSerialPort.OneStop)
            self._serial.setFlowControl(QSerialPort.NoFlowControl)

        if not self._serial.open(QSerialPort.ReadWrite):
            self.error.emit(f"无法打开串口 {self._port_name}")
            self._running = False
            return

        self._serial.clear()
        self.connected.emit(self._port_name)
        self._parser.reset()
        self._frame_count = 0
        self._raw_byte_count = 0
        self._last_stats_time = time.perf_counter()

        # 读循环
        while self._running:
            with QMutexLocker(self._mutex):
                if self._serial is None or not self._serial.isOpen():
                    break
                data = _read_serial_chunk(self._serial)

            if data:
                self._process_data(data)

        # 清理
        with QMutexLocker(self._mutex):
            if self._serial and self._serial.isOpen():
                self._serial.close()
            self._serial = None

        self.disconnected.emit()

    def _process_data(self, data: bytes):
        """处理接收到的原始数据"""
        self._raw_byte_count += len(data)
        frames = self._parser.feed(data)

        for vofa in frames:
            self._frame_count += 1
            imu = IMUData.from_vofa(vofa)
            self.imu_data.emit(imu)
            self.raw_frame.emit(vofa)

        # 每秒更新一次帧率
        now = time.perf_counter()
        if now - self._last_stats_time >= 1.0:
            self.frame_rate_update.emit(self._parser.fps)
            self.raw_bytes_update.emit(
                self._raw_byte_count,
                self._parser.buffer_size,
                self._frame_count,
            )
            self._last_stats_time = now

    def stop(self):
        """停止线程"""
        self._running = False
        # 唤醒可能阻塞在 waitForReadyRead 的线程
        with QMutexLocker(self._mutex):
            if self._serial and self._serial.isOpen():
                pass  # QSerialPort 的 wait 会因线程退出而中断

        if not self.wait(2000):
            self.terminate()
            self.wait()

    def send_raw(self, data: bytes):
        """发送原始字节到串口"""
        with QMutexLocker(self._mutex):
            if self._serial and self._serial.isOpen():
                self._serial.write(data)

    @staticmethod
    def list_ports() -> list[dict]:
        """列出可用串口"""
        ports = []
        for info in QSerialPortInfo.availablePorts():
            ports.append({
                'name': info.portName(),
                'description': info.description(),
                'manufacturer': info.manufacturer(),
                'vid': f"{info.vendorIdentifier():04X}" if info.vendorIdentifier() else "",
                'pid': f"{info.productIdentifier():04X}" if info.productIdentifier() else "",
                'serial': info.serialNumber(),
            })
        return ports

    @staticmethod
    def find_dm_mc02() -> list[dict]:
        """
        尝试自动查找 DM-MC02 设备
        STM32 USB CDC 通常显示为 "STMicroelectronics" 或 "USB 串行设备"
        """
        candidates = []
        for info in QSerialPortInfo.availablePorts():
            desc = info.description().lower()
            mfg = info.manufacturer().lower()
            vid = info.vendorIdentifier()
            pid = info.productIdentifier()

            # STM32 USB CDC 特征
            is_stm = (
                vid == 0x0483 or  # STMicroelectronics VID
                'stm' in desc or 'stm' in mfg or
                'stmicro' in desc or 'stmicro' in mfg or
                'usb serial' in desc or
                'virtual com' in desc
            )

            candidates.append({
                'name': info.portName(),
                'description': info.description(),
                'manufacturer': info.manufacturer(),
                'likely_dm_mc02': is_stm,
            })

        # 优先返回 STM32 设备
        candidates.sort(key=lambda x: (not x['likely_dm_mc02'], x['name']))
        return candidates

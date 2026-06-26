"""
DM-MC02 通信协议解析器
支持 VOFA+ FireWater 高速数据流 + 自定义 A5 5A 命令帧协议
"""
import struct
from dataclasses import dataclass, field
from typing import Optional, Callable
import time
import math


# ============================================================
# VOFA+ FireWater 协议
# ============================================================

@dataclass
class VOFAData:
    """一帧 VOFA+ 数据"""
    channels: list[float] = field(default_factory=list)
    channel_count: int = 0
    timestamp: float = 0.0
    frame_rate: float = 0.0


class VOFAParser:
    """
    VOFA+ FireWater 协议解析器（状态机）
    
    FireWater 格式:
        [float32(chan0)] [float32(chan1)] ... [float32(chanN)] [00 00 80 7F]
    
    帧尾 00 00 80 7F 是 float32 的 +infinity
    """

    FRAME_TAIL = b'\x00\x00\x80\x7f'
    FLOAT_SIZE = 4

    def __init__(self):
        self._buffer = bytearray()
        self._frame_count = 0
        self._last_time = time.perf_counter()
        self._fps = 0.0
        self._on_frame: Optional[Callable[[VOFAData], None]] = None

    def set_callback(self, callback: Callable[[VOFAData], None]):
        """设置帧回调"""
        self._on_frame = callback

    def feed(self, data: bytes) -> list[VOFAData]:
        """
        喂入原始字节，返回解析出的完整帧列表
        也通过回调通知
        """
        self._buffer.extend(data)
        frames = []

        while True:
            # 查找帧尾
            tail_pos = self._buffer.find(self.FRAME_TAIL)
            if tail_pos < 0:
                break

            # 提取帧数据（不含帧尾4字节）
            frame_bytes = self._buffer[:tail_pos]
            self._buffer = self._buffer[tail_pos + 4:]

            if len(frame_bytes) == 0:
                continue

            # 解析 float32 数组
            channel_count = len(frame_bytes) // self.FLOAT_SIZE
            if channel_count == 0:
                continue

            channels = []
            for i in range(channel_count):
                offset = i * self.FLOAT_SIZE
                try:
                    val = struct.unpack('<f', frame_bytes[offset:offset + self.FLOAT_SIZE])[0]
                    channels.append(val)
                except struct.error:
                    channels.append(0.0)

            # 计算帧率
            now = time.perf_counter()
            self._frame_count += 1
            if self._frame_count % 50 == 0:
                elapsed = now - self._last_time
                if elapsed > 0:
                    self._fps = 50.0 / elapsed
                self._last_time = now

            vofa_data = VOFAData(
                channels=channels,
                channel_count=channel_count,
                timestamp=now,
                frame_rate=self._fps
            )

            frames.append(vofa_data)

            if self._on_frame:
                self._on_frame(vofa_data)

        return frames

    @property
    def fps(self) -> float:
        return self._fps

    @property
    def buffer_size(self) -> int:
        return len(self._buffer)

    def reset(self):
        self._buffer.clear()
        self._frame_count = 0


# ============================================================
# 自定义 A5 5A 命令帧协议（扩展用）
# ============================================================

@dataclass
class CmdFrame:
    """自定义命令帧"""
    type: int = 0
    payload: bytes = b''
    crc: int = 0
    crc_ok: bool = False


class CmdProtocol:
    """
    自定义帧协议
    
    帧格式:
        A5 5A | TYPE(1) | LEN(2 LE) | PAYLOAD(N) | CRC16(2 LE)
    """

    HEADER = b'\xA5\x5A'
    HEADER_SIZE = 2
    TYPE_SIZE = 1
    LEN_SIZE = 2
    CRC_SIZE = 2
    MIN_FRAME = HEADER_SIZE + TYPE_SIZE + LEN_SIZE + CRC_SIZE  # 7

    # 帧类型常量
    # 上行（Board → PC）
    TYPE_DATA_IMU = 0x01
    TYPE_DATA_MOTOR = 0x02
    TYPE_DATA_CAN = 0x03
    TYPE_DATA_SYS_STATUS = 0x04
    TYPE_RESP_ACK = 0x0F
    TYPE_RESP_INFO = 0x1F
    TYPE_EVENT_ERROR = 0xFF

    # 下行（PC → Board）
    TYPE_CMD_PING = 0x10
    TYPE_CMD_SYS_RESET = 0x11
    TYPE_CMD_SYS_INFO = 0x12
    TYPE_CMD_IMU_CFG = 0x20
    TYPE_CMD_IMU_CALIB = 0x21
    TYPE_CMD_MOTOR_ENABLE = 0x30
    TYPE_CMD_MOTOR_CTRL = 0x31
    TYPE_CMD_MOTOR_HOME = 0x32
    TYPE_CMD_MOTOR_EMERGENCY = 0x33
    TYPE_CMD_PID_GET = 0x40
    TYPE_CMD_PID_SET = 0x41
    TYPE_CMD_PID_SAVE = 0x42
    TYPE_CMD_PID_LOAD = 0x43
    TYPE_CMD_CAN_PASSTHROUGH = 0x50
    TYPE_CMD_CAN_FILTER = 0x51
    TYPE_CMD_FLASH_READ = 0x60
    TYPE_CMD_FLASH_WRITE = 0x61
    TYPE_CMD_FLASH_ERASE = 0x62
    TYPE_CMD_DATA_STREAM = 0x70

    @classmethod
    def crc16(cls, data: bytes) -> int:
        """Modbus CRC16"""
        crc = 0xFFFF
        for byte in data:
            crc ^= byte
            for _ in range(8):
                if crc & 0x0001:
                    crc = (crc >> 1) ^ 0xA001
                else:
                    crc >>= 1
        return crc

    @classmethod
    def pack_frame(cls, frame_type: int, payload: bytes = b'') -> bytes:
        """打包命令帧"""
        header = cls.HEADER
        type_byte = bytes([frame_type])
        length = struct.pack('<H', len(payload))
        body = header + type_byte + length + payload
        crc = cls.crc16(body)
        return body + struct.pack('<H', crc)

    @classmethod
    def parse_buffer(cls, buffer: bytearray) -> list[CmdFrame]:
        """从缓冲区解析帧（消费已解析的字节）"""
        frames = []
        while True:
            idx = buffer.find(cls.HEADER)
            if idx < 0:
                break
            if idx > 0:
                del buffer[:idx]

            if len(buffer) < cls.MIN_FRAME:
                break

            frame_type = buffer[2]
            payload_len = struct.unpack('<H', buffer[3:5])[0]
            expected_len = cls.HEADER_SIZE + cls.TYPE_SIZE + cls.LEN_SIZE + payload_len + cls.CRC_SIZE

            if len(buffer) < expected_len:
                break

            body = buffer[:expected_len - cls.CRC_SIZE]
            crc_received = struct.unpack('<H', buffer[expected_len - 2:expected_len])[0]
            crc_calc = cls.crc16(body)

            payload = bytes(buffer[5:5 + payload_len])

            frames.append(CmdFrame(
                type=frame_type,
                payload=payload,
                crc=crc_received,
                crc_ok=(crc_received == crc_calc)
            ))

            del buffer[:expected_len]

        return frames


# ============================================================
# IMU 数据模型
# ============================================================

@dataclass
class IMUData:
    """IMU 姿态数据"""
    roll: float = 0.0      # 横滚角 (deg)
    pitch: float = 0.0     # 俯仰角 (deg)
    yaw: float = 0.0       # 偏航角 (deg)
    gyro_x: float = 0.0    # 陀螺仪 X (deg/s)
    gyro_y: float = 0.0    # 陀螺仪 Y (deg/s)  
    gyro_z: float = 0.0    # 陀螺仪 Z (deg/s)
    acc_x: float = 0.0     # 加速度 X (g)
    acc_y: float = 0.0     # 加速度 Y (g)
    acc_z: float = 0.0     # 加速度 Z (g)
    temperature: float = 0.0  # IMU 温度 (°C)
    frame_rate: float = 0.0   # 帧率 (Hz)

    @classmethod
    def from_vofa(cls, vofa: VOFAData) -> 'IMUData':
        """从 VOFA+ 数据构造 IMUData"""
        ch = vofa.channels
        return cls(
            roll=math.degrees(ch[0]) if len(ch) > 0 else 0.0,
            pitch=math.degrees(ch[1]) if len(ch) > 1 else 0.0,
            yaw=math.degrees(ch[2]) if len(ch) > 2 else 0.0,
            gyro_x=ch[3] if len(ch) > 3 else 0.0,
            gyro_y=ch[4] if len(ch) > 4 else 0.0,
            gyro_z=ch[5] if len(ch) > 5 else 0.0,
            acc_x=ch[6] if len(ch) > 6 else 0.0,
            acc_y=ch[7] if len(ch) > 7 else 0.0,
            acc_z=ch[8] if len(ch) > 8 else 0.0,
            temperature=ch[9] if len(ch) > 9 else 0.0,
            frame_rate=vofa.frame_rate,
        )


@dataclass
class DeviceState:
    """设备状态快照"""
    connected: bool = False
    port_name: str = ""
    baud_rate: int = 921600
    runtime: float = 0.0
    frame_count: int = 0
    frame_rate: float = 0.0
    error_count: int = 0
    last_imu: Optional[IMUData] = None

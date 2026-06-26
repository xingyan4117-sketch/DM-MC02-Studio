# DM-MC02 云台开发板 — 上位机全功能适配设计方案

> 目标：为达妙 DM-MC02 开发板构建一个完整的 PC 端上位机，覆盖所有硬件功能模块的调试、监控与配置。

---

## 一、现有固件通信基础盘点

### 1.1 通信物理层

| 通道 | 外设 | 方向 | 当前用途 |
|------|------|------|----------|
| **USB CDC (HS)** | USB_OTG_HS | 双向 | VOFA+ 数据上传（仅发不收） |
| **FDCAN1** | fdcan1 | 双向 | 电机驱动器通信 |
| **FDCAN2** | fdcan2 | 双向 | 电机驱动器通信 |
| **FDCAN3** | fdcan3 | 双向 | 电机驱动器通信 |
| **UART1** | usart1 | 双向 | 功能测试（中断接收） |
| **UART2** | usart2 | RS485 | 功能测试 |
| **UART3** | usart3 | RS485 | 功能测试 |
| **UART7** | uart7 | 双向 | 功能测试 |
| **UART10** | usart10 | 双向 | 功能测试 |
| **SPI1** | spi1 | — | BMI088 陀螺仪 |
| **SPI2** | spi2 | — | 扩展 SPI |
| **SPI6** | spi6 | — | 扩展 SPI |
| **OSPI2** | octospi2 | — | W25Q64 8MB Flash |
| **ADC1** | adc1 | — | 模拟采集 |

### 1.2 数据协议现状

**VOFA+ FireWater 协议：**
```
帧格式: [float32_0][float32_1]...[float32_N][0x00][0x00][0x80][0x7F]
通道0: imuAngle[0] (Roll)
通道1: imuAngle[1] (Pitch)
通道2: imuAngle[2] (Yaw)
频率: ~1kHz (ImuTask osDelay(1))
```

**CAN 协议：**
- 标准帧 ID (11-bit)，传统 CAN 模式 (FDCAN_CLASSIC_CAN)
- 滤波器：范围模式 0x000~0x000（全收）
- FIFO0 中断回调，8 字节 payload
- `fdcanx_send_data()` / `fdcanx_receive()` 封装

### 1.3 关键瓶颈 —— USB CDC 接收端缺失！

```c
// usbd_cdc_if.c — CDC_Receive_HS()
// 当前实现：仅重新装载接收缓冲区，完全未处理接收数据！
static int8_t CDC_Receive_HS(uint8_t* Buf, uint32_t *Len)
{
    USBD_CDC_SetRxBuffer(&hUsbDeviceHS, &Buf[0]);
    USBD_CDC_ReceivePacket(&hUsbDeviceHS);
    return (USBD_OK);
    // ⚠️ Buf 中的数据没有被使用！没有回调给任何任务！
}
```

**这是上位机开发的首要前提**：必须先在固件侧实现 USB CDC 接收解析，否则上位机只能"看"不能"控"。

---

## 二、通信协议设计 —— 自定义帧协议

### 2.1 设计原则

- **统一通道**：全部走 USB CDC，CAN 数据通过 USB 透传
- **帧结构清晰**：固定头部 + 可变载荷 + CRC 校验
- **双向对称**：上位机发命令 → 下位机回确认/数据
- **向下兼容**：保留 VOFA+ FireWater 格式作为高速数据流通道

### 2.2 帧格式定义

```
┌─────────┬─────────┬────────┬──────────┬──────────┬──────────┬─────────┐
│  HEAD0  │  HEAD1  │  TYPE  │  LEN_L   │  LEN_H   │ PAYLOAD  │  CRC16  │
│  0xA5   │  0x5A   │ 1 byte │ 1 byte   │ 1 byte   │ N bytes  │ 2 bytes │
└─────────┴─────────┴────────┴──────────┴──────────┴──────────┴─────────┘
```

| 字段 | 偏移 | 大小 | 说明 |
|------|------|------|------|
| HEAD0 | 0 | 1 | 帧头 0xA5 |
| HEAD1 | 1 | 1 | 帧头 0x5A |
| TYPE | 2 | 1 | 帧类型（见下表） |
| LEN_L | 3 | 1 | 载荷长度低字节 |
| LEN_H | 4 | 1 | 载荷长度高字节 |
| PAYLOAD | 5 | N | 变长载荷 |
| CRC16 | 5+N | 2 | Modbus CRC16（大端） |

最小帧长 = 7 字节（N=0）；最大帧长 = 2048 字节（受 USB CDC 缓冲区限制）。

### 2.3 帧类型定义

#### 下行帧（PC → Board）

| TYPE | 名称 | 载荷 | 说明 |
|------|------|------|------|
| `0x10` | CMD_PING | 无 | 心跳检测 |
| `0x11` | CMD_SYS_RESET | uint8 mode | 系统复位（0=软复位,1=进Bootloader） |
| `0x12` | CMD_SYS_INFO | 无 | 请求系统信息 |
| `0x20` | CMD_IMU_CFG | IMU配置结构体 | 配置 IMU 采样率/滤波器参数 |
| `0x21` | CMD_IMU_CALIB | uint8 axis | 陀螺仪校准（0=全部,1=X,2=Y,3=Z） |
| `0x30` | CMD_MOTOR_ENABLE | uint8 id, uint8 enable | 电机使能/失能 |
| `0x31` | CMD_MOTOR_CTRL | 电机控制结构体 | 位置/速度/力矩控制 |
| `0x32` | CMD_MOTOR_HOME | uint8 id | 电机回零 |
| `0x33` | CMD_MOTOR_EMERGENCY | 无 | 全部电机紧急停止 |
| `0x40` | CMD_PID_GET | uint8 motor_id, uint8 loop | 读取 PID 参数 |
| `0x41` | CMD_PID_SET | PID参数结构体 | 设置 PID 参数 |
| `0x42` | CMD_PID_SAVE | uint8 motor_id | 保存 PID 到 Flash |
| `0x43` | CMD_PID_LOAD | uint8 motor_id | 从 Flash 加载 PID |
| `0x50` | CMD_CAN_PASSTHROUGH | CAN透传结构体 | PC→CAN 总线注入帧 |
| `0x51` | CMD_CAN_FILTER | CAN滤波配置 | 配置 CAN 上报过滤规则 |
| `0x60` | CMD_FLASH_READ | uint32 addr, uint16 len | 读取 W25Q64 |
| `0x61` | CMD_FLASH_WRITE | uint32 addr, uint8[] data | 写入 W25Q64 |
| `0x62` | CMD_FLASH_ERASE | uint32 addr, uint8 size | 擦除 Flash 扇区 |
| `0x70` | CMD_DATA_STREAM | uint8 enable, uint8 rate | 数据流开关与频率控制 |
| `0x71` | CMD_DATA_CHANNEL | 通道配置数组 | 配置数据流通道选择 |
| `0xF0` | CMD_DEBUG | uint8 level, string msg | 调试信息/日志控制 |

#### 上行帧（Board → PC）

| TYPE | 名称 | 载荷 | 说明 |
|------|------|------|------|
| `0x01` | DATA_IMU | IMU数据结构体 | IMU 原始+解算数据 |
| `0x02` | DATA_MOTOR | 电机状态结构体 | 电机位置/速度/电流/温度 |
| `0x03` | DATA_CAN | CAN帧结构体 | CAN 总线监测数据 |
| `0x04` | DATA_SYS_STATUS | 系统状态结构体 | CPU占用/内存/温度/电压 |
| `0x05` | DATA_STREAM | 自定义数据流 | 按通道配置的多路数据 |
| `0x0F` | RESP_ACK | uint8 cmd_type, uint8 code | 命令确认（code: 0=OK） |
| `0x1F` | RESP_INFO | 字符串 | 系统信息/调试输出 |
| `0xFF` | EVENT_ERROR | uint16 code, string msg | 异常事件上报 |

### 2.4 高速数据流（保留 VOFA+ 兼容）

在高频采样场景（IMU 1kHz, 电机 1kHz），使用优化后的 FireWater 兼容流：

```
流模式切换命令：
  CMD_DATA_STREAM(enable=1, rate=0)  → 启动流模式
  CMD_DATA_STREAM(enable=0)          → 停止流模式

流模式数据格式：
  FireWater 兼容: [float32_0]...[float32_N][0x00 0x00 0x80 0x7F]
  
  通道映射（通过 CMD_DATA_CHANNEL 配置）：
    通道0: Roll (deg)
    通道1: Pitch (deg)
    通道2: Yaw (deg)
    通道3: GyroX (deg/s)
    通道4: GyroY (deg/s)
    通道5: GyroZ (deg/s)
    通道6: AccX (g)
    通道7: AccY (g)
    通道8: AccZ (g)
    通道9: IMU_Temp (°C)
    通道10-13: Motor1 位置/速度/电流/温度
    通道14-17: Motor2 位置/速度/电流/温度
    ...最多 32 通道
```

---

## 三、固件侧改造方案

### 3.1 新增模块：协议引擎 `protocol_engine`

```
Core/
├── Inc/
│   └── protocol_engine.h      ← 协议头文件（帧结构、命令枚举、回调声明）
└── Src/
    └── protocol_engine.c       ← 协议引擎实现（解析、组包、CRC、分发）
```

**核心功能：**

```c
// 协议引擎初始化
void protocol_engine_init(void);

// USB CDC 接收回调中调用（轮询模式）
// 在 DefaultTask 的循环中每秒调用
void protocol_rx_poll(void);

// 发送响应帧
uint8_t protocol_send_frame(uint8_t type, uint8_t* payload, uint16_t len);

// 命令处理回调注册
typedef void (*cmd_handler_t)(uint8_t* payload, uint16_t len);
void protocol_register_handler(uint8_t cmd_type, cmd_handler_t handler);

// CRC16 计算
uint16_t protocol_crc16(uint8_t* data, uint16_t len);
```

### 3.2 USB CDC 接收改造

```c
// usbd_cdc_if.c — CDC_Receive_HS() 改造
static int8_t CDC_Receive_HS(uint8_t* Buf, uint32_t *Len)
{
    // 将接收数据存入环形缓冲区
    ringbuf_write(&cdc_rx_ringbuf, Buf, *Len);
    
    USBD_CDC_SetRxBuffer(&hUsbDeviceHS, &Buf[0]);
    USBD_CDC_ReceivePacket(&hUsbDeviceHS);
    return (USBD_OK);
}
```

### 3.3 FreeRTOS 任务调整

| 任务 | 优先级 | 栈 | 新增/修改 |
|------|--------|-----|-----------|
| **ProtocolTask** ⭐ 新增 | osPriorityHigh | 512 | 协议帧解析与命令分发 |
| DefaultTask | osPriorityNormal | 128 | 增加 CDC 接收轮询 |
| ImuTask | osPriorityHigh | 1024 | 改为流模式输出，支持开关 |
| KeyTask | osPriorityRealtime | 128 | 不变 |
| LcdTask | osPriorityNormal | 256 | 不变 |
| FunTest | osPriorityBelowNormal | 128 | 需要大幅重写为功能控制 |

### 3.4 新增命令处理模块

```c
// cmd_handlers.c — 各命令的具体实现
void handle_ping(...);           // 心跳
void handle_sys_info(...);       // 返回固件版本/HAL版本/芯片UID/运行时间
void handle_imu_config(...);     // IMU 参数配置
void handle_imu_calib(...);      // 触发陀螺仪校准
void handle_motor_enable(...);   // 电机使能
void handle_motor_control(...);  // 电机位置/速度/力矩控制
void handle_motor_home(...);     // 回零
void handle_motor_emergency(...);// 急停
void handle_pid_get(...);        // 读取 PID
void handle_pid_set(...);        // 设置 PID
void handle_pid_save(...);       // 保存 PID 到 Flash
void handle_pid_load(...);       // 从 Flash 加载 PID
void handle_can_passthrough(...);// CAN 透传
void handle_can_filter(...);     // CAN 过滤配置
void handle_flash_read(...);     // Flash 读取
void handle_flash_write(...);    // Flash 写入
void handle_flash_erase(...);    // Flash 擦除
void handle_data_stream(...);    // 数据流控制
void handle_data_channel(...);   // 数据流通道配置
```

---

## 四、上位机技术架构

### 4.1 技术选型

| 层面 | 技术 | 理由 |
|------|------|------|
| **框架** | PySide6 (Qt 6.x) | Qt 原生绑定，跨平台，你的 Qt 环境直接可用 |
| **3D 渲染** | PyOpenGL + ModernGL | 高性能 3D 姿态可视化 |
| **实时波形** | pyqtgraph | 专为高速实时数据设计的绘图库，GPU加速 |
| **串口通信** | pyserial | USB CDC 虚拟串口通信 |
| **CAN 分析** | python-can | 可选：配合 CAN-to-USB 适配器独立监控 |
| **数据存储** | SQLite + HDF5 | SQLite 存配置，HDF5 存高速采集数据 |
| **打包分发** | Nuitka | 编译为独立 exe，无需 Python 环境 |

### 4.2 项目目录结构

```
dm_mc02_studio/
├── main.py                          # 程序入口
├── app/
│   ├── __init__.py
│   ├── main_window.py               # 主窗口（Tab 容器）
│   ├── theme.py                     # 暗色/亮色主题
│   └── resources.qrc                # Qt 资源文件
├── ui/
│   ├── __init__.py
│   ├── dashboard/
│   │   ├── dashboard_widget.py      # 仪表盘主面板
│   │   ├── attitude_3d.py           # 3D 姿态渲染 (OpenGL)
│   │   ├── imu_display.py           # IMU 数据数值显示
│   │   └── status_bar.py            # 系统状态栏
│   ├── waveform/
│   │   ├── waveform_widget.py       # 波形显示面板
│   │   ├── channel_selector.py      # 通道选择器
│   │   └── cursor_tool.py           # 游标测量工具
│   ├── motor/
│   │   ├── motor_control.py         # 电机控制面板
│   │   ├── motor_status.py          # 电机实时状态
│   │   └── motor_config.py          # 电机参数配置
│   ├── pid_tuner/
│   │   ├── pid_panel.py             # PID 整定面板
│   │   ├── pid_curve.py             # 阶跃响应曲线
│   │   └── pid_profile.py           # PID 参数文件管理
│   ├── can_monitor/
│   │   ├── can_table.py             # CAN 帧表
│   │   ├── can_filter.py            # CAN 过滤配置
│   │   ├── can_transmit.py          # CAN 发送面板
│   │   └── dbc_loader.py            # DBC 文件加载
│   ├── data_logger/
│   │   ├── logger_control.py        # 录制控制
│   │   ├── replay_panel.py          # 回放面板
│   │   └── export_dialog.py         # 数据导出
│   ├── flash_tool/
│   │   ├── flash_explorer.py        # Flash 内容浏览器
│   │   └── flash_ops.py             # Flash 读写擦操作
│   └── settings/
│       ├── settings_dialog.py       # 设置对话框
│       └── calibration.py           # 校准向导
├── core/
│   ├── __init__.py
│   ├── serial_manager.py            # 串口连接管理
│   ├── protocol.py                  # 协议编解码（帧打包/解析/CRC）
│   ├── data_buffer.py               # 环形数据缓冲区（线程安全）
│   ├── stream_decoder.py            # 高速数据流解码（FireWater & 自定义）
│   └── device_manager.py            # 设备状态机（断开/连接/运行/错误）
├── models/
│   ├── __init__.py
│   ├── imu_data.py                  # IMU 数据模型
│   ├── motor_data.py                # 电机数据模型
│   ├── can_frame.py                 # CAN 帧数据模型
│   ├── pid_params.py                # PID 参数模型
│   └── device_config.py             # 设备配置模型
├── workers/
│   ├── __init__.py
│   ├── serial_worker.py             # 串口收发线程（QThread）
│   ├── protocol_worker.py           # 协议解析线程
│   └── data_logger_worker.py        # 数据记录线程
├── config/
│   ├── default_config.json          # 默认配置
│   └── pid_profiles/                # PID 参数文件目录
├── docs/
│   └── protocol_spec.md             # 协议规范文档
├── tests/
│   ├── test_protocol.py             # 协议单元测试
│   └── test_simulator.py            # 下位机模拟器（用于无硬件开发）
└── build.py                         # Nuitka 打包脚本
```

### 4.3 主窗口布局

```
┌──────────────────────────────────────────────────────────────┐
│  DM-MC02 Studio                                [_][□][×]    │
├──────────────────────────────────────────────────────────────┤
│  [仪表盘] [波形] [电机控制] [PID整定] [CAN监控] [数据记录]  │  ← 顶部 Tab
│  [Flash工具] [设置]                                         │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌───────────────────────┐  ┌───────────────────────────┐   │
│  │                       │  │                           │   │
│  │   3D 姿态渲染         │  │   Roll:  +12.35°          │   │
│  │   (OpenGL Widget)     │  │   Pitch:  -3.21°          │   │
│  │                       │  │   Yaw:   +45.67°          │   │
│  │                       │  │                           │   │
│  │                       │  │   GyroX:  1.23 °/s        │   │
│  │                       │  │   GyroY: -0.45 °/s        │   │
│  │                       │  │   GyroZ:  0.12 °/s        │   │
│  │                       │  │                           │   │
│  └───────────────────────┘  │   Temp:   39.8°C          │   │
│                              │   Freq:   998 Hz          │   │
│  ┌──────────────────────────┴───────────────────────────┐   │
│  │  ●已连接  COM5  │ 运行时间: 02:34:15  │ 错误: 0    │   │  ← 状态栏
│  └──────────────────────────────────────────────────────┘   │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

### 4.4 核心线程模型

```
┌──────────────────────┐
│    GUI 主线程        │  PySide6 事件循环，UI 渲染
│  (MainWindow + Tabs) │
└──────┬───────────────┘
       │ signals / slots
       │
┌──────▼───────────────┐     ┌──────────────────────┐
│  SerialWorker        │────▶│  ProtocolWorker      │
│  (QThread)           │     │  (QThread)           │
│                      │     │                      │
│  • 串口读写          │     │  • 帧同步与解析      │
│  • 原始字节 → 队列   │     │  • CRC 校验          │
│  • 流模式高速转储    │     │  • 命令分发          │
│                      │     │  • 自动回复 ACK      │
│                      │     │  • 数据模型更新      │
└──────────────────────┘     └──────┬───────────────┘
                                    │
                    ┌───────────────┼───────────────┐
                    │               │               │
            ┌───────▼──┐   ┌───────▼──┐   ┌───────▼──────┐
            │1kHz Timer│   │DataLogger│   │   GUI Update │
            │ (波形刷新)│   │ Worker   │   │   (pyqtSignal)│
            └──────────┘   └──────────┘   └──────────────┘
```

---

## 五、功能模块详细设计

### 5.1 仪表盘（Dashboard）

**3D 姿态立方体：**
- OpenGL 渲染的三轴立方体，实时跟随 IMU 姿态
- 支持鼠标旋转/缩放/平移视角
- 显示参考坐标系（世界坐标系 vs 机体坐标系）
- 航向角用罗盘刻度环显示

**数据数值面板：**
- Roll/Pitch/Yaw 大字显示（颜色随正负变化）
- 陀螺仪/加速度计三轴原始值
- IMU 温度（带温度曲线微图）
- 数据刷新率实时显示

**系统状态指示：**
- CPU 占用率 (FreeRTOS 任务栈使用)
- 运行时间
- 错误计数
- 连接状态指示灯

### 5.2 波形显示（Waveform）

**功能特性：**
- 最多 8 通道同步显示（可滚动切换）
- pyqtgraph 实现 GPU 加速实时绘制
- 支持 XY 模式、FFT 频谱分析
- 游标测量（时间差、幅值差）
- 波形冻结、缩放、平移
- 通道颜色自定义
- 自动量程/手动量程切换
- 触发模式（上升沿/下降沿/自动）

**预设通道配置：**
- "IMU 姿态" → Roll/Pitch/Yaw
- "IMU 原始" → GyroXYZ + AccXYZ
- "电机状态" → 位置/速度/电流
- "全部通道" → 所有可用通道

### 5.3 电机控制（Motor Control）

**控制面板功能：**
- 电机选择（1~4，可多选）
- 控制模式切换：
  - 位置模式（目标角度）
  - 速度模式（目标转速）
  - 力矩模式（目标力矩）
- 目标值输入（滑块 + 数字输入 + 旋钮）
- 实时反馈显示：
  - 圆形进度条（位置/速度/电流）
  - 电机温度
  - 状态字（使能/故障/到位/堵转）
- 一键使能/失能
- 紧急停止按钮（红色醒目）

**高级功能：**
- 轨迹规划（梯形速度曲线、S 曲线）
- 多电机同步（电子齿轮）
- 回零/找原点
- 软限位设置

### 5.4 PID 整定（PID Tuner）

**参数配置：**
- 位置环 / 速度环 / 电流环 三层 PID
- KP, KI, KD, 输出限幅, 积分限幅
- 滑块粗调 + 数字输入精调
- 实时生效（无需复位）

**阶跃响应分析：**
- 发送阶跃指令 → 采集位置响应数据
- 实时显示响应曲线
- 自动计算：上升时间、超调量、稳态误差、调节时间
- 支持多次测试叠加对比

**参数管理：**
- 保存/加载参数文件（JSON）
- 参数版本对比
- 恢复默认参数
- 写入/读取板载 Flash

### 5.5 CAN 监控（CAN Monitor）

**帧列表显示：**
| 时间 | 通道 | ID | 类型 | DLC | Data(Hex) | Data(ASCII) |
|------|------|-----|------|-----|-----------|-------------|
| 12:34:56.789 | CAN1 | 0x520 | STD | 8 | 00 01 02 03 04 05 06 07 | ........ |

- 实时滚动，支持暂停
- 按 ID 过滤/高亮
- 按通道分组
- 帧速率统计

**CAN 发送面板：**
- 手动输入 ID + 数据
- 预定义帧模板
- 定时循环发送
- 支持标准帧/扩展帧

**DBC 文件支持：**
- 加载 DBC 文件解析信号名
- 信号值物理量显示
- 信号曲线绘制

### 5.6 数据记录与回放

**录制设置：**
- 选择录制通道
- 设置录制时长或手动停止
- 文件命名模板（含时间戳）

**回放控制：**
- 播放/暂停/停止
- 倍速播放（0.1x ~ 10x）
- 进度条拖拽
- 波形/数值/3D 同步回放

**数据导出：**
- CSV（通用表格）
- MATLAB .mat 文件
- 截图/录屏

### 5.7 Flash 存储工具

- W25Q64 8MB 空间映射显示
- 扇区擦除/整片擦除
- 十六进制数据查看器
- 文件上传/下载
- 参数区读写（PID 配置区）

### 5.8 设置与校准

- 串口选择 + 自动检测
- 语言切换（中文/English）
- 主题切换（暗色/亮色）
- IMU 校准向导（6 面静置）
- 电机参数配置
- 固件升级（通过 USB CDC 进入 Bootloader）

---

## 六、开发阶段规划

### 第一阶段：基础通信框架（约 2 周）

```
固件侧：
  □ protocol_engine.c/h — 帧编解码、CRC16
  □ USB CDC 接收环形缓冲区
  □ ProtocolTask FreeRTOS 任务
  □ CMD_PING / CMD_SYS_INFO 处理
  □ DATA_IMU / DATA_STREAM 数据上报

上位机侧：
  □ 项目工程搭建 (PySide6 + pyqtgraph)
  □ 主窗口框架 + Tab 布局
  □ 串口连接管理 (serial_manager)
  □ 协议编解码 (protocol.py)
  □ 仪表盘 — 3D 姿态 + 数值显示
  □ 波形显示 — 基础实时绘制
```

### 第二阶段：核心控制功能（约 2 周）

```
固件侧：
  □ CMD_MOTOR_ENABLE/CTRL/HOME/EMERGENCY
  □ CMD_PID_GET/SET/SAVE/LOAD
  □ CMD_CAN_PASSTHROUGH
  □ CMD_DATA_STREAM/CHANNEL

上位机侧：
  □ 电机控制面板
  □ PID 整定面板 + 阶跃响应
  □ CAN 监控面板
  □ 数据流通道配置
  □ 高速数据流解码器
```

### 第三阶段：进阶功能（约 2 周）

```
固件侧：
  □ CMD_FLASH_READ/WRITE/ERASE
  □ CMD_IMU_CALIB
  □ W25Q64 参数存储管理

上位机侧：
  □ Flash 工具
  □ 数据录制与回放
  □ DBC 文件支持
  □ IMU 校准向导
  □ 暗色主题 + 中文界面
  □ 设置面板
```

### 第四阶段：完善与发布（约 1 周）

```
  □ 下位机模拟器（Python 实现的虚拟设备，方便无硬件开发）
  □ 全功能集成测试
  □ 固件升级功能
  □ Nuitka 打包为独立 exe
  □ 使用文档编写
```

---

## 七、关键设计决策

### 7.1 为什么选 PySide6 而非 PyQt6？

- PySide6 是 Qt 官方维护，LGPL 许可商用友好
- API 几乎相同，迁移成本极低
- 你的环境已有 Qt 概念基础

### 7.2 为什么用 pyqtgraph 而非 matplotlib？

- pyqtgraph 为实时数据优化，支持 GPU 加速
- 1kHz 刷新毫无压力
- 原生集成 PySide6/PyQt，无需额外适配
- matplotlib 更适合静态出版级图表

### 7.3 为什么保留 VOFA+ FireWater 格式？

- 成熟高效：4字节帧尾同步，无 CRC 开销
- 1kHz 不间断数据流的最佳选择
- 与现有 ImuTask 代码兼容，改动最小
- 命令帧走自定义协议，数据流走 FireWater，职责分离

### 7.4 为什么用 Nuitka 打包？

- 将 Python 编译为 C → 真正的 exe
- 无需用户安装 Python 环境
- 比 PyInstaller 反编译难度高（代码保护）
- 启动速度更快

---

## 八、上位机界面预览示例代码

以下是一个最小可运行的仪表盘框架，展示核心架构：

```python
# main.py — 最小可运行框架
import sys
from PySide6.QtWidgets import (QApplication, QMainWindow, QTabWidget,
                                QWidget, QVBoxLayout, QLabel, QPushButton,
                                QStatusBar, QComboBox, QHBoxLayout)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtSerialPort import QSerialPort, QSerialPortInfo
import struct
import numpy as np

# ============ 协议层 ============
class Protocol:
    HEADER = b'\xA5\x5A'
    
    @staticmethod
    def crc16(data):
        crc = 0xFFFF
        for byte in data:
            crc ^= byte
            for _ in range(8):
                if crc & 0x0001:
                    crc = (crc >> 1) ^ 0xA001
                else:
                    crc >>= 1
        return struct.pack('<H', crc)
    
    @classmethod
    def pack_frame(cls, frame_type, payload=b''):
        length = struct.pack('<H', len(payload))
        frame = cls.HEADER + bytes([frame_type]) + length + payload
        return frame + cls.crc16(frame)
    
    @staticmethod
    def find_frame(data):
        """在字节流中查找完整帧，返回 (type, payload) 或 None"""
        idx = data.find(b'\xA5\x5A')
        if idx < 0 or len(data) < idx + 7:
            return None, None
        frame_type = data[idx + 2]
        payload_len = struct.unpack('<H', data[idx+3:idx+5])[0]
        frame_end = idx + 5 + payload_len + 2  # +2 for CRC
        if len(data) < frame_end:
            return None, None
        # TODO: CRC check
        payload = data[idx+5:idx+5+payload_len]
        return frame_type, payload, frame_end

# ============ 串口管理 ============
class SerialManager(QWidget):
    def __init__(self):
        super().__init__()
        self.serial = QSerialPort()
        self.serial.readyRead.connect(self.on_data)
        self.rx_buffer = b''
        self.setup_ui()
        
        # 定时刷新可用串口
        self.timer = QTimer()
        self.timer.timeout.connect(self.refresh_ports)
        self.timer.start(2000)
        self.refresh_ports()
    
    def setup_ui(self):
        layout = QHBoxLayout(self)
        self.port_combo = QComboBox()
        self.baud_combo = QComboBox()
        self.baud_combo.addItems(['115200', '921600', '1000000', '2000000'])
        self.baud_combo.setCurrentText('921600')
        self.connect_btn = QPushButton('连接')
        self.connect_btn.clicked.connect(self.toggle_connect)
        layout.addWidget(QLabel('串口:'))
        layout.addWidget(self.port_combo)
        layout.addWidget(QLabel('波特率:'))
        layout.addWidget(self.baud_combo)
        layout.addWidget(self.connect_btn)
        layout.addStretch()
    
    def refresh_ports(self):
        current = self.port_combo.currentText()
        self.port_combo.clear()
        for port in QSerialPortInfo.availablePorts():
            self.port_combo.addItem(port.portName())
        if current:
            idx = self.port_combo.findText(current)
            if idx >= 0:
                self.port_combo.setCurrentIndex(idx)
    
    def toggle_connect(self):
        if self.serial.isOpen():
            self.serial.close()
            self.connect_btn.setText('连接')
        else:
            self.serial.setPortName(self.port_combo.currentText())
            self.serial.setBaudRate(int(self.baud_combo.currentText()))
            if self.serial.open(QSerialPort.ReadWrite):
                self.connect_btn.setText('断开')
                # 发送 PING
                self.send_frame(0x10)
    
    def send_frame(self, frame_type, payload=b''):
        if self.serial.isOpen():
            self.serial.write(Protocol.pack_frame(frame_type, payload))
    
    def on_data(self):
        self.rx_buffer += self.serial.readAll().data()
        while True:
            result = Protocol.find_frame(self.rx_buffer)
            if result[0] is None:
                break
            frame_type, payload, end = result
            self.rx_buffer = self.rx_buffer[end:]
            self.handle_frame(frame_type, payload)
    
    def handle_frame(self, frame_type, payload):
        # 分发给 UI 更新
        if frame_type == 0x01:  # IMU Data
            pass  # emit signal

# ============ 主窗口 ============
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('DM-MC02 Studio')
        self.resize(1280, 800)
        
        # 串口管理
        self.serial_mgr = SerialManager()
        
        # Tab 容器
        self.tabs = QTabWidget()
        self.tabs.addTab(QLabel('仪表盘 — 开发中...'), '仪表盘')
        self.tabs.addTab(QLabel('波形 — 开发中...'), '波形')
        self.tabs.addTab(QLabel('电机控制 — 开发中...'), '电机控制')
        self.tabs.addTab(QLabel('PID整定 — 开发中...'), 'PID整定')
        self.tabs.addTab(QLabel('CAN监控 — 开发中...'), 'CAN监控')
        
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addWidget(self.serial_mgr)
        layout.addWidget(self.tabs)
        self.setCentralWidget(central)
        
        # 状态栏
        self.statusBar().showMessage('就绪')

# ============ 入口 ============
if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
```

---

## 九、总结

这个上位机方案围绕 **"一个协议、一条通道、全面覆盖"** 的核心理念设计：

| 关键词 | 含义 |
|--------|------|
| **一个协议** | 自定义帧协议（A5 5A 头 + CRC16），同时兼容 VOFA+ FireWater 高速流 |
| **一条通道** | USB CDC 虚拟串口承载所有上下行数据（含 CAN 透传） |
| **全面覆盖** | 仪表盘 / 波形 / 电机控制 / PID 整定 / CAN 监控 / 数据记录 / Flash 工具 |

**第一步行动建议：**

1. **固件侧优先**：实现 `protocol_engine.c` + USB CDC 接收 + PING/PONG 握手
2. **上位机侧同步**：搭建 PySide6 工程 + 串口通信 + 协议层
3. **逐个模块推进**：先仪表盘（最直观），再波形，再控制

项目估算总工期约 **7 周**（含固件改造），可由单人完成。如果你的侧重点是快速出效果，建议先做**仪表盘 + 波形**这两个纯展示模块（无需固件改造太多），再逐渐加入控制功能。

# 达妙科技 DM-MC02 云台电机开发板 — 完整分析报告

## 一、项目概览

| 项目 | 详情 |
|------|------|
| **产品名称** | 达妙科技 DM-MC-Board02 电机开发板 |
| **主控芯片** | **STM32H723VGT6** (Cortex-M7, 双精度 FPU) |
| **主频** | HSE 晶振 PLL 倍频，SYSCLK = **480MHz** (PLLM=2, PLLN=40) |
| **编译环境** | Keil MDK-ARM (`.uvprojx`) |
| **HAL 库** | STM32H7xx HAL Driver |
| **RTOS** | **FreeRTOS** (静态内存分配模式, heap_4) |
| **硬件版本** | CtrBoard-H7 V1.0 (2024-01) |
| **用途** | 云台控制 / 电机驱动 / IMU 姿态解算 |

---

## 二、目录结构

```
dm-mc02-master/
├── 达妙科技DM-MC-Board02电机开发板使用说明书V1.1.pdf    ← 主文档
├── 原理图/
│   ├── CtrBoard-H7_V1.0-240124.pdf                     ← 完整电路原理图
│   └── CtrBoard-H7_V1.0-管脚标注图240127.pdf            ← 引脚标注图
├── 数据手册/
│   ├── stm32h723vg.pdf                                 ← MCU 数据手册
│   ├── bst-bmi088-ds001.pdf                            ← 6轴 IMU 数据手册
│   ├── OV5640_CSP3_DS_1.0_Sida.pdf                     ← 摄像头模组
│   └── DCX-5640-AF,78mm规格书.pdf                       ← LCD 显示屏规格书
├── 封装库-仅供参考/
│   └── CtrBoard-H7_V1.0.IntLib                         ← Altium Designer 封装库
├── 3D外壳/
│   ├── 前壳.STEP / 前壳.sldprt                          ← SolidWorks 前壳 3D 模型
│   ├── 后壳.STEP / 后壳.sldprt                          ← SolidWorks 后壳 3D 模型
│   └── CTRBOARD_001.stp                                 ← 整板 3D 模型
├── 3D文件/
│   ├── CtrBoard-H7_V1.0-240112A.step                    ← 整板 STEP 模型
│   └── SLDASM/                                         ← SolidWorks 装配体（含所有元件 3D 模型）
│
└── 例程/                                               ← 共 16 个独立例程
    ├── CtrBoard-H7_ALL                ← **综合例程 (核心)**
    ├── CtrBoard-H7_IMU                ← IMU 传感器读取
    ├── CtrBoard-H7_IMU_LCD            ← IMU + LCD 显示
    ├── CtrBoard-H7_IMU_TempCtrl       ← IMU 恒温 PID 控制
    ├── CtrBoard-H7_KEY                ← 按键 + ADC
    ├── CtrBoard-H7_LCD                ← LCD 显示基础
    ├── CtrBoard-H7_OV5640             ← OV5640 摄像头
    ├── CtrBoard-H7_UART               ← 串口通信
    ├── CtrBoard-H7_RS485              ← RS-485 通信
    ├── CtrBoard-H7_TIM                ← 定时器/PWM
    ├── CtrBoard-H7_USB                ← USB CDC 虚拟串口
    ├── CtrBoard-H7_W25Q64             ← Flash 存储读写
    ├── CtrBoard-H7_WS2812             ← WS2812 可寻址 RGB LED
    ├── CtrBoard-H7_MPU                ← MPU6050 姿态传感器 (备选)
    ├── CtrBoard-H7_OV5640             ← 摄像头 DCMI 接口
    └── keilkilll.bat                  ← 编译中间文件清理脚本
```

---

## 三、主控芯片 STM32H723VG 资源分配

| 外设 | 用途 | 说明 |
|------|------|------|
| **SPI1** | BMI088 加速度计 + 陀螺仪 | 6轴 IMU，3G/2000dps 配置 |
| **SPI2** | WS2812 | 可寻址 RGB LED，SPI+DMA 模拟时序 |
| **SPI6** | LCD 显示屏 | 1.14寸 TFT 彩屏 |
| **FDCAN1** | CAN1 通信 | 传统 CAN 模式，标准帧 |
| **FDCAN2** | CAN2 通信 | 同上 |
| **FDCAN3** | CAN3 通信 | 同上 |
| **OCTOSPI2** | W25Q64 Flash | 8MB NOR Flash，OSPI 单线模式 |
| **USART1** | 串口1 | 调试/功能测试 |
| **USART2** | 串口2 / RS-485 | 差动通信 |
| **USART3** | 串口3 / RS-485 | 差动通信 |
| **UART7** | 串口7 | 调试通信 |
| **USART10** | 串口10 | 调试通信 |
| **USB_OTG** | USB CDC 虚拟串口 | VOFA+ 数据可视化 |
| **ADC1** | 模拟信号采集 | 2ch DMA，VBUS 电压检测 |
| **TIM1** | PWM 输出 | 电机/舵机 PWM (CH1, CH3) |
| **TIM2** | PWM 输出 | 电机/舵机 PWM (CH1, CH3) |
| **TIM3** | PWM 输出 | IMU 加热片控制 (CH4) |
| **TIM12** | 通用定时器 | 未明确 |
| **TIM23** | 系统时基 | HAL SysTick 替代时基 |
| **DCMI** | OV5640 摄像头 | 500万像素摄像头接口 |
| **GPIO** | 按键、蜂鸣器 | 用户按键 + 有源蜂鸣器 |

---

## 四、软件架构（综合例程 CtrBoard-H7_ALL）

### 4.1 FreeRTOS 任务分布

| 任务名 | 优先级 | 栈大小 | 功能 |
|--------|--------|--------|------|
| **defaultTask** | Normal | 128×4B | USB Device 初始化 |
| **KeyTask** | **Realtime (最高)** | 128×4B | ADC 电压监控 + 按键 + WS2812 + 蜂鸣器 |
| **ImuTask** | **High** | 1024×4B | BMI088 6轴读取 + Mahony AHRS + 温度 PID + VOFA+ |
| **LcdTask** | Normal | 256×4B | LCD 显示 dmBot 品牌信息 + VBUS 电压 |
| **FunTest** | BelowNormal | 128×4B | 外设功能测试 (UART/CAN/RS485 回环) |

### 4.2 核心应用模块

```
App/                        — 应用层任务
├── imu_task.c/h            — IMU 姿态解算 + 温度 PID 控制
├── key_task.c/h            — 按键检测 + ADC 电压采集
├── lcd_task.c/h            — LCD 显示
└── fun_test_task.c/h       — 出厂外设自测

Algorithm/                  — 算法层
├── MahonyAHRS.c/h          — Mahony 互补滤波 (Madgwick 实现)
└── user_lib.c/h            — 工具函数库

Bsp/                        — 板级驱动层
├── BMI088driver.c/h        — BMI088 6轴传感器驱动 (SPI)
├── BMI088Middleware.c/h    — BMI088 SPI GPIO 中间件
├── can_bsp.c/h             — FDCAN 配置 + 收/发 + 滤波器
├── ws2812.c/h              — WS2812 RGB LED 驱动 (SPI 模拟)
├── lcd.c/h                 — TFT LCD 驱动
├── ov5640.c/h              — OV5640 摄像头驱动
├── sccb.c/h                — SCCB (I2C-like) 摄像头配置
├── w25q64.c/h              — W25Q64 NOR Flash 驱动 (OSPI)
├── bsp_buzzer.c/h          — 蜂鸣器驱动
└── bsp_user_key.c/h        — 用户按键驱动

vofa+/                      — 上位机通信
├── vofa.c/h                — VOFA+ FireWater 协议 (USB CDC)

USB_DEVICE/                 — USB 从设备
├── usbd_cdc_if.c/h         — CDC 虚拟串口接口
├── usb_device.c/h          — USB 设备管理
└── usbd_desc.c/h           — USB 描述符
```

### 4.3 数据流架构

```
BMI088                       Mahony AHRS                    VOFA+
 6轴传感器  ──SPI1──→  imu_task  ──四元数──→  姿态角 Roll/Pitch/Yaw
                        │                                    │
                        │ 温度 → PID → PWM3_CH4               │ USB CDC
                        │   (加热片恒温 40°C)                  │ FireWater协议
                        │                                    ▼
                        └─────────────────────────────→  PC上位机 (VOFA+)
                                                        实时姿态曲线

ADC1 ──DMA──→ key_task ── VBUS电压 ──→ LCD 显示电压
                                     ──→ 按键 → 蜂鸣器 → WS2812

FDCAN1/2/3 ←──→ 电机驱动板 (外部)
```

---

## 五、IMU 姿态解算细节 (imu_task.c)

### 传感器配置
- **BMI088** 6轴传感器:
  - 加速度计: ±3G, 800Hz ODR, 正常模式
  - 陀螺仪: ±2000dps, 1000Hz ODR + 116Hz 带宽
  - 通信: SPI

### 算法链路
1. `BMI088_read()` — SPI 读取 6 轴原始数据 + 温度
2. `AHRS_update()` → `MahonyAHRSupdateIMU()` — 6轴 IMU 互补滤波
3. `GetAngle()` — 四元数 → 欧拉角 (Roll / Pitch / Yaw)
4. `vofa_send_data()` — 打包发送 3 轴角度到 VOFA+

### IMU 温度 PID 恒温控制
- 目标温度: **40.0°C**
- 控制算法: 增量式 PID (Kp=100, Ki=50, Kd=10)
- 执行器: TIM3 CH4 PWM → 加热片
- 输出限幅: 0 ~ 500 (PWM 占空比)
- 目的: 保持 IMU 在恒温下工作，减少温漂

### 姿态解算算法 — Mahony AHRS
- 来源: Madgwick 优化的 Mahony 互补滤波
- 采样频率: 1000Hz
- Kp (比例增益): 0.5 × 2 = 1.0
- Ki (积分增益): 0 (不使用积分反馈)
- 特色: 使用 Quake III 快速平方根倒数算法 (`0x5f3759df`)

---

## 六、CAN 通信架构

| 参数 | 配置 |
|------|------|
| 模式 | 传统 CAN (FDCAN_CLASSIC_CAN) |
| ID | 标准帧 (11位) |
| 过滤器 | 范围过滤 (0x000 ~ 0x000 = 全部通过) |
| FIFO | 水印中断触发 (阈值=1) |
| 中断 | 3 路独立 RX FIFO0 中断 |

3 路 CAN 接口可同时连接 3 组电机驱动器，实现分布式云台轴控制。

---

## 七、USB 通信与 VOFA+ 数据可视化

- **USB CDC 虚拟串口**: 将 USB 作为串口连接 VOFA+ 上位机
- **协议**: VOFA+ FireWater 格式 — 4 字节 float + 帧尾 `0x00 0x00 0x80 0x7F`
- **发送内容**: Roll / Pitch / Yaw 三轴姿态角 (1ms 周期)

---

## 八、其他外设功能

| 外设 | 说明 |
|------|------|
| **W25Q64 Flash** | 8MB NOR Flash，OSPI 接口，提供擦除/读写/速度测试 |
| **WS2812** | 单颗可寻址 RGB LED，SPI+DMA 模拟时序驱动 (GRB 色序) |
| **有源蜂鸣器** | 按键按下切换鸣响 |
| **TFT LCD** | 显示品牌 logo、电压值、电池图标 |
| **用户按键** | ADC 按键检测 (BUTTON_PRESSED 状态) |

---

## 九、硬件关键信息

### 电源
- 输入: XT30 接口 (航模电池)
- LDO 供电: `PWR_LDO_SUPPLY`
- 核心电压: Voltage Scale 0 (最高性能模式)
- VBUS 检测: ADC1 CH0，分压比 1:11

### PCB 设计
- 版本: V1.0 (2024-01-24)
- 封装库: Altium Designer `.IntLib`
- 3D 模型: SolidWorks 装配体，含完整外壳

---

## 十、综合评价

### 优点
1. **硬件平台强大**: STM32H723 480MHz + 3路CAN + OSPI + DCMI，资源丰富
2. **代码结构清晰**: 分层明确 (Bsp → Algorithm → App)，FreeRTOS 任务划分合理
3. **姿态解算专业**: 使用经典 Mahony 算法，含 IMU 恒温 PID 控制减少温漂
4. **上位机生态好**: VOFA+ 实时可视化，USB CDC 免驱
5. **文档完善**: 原理图 + 数据手册 + 3D 外壳 + SolidWorks 装配体齐全
6. **例程丰富**: 16 个独立例程覆盖所有外设，方便逐个学习

### 适用场景
- 无刷云台/稳定器 (2轴/3轴)
- 机器人关节姿态控制
- 无人机飞控 IMU 研究
- CAN 总线多电机协同控制
- 嵌入式视觉 (OV5640 + LCD)

### 可改进方向
- Mahony 算法 Kp 参数可能需要针对实际机械结构微调
- IMU 任务中温度 PID 和姿态解算耦合在同一循环，可考虑分离
- 缺少实际的云台电机控制闭环代码（CAN 发送测试数据，未见电机 FOC 控制逻辑）
- FreeRTOS 任务间通信未使用消息队列，数据传递相对简单

---

## 十一、与你项目的关联建议

结合你之前在 **F:\desk\QT** 的 Qt 环境和嵌入式背景：

1. **上位机开发**: 用 PySide6 写一个 PC 端云台调试工具，通过串口/CAN-USB 接收姿态数据
2. **姿态可视化**: 实时 3D 渲染 Roll/Pitch/Yaw（可用 OpenGL/Qt3D）
3. **PID 调参工具**: 上位机实时调整 Kp/Ki/Kd，波形显示
4. **CAN 分析仪**: 用这 3 路 CAN 口连接 DM-MC02 做电机控制实验

# DM-MC02 Studio Phased Control Design

Date: 2026-06-26

## Goal

Build DM-MC02 Studio as a staged full-control upper-computer system for the DM-MC02 board. The system includes both the Windows PySide6 application and a modified STM32H723 firmware copy, connected through USB CDC virtual serial.

The original board resource package remains unchanged. Firmware work is done in a copied workspace:

- PC app: `F:\desk\QT\dm_mc02_viewer`
- Firmware copy: `F:\desk\QT\dm_mc02_firmware_studio`
- Firmware source reference: `F:\desk\云台\dm-mc02-master\例程\CtrBoard-H7_ALL`

## Current Baseline

The existing PC app already provides a working IMU monitor, PyInstaller packaging, and installer output. It can read VOFA FireWater frames from the board and display Roll, Pitch, Yaw, waveforms, raw serial diagnostics, and connection state.

The reference firmware currently streams IMU Euler angles from `App\imu_task.c` through `vofa_send_data()` and `CDC_Transmit_HS()`. The USB CDC receive callback in `USB_DEVICE\App\usbd_cdc_if.c` re-arms reception but does not process received PC commands. Therefore, full control requires firmware-side receive buffering, protocol parsing, and command dispatch.

## Phased Approach

### Phase 1: Communication Foundation

Purpose: prove reliable bidirectional USB communication before adding motor control.

Firmware:
- Copy `CtrBoard-H7_ALL` into `F:\desk\QT\dm_mc02_firmware_studio`.
- Add a lightweight protocol module for framed command parsing.
- Add USB CDC receive buffering in `CDC_Receive_HS()`.
- Add command handlers for `PING`, `SYS_INFO`, and `STREAM_CTRL`.
- Keep existing VOFA IMU streaming compatible.

PC app:
- Add binary command frame pack/unpack support.
- Add board handshake state.
- Add system info display.
- Add IMU stream start/stop control.
- Keep existing serial selection and IMU monitor behavior.

Acceptance:
- PC connects to board and receives existing IMU stream.
- PC sends `PING`, board replies `PONG`.
- PC sends `SYS_INFO`, board replies firmware name/version.
- PC can request stream on/off without reconnecting.

### Phase 2: CAN Bridge

Purpose: expose board FDCAN as a controlled PC tool.

Firmware:
- Reuse existing `Bsp\can_bsp.c` FDCAN start/send/receive helpers.
- Add `CAN_SEND` command.
- Add CAN receive report frames for CAN1/CAN2/CAN3.
- Include channel, standard ID, DLC, and 0-8 data bytes.

PC app:
- Add CAN monitor table.
- Add manual CAN send panel.
- Add filters by channel and ID.
- Log ACK/error state for every send.

Acceptance:
- PC can send a standard 8-byte CAN frame through selected FDCAN channel.
- Firmware reports received CAN frames back to PC.
- Invalid channel, DLC, or disconnected state returns an error ACK.

### Phase 3: Motor Control

Purpose: provide safe basic motor control through CAN.

Firmware:
- Add motor command wrappers around the selected CAN motor protocol once the exact motor protocol is confirmed from the board/motor documentation or existing examples.
- Add `MOTOR_ENABLE`, `MOTOR_DISABLE`, `MOTOR_CTRL`, and `MOTOR_EMERGENCY_STOP`.
- Enforce firmware-side disabled-by-default safety state.

PC app:
- Add motor control tab with enable/disable, emergency stop, mode selection, and target setpoint.
- Disable motor controls until board handshake succeeds.
- Show command ACK/error per motor.

Acceptance:
- No motor command is sent until the user explicitly enables a motor.
- Emergency stop command is always available while connected.
- Position/velocity/torque command payloads are encoded consistently with the confirmed motor protocol.

### Phase 4: PID and Parameters

Purpose: allow controlled parameter tuning after motor command path is stable.

Firmware:
- Add `PID_GET` and `PID_SET`.
- Add optional save/load once Flash layout is confirmed.

PC app:
- Add PID tuning tab.
- Support read, edit, apply, and local JSON profile export/import.

Acceptance:
- PID reads show current board values.
- PID writes return ACK and update displayed values.
- Out-of-range values are rejected by firmware or UI validation.

### Phase 5: Packaging and Release

Purpose: deliver a reusable Windows installer and a firmware build package.

PC app:
- Rebuild PyInstaller app and Inno Setup installer.
- Preserve Start Menu and optional desktop shortcut behavior.

Firmware:
- Document build toolchain and flashing steps.
- Produce a named firmware artifact if a local STM32 toolchain is available.

Acceptance:
- Installer launches without local Python.
- App works with no board connected and shows a clear port state.
- App works with modified firmware for handshake and staged controls.

## Protocol

All command/control messages use USB CDC virtual serial. High-rate IMU streaming can remain VOFA FireWater for compatibility.

Frame format:

```text
A5 5A | TYPE | LEN_L LEN_H | PAYLOAD | CRC16_L CRC16_H
```

Rules:
- Header: `0xA5 0x5A`
- Length: little-endian payload length
- CRC: Modbus CRC16 over header, type, length, and payload
- Payload numeric fields: little-endian
- Max payload for Phase 1: 128 bytes
- Parser must recover from garbage bytes by searching for the next header

Phase 1 frame types:

| Type | Direction | Name | Payload | Response |
| --- | --- | --- | --- | --- |
| `0x10` | PC to board | `PING` | none | `PONG` |
| `0x11` | Board to PC | `PONG` | `uint32 uptime_ms` | none |
| `0x12` | PC to board | `SYS_INFO` | none | `SYS_INFO_RESP` |
| `0x13` | Board to PC | `SYS_INFO_RESP` | ASCII firmware info | none |
| `0x20` | PC to board | `STREAM_CTRL` | `uint8 enable` | `ACK` |
| `0x0F` | Board to PC | `ACK` | `uint8 request_type, uint8 code` | none |
| `0xFF` | Board to PC | `ERROR` | `uint8 request_type, uint8 code` | none |

Planned later frame types:

| Type | Name |
| --- | --- |
| `0x30` | `CAN_SEND` |
| `0x31` | `CAN_RX_REPORT` |
| `0x40` | `MOTOR_ENABLE` |
| `0x41` | `MOTOR_DISABLE` |
| `0x42` | `MOTOR_CTRL` |
| `0x43` | `MOTOR_EMERGENCY_STOP` |
| `0x50` | `PID_GET` |
| `0x51` | `PID_SET` |

ACK code values:

| Code | Meaning |
| --- | --- |
| `0` | OK |
| `1` | Bad CRC |
| `2` | Bad length |
| `3` | Unsupported command |
| `4` | Invalid argument |
| `5` | Busy |
| `6` | Not ready |

## Firmware Design

New files:
- `Core\Inc\dm_protocol.h`
- `Core\Src\dm_protocol.c`
- `Core\Inc\dm_usb_rx.h`
- `Core\Src\dm_usb_rx.c`
- `Core\Inc\dm_cmd_handlers.h`
- `Core\Src\dm_cmd_handlers.c`

USB receive flow:
1. `CDC_Receive_HS()` copies incoming bytes into a small ring buffer.
2. Main/default task or a protocol task periodically calls `dm_protocol_poll()`.
3. Complete frames are parsed, CRC checked, and dispatched.
4. Responses are sent through `CDC_Transmit_HS()`.

Stream control:
- Existing IMU loop keeps its VOFA output path.
- A global or accessor-backed flag controls whether VOFA stream frames are sent.
- Default stream state remains enabled for compatibility unless Phase 1 testing shows the default should be disabled.

Safety:
- Command handlers do not block inside the USB callback.
- Motor commands are not implemented in Phase 1.
- Later motor commands require explicit enable state and emergency stop support.

## PC App Design

Protocol layer:
- Extend `protocol.py` with command frame packing, CRC16, and command frame parsing.
- Keep existing `VOFAParser` for FireWater IMU frames.
- Serial worker must be able to parse both VOFA stream frames and command response frames from the same byte stream.

Connection state:
- Initial connection can still show serial open.
- Board control state becomes ready only after `PING/PONG`.
- Control widgets remain disabled until ready.

Phase 1 UI:
- Add a small board status area: handshake, firmware info, stream state.
- Add connect-time optional ping.
- Add stream on/off action.
- Preserve the current IMU dashboard as the first screen.

## Test Plan

PC unit tests:
- CRC16 known vectors.
- Command frame pack/parse.
- Parser recovery from garbage bytes.
- Mixed stream handling: VOFA frame plus command response frame.

PC smoke tests:
- `python -m unittest discover tests -v`
- `python -m compileall .`
- PyInstaller build.
- Inno Setup installer build.

Firmware static checks:
- Verify new files are referenced by the firmware project.
- Check C syntax with available toolchain if present.
- If no STM32 build toolchain is available locally, provide exact files changed and manual build steps.

Hardware acceptance:
- Flash modified firmware.
- Connect board via USB.
- App detects COM port.
- App connects and receives IMU stream.
- App sends ping and displays firmware info.
- Stream on/off changes incoming frame rate.

## Open Decisions

Motor protocol details are not confirmed in Phase 1. Before Phase 3, identify the exact motor command format, CAN IDs, scaling, and safety limits from the motor documentation or existing examples.

Flash persistence for PID is deferred until the W25Q64 parameter layout is confirmed.

## Non-Goals For Phase 1

- No motor movement.
- No PID writes.
- No Flash erase/write.
- No DBC parsing.
- No bootloader/firmware update tool.


---
name: kitchbot-vulcan-ble
description: >-
  Control a KitchBot Vulcan smart temperature controller directly over Bluetooth
  Low Energy (BLE) without any frontend or cloud server. Use when the user asks
  to scan, check temperature/status, turn on/off/standby/full-power, set target
  temperature, or program a 1-to-5-step cooking schedule on a KitchBot Vulcan.
---

# KitchBot Vulcan Direct BLE Control Skill

Control a KitchBot Vulcan over local BLE using the bundled Python `bleak` script
(`scripts/vulcan_ble.py`) or by sending raw GATT packets directly.

## Prerequisites

- Python 3.9+ with `bleak` installed (`python -m pip install bleak`).
- Host Bluetooth enabled and **no other BLE client** (e.g., phone app or browser tab)
  currently connected to the Vulcan (Vulcan stops advertising while connected).
- **Windows sandbox note**: Accessing the Windows WinRT Bluetooth radio requires
  running the command with `BypassSandbox: true`.

---

## Quick CLI Usage (`scripts/vulcan_ble.py`)

Add `--json` to any command for clean machine-readable JSON output, and optional
`--address <MAC>` to skip scanning when the device address is already known.

```powershell
# 1. Scan for nearby KitchBot Vulcan devices
python scripts/vulcan_ble.py scan --json

# 2. Read current temperature, status, ticks, and stored 5-step schedule
python scripts/vulcan_ble.py status --json

# 3. Power commands
python scripts/vulcan_ble.py on --json
python scripts/vulcan_ble.py stop --json      # Standby (0001/0000)
python scripts/vulcan_ble.py full --json      # Full Power (0003)
python scripts/vulcan_ble.py off --json       # Power Off (0000)

# 4. Set single temperature (0.1–350.0 °C) and optional timer in minutes (0 = hold)
python scripts/vulcan_ble.py set 55.0 120 --json

# 5. Program a multi-step schedule (up to 5 steps, format: tempC:minutes)
python scripts/vulcan_ble.py schedule 85.0:60 65.0:120 --json

# 6. Autonomous cool-down trick: append a low non-zero final step (< ambient)
python scripts/vulcan_ble.py schedule 60.0:90 10.0:1 --json

# 7. Watch live notifications & status for N seconds
python scripts/vulcan_ble.py watch 60
```

---

## Raw BLE GATT Protocol Reference

Use this section if implementing direct packet sends without `scripts/vulcan_ble.py`.

### Service & Characteristics

| Role | UUID | Operations |
|---|---|---|
| **Primary Service** | `000018aa-0000-1000-8000-00805f9b34fb` | Advertised service UUID |
| **Status / Telemetry** | `00001aaa-0000-1000-8000-00805f9b34fb` | Read (38B ASCII) + Notify |
| **Command / SSID** | `00001aab-0000-1000-8000-00805f9b34fb` | Write commands / Read SSID |
| **Schedule (5 Steps)** | `00001aac-0000-1000-8000-00805f9b34fb` | Read / Write 20 bytes |
| **Wi-Fi MAC** | `00001aad-0000-1000-8000-00805f9b34fb` | Read 12-char ASCII hex |

> Write mode: Android/Windows/Linux use `write_without_response` (`response=False`);
> iOS CoreBluetooth uses `write_with_response` (`response=True`).

### Power Commands (Write to `00001aab`)

| Action | Hex Bytes |
|---|---|
| **Standby / Stop** | `80 01 00` |
| **Turn On / Start** | `80 01 01` |
| **Full Power** | `80 01 02` |
| **Turn Off** | `80 01 03` |

### Schedule Packet (Write 20 bytes to `00001aac`)

- Always **20 bytes** = 5 steps × 4 bytes, packed little-endian (`<HH` per step):
  - Bytes `0..1`: `round(temp_c * 10)` (`uint16_le`, valid active range `1..3500` = `0.1..350.0 °C`)
  - Bytes `2..3`: `duration_minutes` (`uint16_le`, `0..65535`; `0` = hold indefinitely)
- Unused trailing slots **must** be zero-padded (`00 00 00 00`).
- **Start sequence**:
  1. If currently in Full Power (`status == "0003"`), write `80 01 00` (`STOP`) to `00001aab` and wait `300 ms`.
  2. Write the 20-byte schedule to `00001aac`.
  3. Write `80 01 01` (`TURN_ON`) to `00001aab`.

### Telemetry Decoding (Read `00001aaa` — 38-byte ASCII)

| Offset | Len | Field | Parsing |
|---|---|---|---|
| `0` | 4 | `status` | `"0000"` Off, `"0001"` Standby, `"0002"` Running, `"0003"` Full Power, `"F005"` Probe Error |
| `4` | 4 | `sub_status` | Under `0002`: `"0001"` Heating, `"0002"` Holding, `"0003"` **Done / Keep-Warm** |
| `8` | 4 | `temp` | `int(s[8:12]) / 10.0` (°C) |
| `12` | 4 | `target` | `int(s[12:16]) / 10.0` (°C) |
| `16` | 1 | `wifi_flag` | `'0'` offline, `'1'` Wi-Fi, `'3'` cloud |
| `17` | 1 | `ble_flag` | `'1'` BLE online |
| `18` | 8 | `tick` | `int(s[18:26], 16)` — total elapsed seconds since start |
| `26` | 1 | `token` | `'0'` unbound, `'1'` bound |
| `27` | 3 | `version` | `f"{s[27]}.{s[28]}.{s[29]}"` |
| `30` | 8 | `tick2` | `int(s[30:38], 16)` — latched `tick` when target temp was first reached (`0` while preheating) |

### Notifications on `00001aaa`

- `data[0] == 0x01`: Status changed (`data[2:]` = 8-char `status + sub_status`). May fire twice back-to-back; serialize GATT reads.
- `data[0] == 0x02`: Current temp update (`int(data[2:6]) / 10.0`).
- `data[0] == 0x03`: Target temp update (`int(data[2:6]) / 10.0`).
- `len(data) >= 38 and data[0] in (0x30, 0x46)`: Full 38-byte ASCII status echo.

---

## Critical Firmware Safety & Quirks (Verified on FW `1.0.C`)

1. **Every active step must be `≥ 0.1 °C`**: A `0.0 °C` step is treated as empty/ignored. Never send `0.0 °C` as an active step.
2. **Timer starts only after reaching target**: While preheating (`tick2 == 0`), the countdown has not started. Remaining time = `total_step_seconds - (tick - tick2)`.
3. **Vulcan does NOT auto-stop at timer end**: When all timed steps finish, it transitions to `0002/0003` (**Done / Keep-Warm**) and continues holding temperature. To stop heating autonomously without keeping BLE connected, append a low non-zero final step below room temperature (e.g., `10.0 °C` for `1 min`) or explicitly send `stop` (`80 01 00`).
4. **Always confirm destructive/heating actions**: Before starting heating above ambient temperature (`> 40 °C`) or `full` power, verify the user explicitly requested that target temperature and duration.

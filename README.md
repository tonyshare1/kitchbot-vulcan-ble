**English** | [繁體中文](README.zh-TW.md)

# KitchBot Vulcan — Local BLE Web Controller

A lightweight, 100% static **Web Bluetooth PWA** for controlling the **KitchBot Vulcan** smart temperature controller directly over Bluetooth Low Energy (BLE) — no account, no cloud server, and no app installation required.

- **Live Web App**: https://tonyshare1.github.io/kitchbot-vulcan-ble/
- **Product Reference Video**: https://www.youtube.com/watch?v=KT8-vZgr5Fg

## Features
- **Direct Local BLE Control**: Connects directly to the Vulcan GATT service (`000018AA-0000-1000-8000-00805F9B34FB`).
- **Live Telemetry**: Real-time current temperature, target temperature, status (`Off`, `Standby`, `Heating`, `Holding`, `Done / Keep-Warm`, `Full Power`, `Probe Error F005`), elapsed/remaining timer, firmware version, and Wi-Fi MAC.
- **Power Modes**: Turn On, Standby, Full Power, and Turn Off.
- **Quick Temperature & 5-Step Schedules**: Set constant temperature (`0.1 – 350.0 °C`) or up to 5 sequential temperature/duration steps stored directly on the Vulcan hardware.
- **Local Presets**: Save and reuse custom schedules in browser `localStorage`.
- **Offline PWA**: Cached via Service Worker (`sw.js`) so it works offline once opened.
- **Demo Mode**: Preview the UI without hardware connected.

## Browser Support
| Platform | Browser | Supported |
|---|---|---|
| Android | Chrome / Edge | Yes (supports **Add to Home Screen**) |
| Windows / macOS / Linux | Chrome / Edge | Yes |
| iOS | Safari | No (Apple does not support Web Bluetooth; use [Bluefy](https://apps.apple.com/app/bluefy-web-ble-browser/id1492822055)) |

> Web Bluetooth requires **HTTPS** (automatically provided by GitHub Pages, Cloudflare Pages, or Netlify) or `http://localhost`.

## Deploy on GitHub Pages
1. Push the contents of this folder to a GitHub repository.
2. Open **Settings → Pages**.
3. Under **Build and deployment**, select **Deploy from a branch**, choose `main` and `/ (root)`, and click **Save**.
4. Visit `https://<your-username>.github.io/<your-repo>/` in Chrome or Edge.

## BLE Protocol Summary
- **Service**: `000018AA-0000-1000-8000-00805F9B34FB`
- **`00001AAA` (Read / Notify)**: 38-byte ASCII status string (`status`, `sub_status`, `temp×10`, `target×10`, flags, `tick`, `token`, `fw`, `tick2`) + live notifications (`0x01` status, `0x02` current temp, `0x03` target temp).
- **`00001AAB` (Write / Read SSID)**: Power commands `[0x80, 0x01, cmd]` (`0x00` Standby, `0x01` On, `0x02` Full Power, `0x03` Off).
- **`00001AAC` (Read / Write)**: 20-byte schedule (5 steps × little-endian `uint16(temp × 10)` + `uint16(minutes)`). Each active step must have `temp ≥ 0.1 °C`.
- **`00001AAD` (Read)**: Wi-Fi MAC address (12 ASCII hex characters).

### Hardware Notes
- **Timer behavior**: Countdown starts only after the probe reaches the target temperature (`tick2 > 0`). When the schedule completes, the Vulcan transitions to `0002/0003` (**Done / Keep-Warm**) rather than turning off.
- **Autonomous cool-down tip**: To stop heating automatically after a timed cook without keeping Bluetooth connected, append a final step with a low non-zero temperature below room temperature (e.g. `10.0 °C` for `1 min`).

## Headless Agent Skill & Python CLI
Want an AI agent or script to control your KitchBot Vulcan directly over BLE without any frontend?
- Skill instructions & raw GATT spec: [`skills/kitchbot-vulcan-ble/SKILL.md`](skills/kitchbot-vulcan-ble/SKILL.md)
- Headless Python (`bleak`) CLI with `--json` output: [`skills/kitchbot-vulcan-ble/scripts/vulcan_ble.py`](skills/kitchbot-vulcan-ble/scripts/vulcan_ble.py)


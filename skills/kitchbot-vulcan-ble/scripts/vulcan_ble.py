#!/usr/bin/env python3
"""Headless BLE controller for KitchBot Vulcan (for AI agents and scripts)."""

import argparse
import asyncio
import json
import struct
import sys
import time
from bleak import BleakClient, BleakScanner

UUID_SERVICE  = "000018aa-0000-1000-8000-00805f9b34fb"
UUID_STATUS   = "00001aaa-0000-1000-8000-00805f9b34fb"
UUID_CMD      = "00001aab-0000-1000-8000-00805f9b34fb"
UUID_STEPS    = "00001aac-0000-1000-8000-00805f9b34fb"
UUID_WIFI_MAC = "00001aad-0000-1000-8000-00805f9b34fb"

CMD_MAP = {
    "stop": bytes([0x80, 0x01, 0x00]),
    "on":   bytes([0x80, 0x01, 0x01]),
    "full": bytes([0x80, 0x01, 0x02]),
    "off":  bytes([0x80, 0x01, 0x03]),
}

STATUS_LABELS = {
    ("0000", None):   "Off",
    ("0001", None):   "Standby",
    ("0002", "0001"): "Heating",
    ("0002", "0002"): "Holding",
    ("0002", "0003"): "Done / Keep-Warm",
    ("0003", None):   "Full Power",
    ("F005", None):   "Probe Error (F005)",
}


def parse_status(raw: bytes) -> dict:
    s = raw.decode("utf-8", errors="replace")
    st = s[0:4]
    sub = s[4:8]
    temp = int(s[8:12]) / 10.0 if len(s) >= 12 and s[8:12].isdigit() else None
    target = int(s[12:16]) / 10.0 if len(s) >= 16 and s[12:16].isdigit() else None
    tick = int(s[18:26], 16) if len(s) >= 26 else 0
    tick2 = int(s[30:38], 16) if len(s) >= 38 else 0
    ver = f"{s[27]}.{s[28]}.{s[29]}" if len(s) >= 30 else None
    label = STATUS_LABELS.get((st, sub)) or STATUS_LABELS.get((st, None)) or f"{st}/{sub}"
    return {
        "status": st,
        "sub_status": sub,
        "label": label,
        "temperature_c": temp,
        "target_c": target,
        "tick_s": tick,
        "tick2_s": tick2,
        "preheating": st == "0002" and tick2 == 0,
        "firmware": ver,
        "raw_1aaa": s,
    }


def encode_steps(steps: list[tuple[float, int]]) -> bytes:
    if not steps or len(steps) > 5:
        raise ValueError("Provide between 1 and 5 steps.")
    buf = bytearray(20)
    for i in range(5):
        if i < len(steps):
            temp_c, mins = steps[i]
            if temp_c < 0.1 or temp_c > 350.0:
                raise ValueError(f"Step {i + 1} temp {temp_c} out of range (0.1–350.0 °C).")
            if mins < 0 or mins > 65535:
                raise ValueError(f"Step {i + 1} minutes {mins} out of range (0–65535).")
            struct.pack_into("<HH", buf, i * 4, int(round(temp_c * 10)), int(mins))
    return bytes(buf)


def decode_steps(raw: bytes) -> list[dict]:
    steps = []
    if len(raw) == 20:
        for i in range(0, 20, 4):
            t10, mins = struct.unpack_from("<HH", raw, i)
            if t10 > 0 or mins > 0:
                steps.append({"temp_c": t10 / 10.0, "minutes": mins})
    return steps


async def scan_vulcans(timeout: float = 8.0) -> list[dict]:
    found = []
    devices = await BleakScanner.discover(timeout=timeout, return_adv=True)
    for _, (dev, adv) in devices.items():
        uuids = [u.lower() for u in (adv.service_uuids or [])]
        name = dev.name or adv.local_name or ""
        if UUID_SERVICE in uuids or "vulcan" in name.lower() or "kitchbot" in name.lower():
            found.append({"name": name, "address": dev.address, "rssi": adv.rssi})
    return found


async def resolve_address(address: str | None, timeout: float) -> tuple[str, str]:
    if address:
        return address, address
    found = await scan_vulcans(timeout=timeout)
    if not found:
        raise RuntimeError("No KitchBot Vulcan found advertising BLE service 0x18AA.")
    best = sorted(found, key=lambda d: d["rssi"], reverse=True)[0]
    return best["address"], best["name"]


async def read_state(client: BleakClient, name: str, address: str) -> dict:
    raw_st = await client.read_gatt_char(UUID_STATUS)
    state = parse_status(bytes(raw_st))
    raw_steps = await client.read_gatt_char(UUID_STEPS)
    steps = decode_steps(bytes(raw_steps))
    wifi_mac = None
    try:
        raw_mac = (await client.read_gatt_char(UUID_WIFI_MAC)).decode("utf-8", errors="ignore").strip()
        if len(raw_mac) >= 12:
            wifi_mac = ":".join(raw_mac[i:i + 2] for i in range(0, 12, 2))
    except Exception:
        pass

    total_s = sum(s["minutes"] * 60 for s in steps)
    remaining_s = None
    if total_s > 0 and state["tick2_s"] > 0:
        remaining_s = max(0, total_s - max(0, state["tick_s"] - state["tick2_s"]))

    state.update({
        "name": name,
        "address": address,
        "wifi_mac": wifi_mac,
        "steps": steps,
        "total_schedule_s": total_s,
        "remaining_s": remaining_s,
        "raw_1aac_hex": bytes(raw_steps).hex(" "),
    })
    return state


async def run(args) -> dict:
    if args.command == "scan":
        devices = await scan_vulcans(timeout=args.timeout)
        return {"ok": True, "devices": devices}

    address, name = await resolve_address(args.address, args.timeout)
    async with BleakClient(address) as client:
        if args.command == "status":
            return {"ok": True, "state": await read_state(client, name, address)}

        if args.command in CMD_MAP:
            await client.write_gatt_char(UUID_CMD, CMD_MAP[args.command], response=False)
            await asyncio.sleep(0.5)
            return {
                "ok": True,
                "sent": args.command,
                "tx_hex": CMD_MAP[args.command].hex(" "),
                "state": await read_state(client, name, address),
            }

        if args.command in ("set", "schedule"):
            if args.command == "set":
                steps = [(args.temp, args.minutes)]
            else:
                steps = []
                for spec in args.steps:
                    if ":" not in spec:
                        raise ValueError(f"Invalid step '{spec}'. Expected format temp:minutes (e.g. 60.0:90).")
                    t_str, m_str = spec.split(":", 1)
                    steps.append((float(t_str), int(m_str)))

            payload = encode_steps(steps)
            cur = await read_state(client, name, address)
            if cur["status"] == "0003":
                await client.write_gatt_char(UUID_CMD, CMD_MAP["stop"], response=False)
                await asyncio.sleep(0.3)

            await client.write_gatt_char(UUID_STEPS, payload, response=False)
            await asyncio.sleep(0.2)
            await client.write_gatt_char(UUID_CMD, CMD_MAP["on"], response=False)
            await asyncio.sleep(0.6)
            return {
                "ok": True,
                "sent_steps": [{"temp_c": t, "minutes": m} for t, m in steps],
                "tx_1aac_hex": payload.hex(" "),
                "state": await read_state(client, name, address),
            }

        if args.command == "watch":
            def on_notify(_, data: bytearray):
                ts = time.strftime("%H:%M:%S")
                if len(data) >= 38 and data[0] in (0x30, 0x46):
                    st = parse_status(bytes(data))
                    print(f"[{ts}] FULL {st['status']}/{st['sub_status']} [{st['label']}] T={st['temperature_c']}°C Target={st['target_c']}°C tick={st['tick_s']}s tick2={st['tick2_s']}s", flush=True)
                else:
                    print(f"[{ts}] NOTIFY type=0x{data[0]:02x} payload={bytes(data[2:]).decode('utf-8', 'replace')!r}", flush=True)

            await client.start_notify(UUID_STATUS, on_notify)
            t0 = time.time()
            while time.time() - t0 < args.seconds:
                st = await read_state(client, name, address)
                ts = time.strftime("%H:%M:%S")
                print(f"[{ts}] POLL {st['status']}/{st['sub_status']} [{st['label']}] T={st['temperature_c']}°C Target={st['target_c']}°C tick={st['tick_s']}s tick2={st['tick2_s']}s rem={st['remaining_s']}s", flush=True)
                await asyncio.sleep(min(10.0, max(0.0, args.seconds - (time.time() - t0))))
            await client.stop_notify(UUID_STATUS)
            return {"ok": True, "state": await read_state(client, name, address)}

    raise ValueError(f"Unknown command: {args.command}")


def main():
    p = argparse.ArgumentParser(description="KitchBot Vulcan headless BLE controller")
    p.add_argument("--address", help="BLE MAC/UUID address (optional; skips scan)")
    p.add_argument("--timeout", type=float, default=8.0, help="BLE scan timeout in seconds")
    p.add_argument("--json", action="store_true", help="Output JSON")

    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("scan", help="Scan for nearby KitchBot Vulcan devices")
    sub.add_parser("status", help="Read current device telemetry and steps")
    sub.add_parser("on", help="Send TURN_ON [80 01 01]")
    sub.add_parser("stop", help="Send STOP / Standby [80 01 00]")
    sub.add_parser("full", help="Send FULL_POWER [80 01 02]")
    sub.add_parser("off", help="Send TURN_OFF [80 01 03]")

    p_set = sub.add_parser("set", help="Set single target temperature and optional duration")
    p_set.add_argument("temp", type=float, help="Target temperature in °C (0.1–350.0)")
    p_set.add_argument("minutes", type=int, nargs="?", default=0, help="Duration in minutes (0 = hold)")

    p_sch = sub.add_parser("schedule", help="Set 1 to 5 steps (format: temp:minutes)")
    p_sch.add_argument("steps", nargs="+", help="Up to 5 steps, e.g. 85.0:60 65.0:120")

    p_w = sub.add_parser("watch", help="Watch live notifications for N seconds")
    p_w.add_argument("seconds", type=int, nargs="?", default=30)

    args = p.parse_args()
    try:
        result = asyncio.run(run(args))
    except Exception as e:
        if args.json:
            print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        else:
            print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.command != "watch":
        if args.command == "scan":
            for d in result["devices"]:
                print(f"{d['address']}  {d['name']}  rssi={d['rssi']}")
            if not result["devices"]:
                print("No Vulcan devices found.")
        else:
            st = result["state"]
            print(f"{st['name']} ({st['address']}) | {st['status']}/{st['sub_status']} [{st['label']}]")
            print(f"Temp: {st['temperature_c']}°C | Target: {st['target_c']}°C | tick={st['tick_s']}s | tick2={st['tick2_s']}s | rem={st['remaining_s']}s | FW={st['firmware']}")
            print(f"Steps: {st['steps']}")


if __name__ == "__main__":
    main()

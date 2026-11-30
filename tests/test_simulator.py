"""Fake inverter serving the real dump; checks decoding and read-only behaviour.

Run:  python3 tests/test_simulator.py
"""

import asyncio
import importlib.util
import pathlib
import struct
import sys

PKG = pathlib.Path(__file__).parent.parent / "custom_components" / "sunpower_reserve_local"


def load(name):
    spec = importlib.util.spec_from_file_location(name, PKG / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


modbus, registers, energy = load("modbus"), load("registers"), load("energy")

DUMP = {
    0x0010: "4 41061 2 6375 237 0 0 65528", 0x0018: "0 0 4997 65535 65524 0 0 0",
    0x0020: "0 65535 65524 0 0 0 0 0", 0x0028: "0 0 0 0 204 0 0 0",
    0x0100: "1001 65405 700 257 3 1 2 3338", 0x0108: "1 14 3341 1 3 210 1 1",
    0x0110: "220 524 524 1080 900 155 0 0", 0x0118: "1 100 108 1000 0 0 0 0",
    0x0120: "0 42048 0 40853 0 544 64264 0", 0x0128: "0 0 0 0 5250 5250 0 0",
    0x0400: "2340 0 0 65529 0 0 0 390", 0x0408: "0 0 0 0 0 391 2340 0",
    0x0410: "0 13 0 0 0 302 0 0", 0x0418: "0 0 0 293 4997 1480 48 0",
    0x0420: "687 2180 51 0 1106 0 0 0", 0x0428: "0 0 0 0 0 0 0 0",
    0x0430: "0 0 0 0 0 540 0 0", 0x0438: "0 0 0 0 0 0 1 56759",
}
MEM = {}
for base, row in DUMP.items():
    for i, v in enumerate(map(int, row.split())):
        MEM[base + i] = v

def _words(text, count):
    raw = text.encode().ljust(count * 2, b"\0")
    return [int.from_bytes(raw[i:i + 2], "big") for i in range(0, count * 2, 2)]


def _add_static(mem):
    for start in (0x0640, 0x0648, 0x0650, 0x0748, 0x0800, 0x08A0):
        for i in range(8):
            mem.setdefault(start + i, 0)
    for i, w in enumerate(_words("01000.165", 5)):
        mem[0x0640 + i] = w
    for i, w in enumerate(_words("SOD000000000000", 8)):
        mem[0x064A + i] = w
    mem.update({0x074B: 0, 0x074C: 11, 0x074D: 50, 0x074E: 0, 0x074F: 17920})
    mem.update({0x0800: 100, 0x0802: 4500, 0x08A3: 4600})


_add_static(MEM)
seen_fc = []
EXCEPTION_BLOCKS = set()


async def handle(reader, writer):
    try:
        while True:
            hdr = await reader.readexactly(7)
            txid, _, length, unit = struct.unpack(">HHHB", hdr)
            body = await reader.readexactly(length - 1)
            fc = body[0]
            seen_fc.append(fc)
            addr, count = struct.unpack(">HH", body[1:5])
            if addr in EXCEPTION_BLOCKS or addr not in MEM:
                pdu = bytes([0x83, 2])
            else:
                vals = [MEM.get(addr + i, 0) for i in range(count)]
                pdu = bytes([3, 2 * count]) + struct.pack(f">{count}H", *vals)
            writer.write(struct.pack(">HHHB", txid, 0, len(pdu) + 1, unit) + pdu)
            await writer.drain()
    except asyncio.IncompleteReadError:
        pass
    finally:
        writer.close()


async def main():
    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    client = modbus.ReadOnlyModbusClient("127.0.0.1", port, 85, request_delay=0.01)

    assert await client.read_once(0x0102, 1) == [700]

    regs, refused = await client.read_blocks(registers.BLOCKS + registers.STATIC_BLOCKS, registers.BLOCK_SIZE)
    assert not refused, refused
    d = registers.decode(regs)
    expected = {
        "battery_soc": 70.0, "battery_power": -1272, "grid_power": -12,
        "pv1_power": 687, "pv2_power": 1106, "pv_power": 1793,
        "grid_energy_import": 1374.47, "grid_energy_export": 3032.05,
        "battery_energy_charged": 4204.8, "battery_energy_discharged": 4085.3,
        "battery_voltage": 100.1, "battery_current": -13.1,
        "grid_frequency": 49.97, "inverter_power": 391, "inverter_voltage": 234.0,
        "pv1_voltage": 148.0, "pv2_voltage": 218.0, "inverter_temperature": 54.0,
        "house_load": 509, "battery_charge_power": 1272, "battery_discharge_power": 0,
        "grid_import_power": 0, "grid_export_power": 12, "export_limit": 100, "pv_installed_power": 4.5,
        "inverter_rated_power": 4.6,
    }
    for key, want in expected.items():
        assert abs(d[key] - want) < 1e-6, (key, d[key], want)
    assert d["battery_state"] == "charging" and d["grid_state"] == "idle", (d["battery_state"], d["grid_state"])
    assert d["inverter_firmware"] == "01000.165", d["inverter_firmware"]
    assert d["bms_firmware"] == "V1.55" and d["ems_firmware"] == "V0.11.50F"
    assert d["serial_number"] == "SOD000000000000"
    print("decoded values OK:", len(expected), "checked,", len(d), "total")

    # a block refused with a Modbus exception -> its values are None, others fine
    EXCEPTION_BLOCKS.add(0x0430)
    regs, refused = await client.read_blocks(registers.BLOCKS + registers.STATIC_BLOCKS, registers.BLOCK_SIZE)
    assert refused == [0x0430]
    assert registers.decode(regs)["inverter_temperature"] is None
    assert registers.decode(regs)["battery_soc"] == 70.0

    # device unreachable -> connection error
    server.close()
    await server.wait_closed()
    try:
        await client.read_once(0x0102, 1)
    except modbus.ModbusConnectionError:
        pass
    else:
        raise AssertionError("expected ModbusConnectionError")

    assert set(seen_fc) == {3}, set(seen_fc)
    print(f"only function code 3 sent ({len(seen_fc)} requests) OK")


def test_energy():
    from datetime import datetime
    acc = energy.EnergyAccumulator(max_gap=45)
    d0 = {"pv_power": 3600.0, "house_load": 1800.0, "grid_energy_export": 100.0,
          "grid_energy_import": 50.0, "battery_energy_charged": 10.0,
          "battery_energy_discharged": 8.0}
    t0 = datetime(2026, 11, 22, 23, 59, 0)
    acc.update(dict(d0), t0, 0.0)
    d = dict(d0, grid_energy_export=100.5)
    acc.update(d, datetime(2026, 11, 22, 23, 59, 30), 30.0)
    # 3600 W for 30 s = 0.03 kWh ; 1800 W -> 0.015 kWh
    assert abs(d["pv_energy"] - 0.03) < 1e-9 and abs(d["house_energy"] - 0.015) < 1e-9, d
    assert d["grid_energy_export_daily"] == 0.5 and d["grid_energy_export_monthly"] == 0.5
    # gap larger than max_gap: not integrated
    d = dict(d0, grid_energy_export=101.0)
    acc.update(d, datetime(2026, 11, 23, 0, 5, 0), 400.0)
    assert d["pv_energy"] == 0.03, d["pv_energy"]
    # new day: daily resets, month/year/week continue (23 Nov is Monday = new ISO week)
    assert d["grid_energy_export_daily"] == 0.0
    assert d["grid_energy_export_weekly"] == 0.0
    assert d["grid_energy_export_monthly"] == 1.0
    assert d["grid_energy_export_yearly"] == 1.0
    # persistence round trip
    acc2 = energy.EnergyAccumulator(45, acc.to_dict())
    d = dict(d0, grid_energy_export=101.2)
    acc2.update(d, datetime(2026, 11, 23, 0, 6, 0), 1000.0)
    assert d["pv_energy"] == 0.03 and d["grid_energy_export_daily"] == 0.2
    # counter reset (total lower than baseline) restarts the period
    d = dict(d0, grid_energy_export=5.0)
    acc2.update(d, datetime(2026, 11, 23, 0, 7, 0), 1010.0)
    assert d["grid_energy_export_daily"] == 0.0
    # ratios and battery times
    d = dict(d0, pv_energy_daily=10.0, grid_energy_export_daily=2.0)
    acc3 = energy.EnergyAccumulator(45)
    d = dict(d0, battery_power=-2000.0, battery_soc=50.0)
    acc3.update(d, datetime(2026, 11, 22, 12, 0, 0), 0.0)
    assert d["battery_time_to_full"] == round((9.576 - 4.788) / 2.0, 1) and d["battery_time_to_empty"] is None
    d = dict(d0, battery_power=500.0, battery_soc=50.0)
    acc3.update(d, datetime(2026, 11, 22, 12, 0, 15), 15.0)
    # the 10 % backup reserve is not usable: (50 - 10) % of 9.576 kWh
    assert d["battery_usable_energy"] == round(0.4 * 9.576, 2)
    assert d["battery_time_to_empty"] == round(0.4 * 9.576 / 0.5, 1) and d["battery_time_to_full"] is None
    # at or below the reserve nothing is usable
    d = dict(d0, battery_power=500.0, battery_soc=8.0)
    acc3.update(d, datetime(2026, 11, 22, 12, 0, 20), 20.0)
    assert d["battery_usable_energy"] == 0.0 and d["battery_time_to_empty"] == 0.0
    # custom reserve
    acc3.backup_reserve = 20.0
    d = dict(d0, battery_power=500.0, battery_soc=50.0)
    acc3.update(d, datetime(2026, 11, 22, 12, 0, 25), 25.0)
    assert d["battery_usable_energy"] == round(0.3 * 9.576, 2)
    acc3.backup_reserve = 10.0
    d = dict(d0, battery_power=0.0, battery_soc=50.0)
    acc3.update(d, datetime(2026, 11, 22, 12, 0, 30), 30.0)
    assert d["battery_time_to_empty"] is None and d["battery_time_to_full"] is None
    # self-consumption / self-sufficiency: PV 0.03 kWh (0.01 exported), house 0.015 kWh (0.01 imported)
    acc4 = energy.EnergyAccumulator(45)
    acc4.update(dict(d0), datetime(2026, 11, 22, 12, 0, 0), 0.0)
    d = dict(d0, grid_energy_export=100.01, grid_energy_import=50.01)
    acc4.update(d, datetime(2026, 11, 22, 12, 0, 30), 30.0)
    assert d["self_consumption_daily"] == 67 and d["self_sufficiency_daily"] == 33, d
    # negative power ignored
    d = dict(d0, pv_power=-50.0)
    acc2.update(d, datetime(2026, 11, 23, 0, 8, 0), 1020.0)
    assert d["pv_energy"] >= 0.03
    # states
    assert registers.decode({})["battery_state"] is None
    print("energy accumulator OK")


test_energy()
asyncio.run(main())
print("ALL TESTS PASSED")


def test_battery_times_are_smoothed_and_capped():
    from datetime import datetime
    d0 = {"battery_soc": 50.0, "battery_stored_energy": 4.788}
    acc = energy.EnergyAccumulator(45)
    # a burst of heavy discharge followed by a tiny one: the estimate must not explode
    for i, w in enumerate((2000.0, 2000.0, 2000.0, 30.0)):
        d = dict(d0, battery_power=w)
        acc.update(d, datetime(2026, 11, 30, 14, 0, i * 15), i * 15.0)
    assert d["battery_time_to_empty"] == round(0.4 * 9.576 / ((2000 * 3 + 30) / 4 / 1000), 1)
    assert d["battery_time_to_empty"] < 5  # instantaneous value would be ~128 h
    # old samples (> 20 min) are forgotten
    d = dict(d0, battery_power=30.0)
    acc.update(d, datetime(2026, 11, 30, 14, 40, 0), 2400.0)
    assert d["battery_time_to_empty"] == 48.0  # capped (3.83 / 0.03 = 127 h)

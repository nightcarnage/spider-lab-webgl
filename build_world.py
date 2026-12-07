#!/usr/bin/env python3
"""Generate the spider-oracle 3D world JSON and bake it into spider3d_webgl.html."""
import json
import math
import re
from pathlib import Path

CONST = {
    "WALL_Z": -360,
    "NODE_W": 1024,
    "NODE_H": 600,
    "NODE_RAD": 170,
    "NODE_D": 520,
    "COL_PITCH": 3400,
    "ROW_PITCH": 1960,
    "ROW_STAGGER": 520,
    "GROUND_CLEAR": 2600,
    "FLOOR_Y": -5200,
}

GROUP_COL = {
    "plant": [255, 209, 102, 0.92],
    "fw":    [140, 197, 255, 0.92],
    "wire":  [125, 255, 207, 0.95],
    "soc":   [195, 166, 255, 0.92],
    "fx":    [255, 154, 213, 0.92],
    "btn":   [255, 178, 132, 0.92],
    "led":   [255, 238, 150, 0.92],
    "i2c":   [140, 232, 255, 0.92],
    "sys":   [168, 255, 188, 0.92],
    "gap":   [255, 120, 120, 0.92],
}

NODES = [
    {"id":"pack","title":"gauge_server.py  Pack","sub":"scripted plant · 272 B snapshot · optional SBS gauge","group":"plant","col":0,"L":0},
    {"id":"adc","title":"pack snapshot → levers","sub":"HC32_BATT_* in hw/arm/hc32.c","group":"plant","col":1,"L":1},
    {"id":"i2cmcu","title":"MCU I2C engine","sub":"0x40004400 · HC32_I2C_*","group":"plant","col":1,"L":1},
    {"id":"getters","title":"frame getters","sub":"0xcf30 0xd318 0xbf54 0x13a24 0xe200 …","group":"fw","col":2,"L":2},
    {"id":"builder","title":"status frame builder","sub":"0xa93c · 15 B → 0x20002b44","group":"fw","col":3,"L":2},
    {"id":"latch","title":"OTP derivation","sub":"0xa3b4 → 0x20000066","group":"fw","col":3,"L":2,"badge":"DECIDES"},
    {"id":"wire","title":"ttyAMA4 · 0x11044000","sub":"irq 16 · 115200 8N1 · battery MCU","group":"wire","col":4,"L":3},
    {"id":"event","title":"event RPCs","sub":"cmd_set 5 · 7 B / 4 B / 1 B","group":"wire","col":4,"L":3},
    {"id":"poll","title":"BatteryCycleTask","sub":"0x68a420 · QueryStatus 0x64f9e0","group":"soc","col":5,"L":4},
    {"id":"thermal","title":"Remo_thermal_control","sub":"0x5f0230 · 0x548 B","group":"soc","col":6,"L":4},
    {"id":"escalate","title":"overtempCount","sub":"escalation → POWEROFF","group":"soc","col":5,"L":4,"badge":"ACTS"},
    {"id":"pmline","title":"PM line","sub":"State · VVA · Zone · Temp · Fan","group":"fx","col":7,"L":5},
    {"id":"poweroff","title":"camera powers off","sub":"the observable end of the loop","group":"fx","col":7,"L":5},
    {"id":"otpgate","title":"otpclosed — the scored series","sub":"one plant, four phases, trip AND latch","group":"wire","col":5,"L":3,"badge":"GATE 4/4"},
    {"id":"flags","title":"three flag bytes","sub":"0x20000061 · 0x200000eb · 0x20000066","group":"fw","col":4,"L":2,"badge":"3 BITS"},
    {"id":"ports","title":"five PL011s","sub":"ttyAMA0-5 · 0x11040000 + 0x1000·n","group":"wire","col":6,"L":3},
    {"id":"sysboard","title":"sys board PD + charger","sub":"the pack never sees VBUS","group":"plant","col":2,"L":0,"badge":"LIVE"},
    {"id":"thermalgate","title":"the thermal gate on charge","sub":"Zone: Warning 8584 · Normal 13 · Danger 8","group":"soc","col":8,"L":4,"badge":"WHY IT STOPS"},
    {"id":"otpboot","title":"boot with a latched OTP","sub":"what the pack does after a stored fault","group":"fw","col":5,"L":2,"badge":"MODELLED"},
    {"id":"btn","title":"power button","sub":"0x40000c10 bit0 · active-HIGH","group":"btn","col":1,"L":1,"badge":"GATE 8/8"},
    {"id":"keyev","title":"NotifyEventKey","sub":"0x64f5f0 · push handler","group":"btn","col":6,"L":4,"badge":"CORRECTED"},
    {"id":"leds","title":"4 charge LEDs","sub":"0x40053800 · owner MEASURED: gimbal","group":"led","col":3,"L":2,"badge":"GATE 5/5"},
    {"id":"ledpin","title":"LED bar lights","sub":"4 segments · gimbal MCU","group":"led","col":7,"L":5,"badge":"MEASURED"},
    {"id":"i2cshim","title":"pack shim","sub":"virt.c · bus-qualified 0x32","group":"i2c","col":4,"L":3,"badge":"FIXED"},
    {"id":"battbus","title":"i2c-3 0x51","sub":"the battery's SECOND transport","group":"i2c","col":4,"L":3,"badge":"OPEN"},
    {"id":"sbsgauge","title":"sbs.py  SBSGauge","sub":"FCC 2ASMC-OAB2305 · stop at 45 °C","group":"plant","col":1,"L":0,"badge":"FCC"},
    {"id":"gaugeguard","title":"Pack.attach_gauge()","sub":"the plant can now say no","group":"plant","col":1,"L":0,"badge":"NEW"},
    {"id":"powerpath","title":"powerpath.py","sub":"two paths behind one PD contract","group":"plant","col":2,"L":0,"badge":"15 CHECKS"},
    {"id":"chargegate","title":"chargegate — 4 arms","sub":"the pack is the authority","group":"wire","col":5,"L":3,"badge":"GATE 5/5"},
    {"id":"battgreen","title":"battgates 6/6 · RC=0","sub":"one clean run, 2026-11-29","group":"wire","col":7,"L":5,"badge":"GREEN"},
    {"id":"keyscan","title":"key scan","sub":"level poll · no edge detect","group":"btn","col":2,"L":2},
    {"id":"press","title":"press handler 0x116ac","sub":"8 insns · no debounce at all","group":"btn","col":2,"L":2},
    {"id":"classif","title":"classifier 0x10e90","sub":"a state machine, not a delay","group":"btn","col":3,"L":2,"badge":"REWRITTEN"},
    {"id":"evbytes","title":"3 event bytes","sub":"0x2000015c · .5d · .5e","group":"btn","col":3,"L":2,"badge":"28 SITES"},
    {"id":"keyrpc","title":"key event RPC","sub":"cmd_set 5 → NotifyEventKey","group":"btn","col":4,"L":3,"badge":"PUSH"},
    {"id":"keydisp","title":"KeyEventProc 0x64f1d0","sub":"dup window 0x1e9 = 489 ms","group":"btn","col":6,"L":4,"badge":"CORRECTED"},
    {"id":"keysusp","title":"suspend · pairing · pop-up","sub":"what the codes do","group":"btn","col":7,"L":5},
    {"id":"keygap","title":"MEASURED: the MCU carries no cadence","sub":"one bit, plus short-vs-long duration","group":"btn","col":7,"L":5,"badge":"CLOSED"},
    {"id":"mculed","title":"LEDs — NOT this board","sub":"0x40053800 absent from this image","group":"sys","col":3,"L":2,"badge":"RULED OUT"},
    {"id":"mcuadp","title":"adapter + charge detect","sub":"0x40000e10 · port 2 bit 0","group":"sys","col":1,"L":1},
    {"id":"mcuadc","title":"ADC + gauge engine","sub":"0x40002400 · 0x40004400","group":"sys","col":3,"L":2},
    {"id":"mcuvisca","title":"VISCA relay","sub":"the MCU is a camera-control bridge","group":"sys","col":3,"L":2,"badge":"NEW"},
    {"id":"mcurtc","title":"RTC + power state","sub":"set/get time, alarm, deep sleep","group":"sys","col":3,"L":2},
    {"id":"mcuverb","title":"the rest of the verb set","sub":"query · aging · led · event status","group":"sys","col":3,"L":2},
    {"id":"gapUnscored","title":"CLOSED: all 12 fields asserted","sub":"3 of them wiring-level only","group":"gap","col":5,"L":4,"badge":"CLOSED"},
    {"id":"gapLink","title":"0x40000800 — REOPENED","sub":"my I²C claim was bad arithmetic","group":"gap","col":2,"L":2,"badge":"GAP 4"},
    {"id":"gapAdc","title":"CLOSED: ADC is 0x40002400","sub":"0x40002000 is SYSCTRL","group":"gap","col":2,"L":2,"badge":"CLOSED"},
    {"id":"gapGuest","title":"CLOSED: LED owner measured","sub":"ledowner 5/5","group":"gap","col":7,"L":5,"badge":"CLOSED"},
    {"id":"gapGimbal","title":"no model OF the gimbal firmware","sub":"it runs, but nothing studies it","group":"gap","col":7,"L":5,"badge":"GAP 9"},
    {"id":"gapGuard","title":"no offset guard on the tap","sub":"tried 3 ways; needs parser support","group":"gap","col":4,"L":3,"badge":"GAP 8"},
]

EDGES = [
    ["pack","adc"],["adc","getters"],["getters","builder"],["adc","latch"],["latch","builder"],
    ["builder","wire"],["wire","poll"],["latch","event"],["event","escalate"],["escalate","poweroff"],
    ["poll","thermal"],["thermal","pmline"],["i2cmcu","getters"],["i2cshim","pack"],["btn","keyscan"],
    ["keyscan","press"],["press","classif"],["classif","evbytes"],["evbytes","keyrpc"],["keyrpc","keyev"],
    ["keyev","keydisp"],["keyev","keysusp"],["keydisp","keysusp"],["keydisp","keygap"],["pack","leds"],
    ["leds","ledpin"],["battbus","i2cshim"],["mcuadp","getters"],["mcuadc","getters"],["mculed","ledpin"],
    ["mcuvisca","keyrpc"],["mcuverb","keyrpc"],["mcurtc","poll"],["poll","gapUnscored"],["mcuadc","gapLink"],
    ["mcuadc","gapAdc"],["mculed","gapGuest"],["ledpin","gapGimbal"],["wire","gapGuard"],["wire","otpgate"],
    ["otpgate","poll"],["otpgate","event"],["flags","builder"],["latch","flags"],["flags","otpgate"],
    ["ports","wire"],["ports","i2cshim"],["sysboard","wire"],["sysboard","pack"],["sysboard","thermalgate"],
    ["thermalgate","sysboard"],["otpboot","latch"],["otpboot","pack"],["pack","sbsgauge"],["sbsgauge","gaugeguard"],
    ["gaugeguard","pack"],["sbsgauge","powerpath"],["sysboard","powerpath"],["powerpath","pack"],
    ["chargegate","gaugeguard"],["pack","chargegate"],["battgreen","chargegate"],["battgreen","pack"],
]

SCEN = [
    {"id":"healthy","label":"healthy pack","hops":["pack","pack~adc","pack~adc","adc~getters","getters~builder","latch","builder~wire","wire~poll","poll","poll~thermal","thermal~pmline","pmline"]},
    {"id":"trip","label":"OTP trip","hops":["pack","pack~adc","adc~latch","latch","latch~builder","builder~wire","wire~poll","poll","poll~thermal","thermal~pmline"]},
    {"id":"cool","label":"cool → release","hops":["pack","pack~adc","adc~latch","latch","latch~builder","builder~wire","wire~poll","poll","poll~thermal","thermal~pmline"]},
    {"id":"chargeRun","label":"charge and run","hops":["sysboard","sysboard~thermalgate","pack","thermalgate","thermalgate~sysboard","poweroff","sysboard"]},
    {"id":"otpclosed","label":"otpclosed","hops":["otpgate","wire~otpgate","otpgate~poll","otpgate"]},
    {"id":"escalate","label":"escalation → power off","hops":["latch~event","event","event~escalate","escalate","escalate~poweroff","poweroff"]},
    {"id":"button","label":"power button cadence","hops":["btn","btn~keyscan","keyscan~press","press~classif","classif~evbytes","evbytes~keyrpc","keyrpc~keyev","keyev~keydisp","keydisp~keysusp","keydisp~keygap"]},
    {"id":"gaps","label":"unfinished gaps","hops":["poll","poll~gapUnscored","mcuadc~gapLink","mcuadc~gapAdc","mculed~gapGuest","ledpin~gapGimbal","wire~gapGuard","keygap","gapGimbal"]},
    {"id":"duties","label":"sys MCU duties","hops":["mcuadp","mcuadc","mculed","mcuadp~getters","mcuadc~getters","mculed~ledpin","mcuvisca","mcuvisca~keyrpc","mcurtc","mcuverb","mcuverb~keyrpc"]},
    {"id":"leds","label":"4 charge LEDs","hops":["pack~leds","leds","leds~ledpin","ledpin"]},
    {"id":"i2c","label":"I2C two transports","hops":["i2cshim~pack","pack","i2cshim","battbus","i2cmcu~getters","i2cmcu"]},
]


def fnv1a_norm(s: str) -> float:
    h = 2166136261
    for ch in s:
        h ^= ord(ch)
        h = (h * 16777619) & 0xFFFFFFFF
    return (h % 10000) / 10000.0


def build_world() -> dict:
    by_col = {}
    nodes = [dict(n) for n in NODES]
    for n in nodes:
        by_col.setdefault(n["col"], []).append(n)

    max_col = max(by_col.keys())
    mid_x = (max_col * CONST["COL_PITCH"]) / 2.0
    for c, col_nodes in by_col.items():
        for row, n in enumerate(col_nodes):
            x = c * CONST["COL_PITCH"] + (fnv1a_norm(n["id"]) - 0.5) * CONST["COL_PITCH"] * 0.22 - mid_x
            y = (
                CONST["GROUND_CLEAR"]
                + row * CONST["ROW_PITCH"]
                + (CONST["ROW_STAGGER"] if (n["L"] % 2) else 0)
                + (fnv1a_norm(n["id"] + "y") - 0.5) * CONST["ROW_PITCH"] * 0.36
            )
            n["x"] = round(x, 3)
            n["y"] = round(y, 3)
            n["z"] = CONST["WALL_Z"]
            n["w"] = CONST["NODE_W"]
            n["h"] = CONST["NODE_H"]

    min_x = min(n["x"] - n["w"] / 2 for n in nodes)
    max_x = max(n["x"] + n["w"] / 2 for n in nodes)
    min_y = min(n["y"] - n["h"] / 2 for n in nodes)
    max_y = max(n["y"] + n["h"] / 2 for n in nodes)

    t = (1.0 + math.sqrt(5.0)) / 2.0
    raw_v = [
        [-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0],
        [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t],
        [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1],
    ]
    ico_v = []
    for vx, vy, vz in raw_v:
        l = math.sqrt(vx * vx + vy * vy + vz * vz)
        ico_v.append([round(vx / l, 6), round(vy / l, 6), round(vz / l, 6)])

    ico_f = [
        [0,11,5],[0,5,1],[0,1,7],[0,7,10],[0,10,11],
        [1,5,9],[5,11,4],[11,10,2],[10,7,6],[7,1,8],
        [3,9,4],[3,4,2],[3,2,6],[3,6,8],[3,8,9],
        [4,9,5],[2,4,11],[6,2,10],[8,6,7],[9,8,1],
    ]

    return {
        "bakedBy": "build_world.py",
        "const": CONST,
        "groupCol": GROUP_COL,
        "bounds": {
            "WALL_CX": round((min_x + max_x) / 2, 3),
            "WALL_CY": round((min_y + max_y) / 2, 3),
            "WALL_X0": round(min_x - 260, 3),
            "WALL_X1": round(max_x + 260, 3),
            "WALL_TOP": round(max_y, 3),
        },
        "ico": {"v": ico_v, "f": ico_f},
        "nodes": nodes,
        "edges": EDGES,
        "scen": SCEN,
    }


def main():
    world = build_world()
    blob = json.dumps(world, ensure_ascii=False, separators=(",", ":"))
    Path("world.json").write_text(blob, encoding="utf-8")
    print(f"Wrote world.json ({len(world['nodes'])} nodes, {len(world['edges'])} edges, {len(blob)} bytes)")

    html_path = Path("spider3d_webgl.html")
    if html_path.exists():
        html = html_path.read_text(encoding="utf-8")
        new_html, n = re.subn(
            r'(<script id="world-data" type="application/json">).*?(</script>)',
            lambda m: m.group(1) + blob + m.group(2),
            html,
            count=1,
            flags=re.S,
        )
        if n:
            html_path.write_text(new_html, encoding="utf-8")
            print(f"Baked world JSON into {html_path}")


if __name__ == "__main__":
    main()

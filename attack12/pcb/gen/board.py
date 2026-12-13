#!/usr/bin/env python3
"""Generate the attack12 carrier board.

One description drives everything, so the schematic and the board cannot drift
apart. Run with no arguments to write attack12.kicad_pcb next to this project.

The module footprint comes from the Fritzing part that attack4 already pins by
SHA-256, so the pad grid is taken from a source and not typed by hand. Every
other footprint comes from the KiCad libraries, and the symbols behind them
carry the pin numbers of the real packages.
"""

from __future__ import annotations

import argparse
import json
import re
import uuid
from pathlib import Path

KICAD_SYMBOLS = Path(
    "/nix/store/5dgbp1z1xf62idk8zgjdp4jx9haaplh2-kicad-symbols-402e704beb/share/kicad/symbols"
)
KICAD_FOOTPRINTS = Path(
    "/nix/store/fi3c0gahi86cf1rij99grz062ig1sm2r-kicad-footprints-9969403365/share/kicad/footprints"
)
PROJECT = Path(__file__).resolve().parents[1]

MIL = 0.0254

# The Zero module: pad grid from the pinned Fritzing part, in millimetres.
MODULE_PITCH = 100 * MIL
MODULE_WIDTH = 718.7689 * MIL
MODULE_HEIGHT = 981.1702 * MIL
MODULE_COL_X = (60 * MIL, 660 * MIL)
MODULE_ROW_Y = tuple(113.99 * MIL + i * MODULE_PITCH for i in range(9))
MODULE_BOTTOM_X = tuple(160 * MIL + i * MODULE_PITCH for i in range(5))
PAD_DRILL = 1.0
PAD_DIAMETER = 1.8

# Silkscreen pad number to signal, read from the Fritzing part and confirmed
# against the Waveshare wiki, which names pad 23 as VSYS and pad 21 as 3V3.
MODULE_PADS = {
    23: ("5V", MODULE_COL_X[0], MODULE_ROW_Y[0]),
    22: ("GND", MODULE_COL_X[0], MODULE_ROW_Y[1]),
    21: ("3V3", MODULE_COL_X[0], MODULE_ROW_Y[2]),
    20: ("GPIO29", MODULE_COL_X[0], MODULE_ROW_Y[3]),
    19: ("GPIO28", MODULE_COL_X[0], MODULE_ROW_Y[4]),
    18: ("GPIO27", MODULE_COL_X[0], MODULE_ROW_Y[5]),
    17: ("GPIO26", MODULE_COL_X[0], MODULE_ROW_Y[6]),
    16: ("GPIO15", MODULE_COL_X[0], MODULE_ROW_Y[7]),
    15: ("GPIO14", MODULE_COL_X[0], MODULE_ROW_Y[8]),
    14: ("GPIO13", MODULE_BOTTOM_X[0], MODULE_ROW_Y[8]),
    13: ("GPIO12", MODULE_BOTTOM_X[1], MODULE_ROW_Y[8]),
    12: ("GPIO11", MODULE_BOTTOM_X[2], MODULE_ROW_Y[8]),
    11: ("GPIO10", MODULE_BOTTOM_X[3], MODULE_ROW_Y[8]),
    10: ("GPIO9", MODULE_BOTTOM_X[4], MODULE_ROW_Y[8]),
    9: ("GPIO8", MODULE_COL_X[1], MODULE_ROW_Y[8]),
    8: ("GPIO7", MODULE_COL_X[1], MODULE_ROW_Y[7]),
    7: ("GPIO6", MODULE_COL_X[1], MODULE_ROW_Y[6]),
    6: ("GPIO5", MODULE_COL_X[1], MODULE_ROW_Y[5]),
    5: ("GPIO4", MODULE_COL_X[1], MODULE_ROW_Y[4]),
    4: ("GPIO3", MODULE_COL_X[1], MODULE_ROW_Y[3]),
    3: ("GPIO2", MODULE_COL_X[1], MODULE_ROW_Y[2]),
    2: ("GPIO1", MODULE_COL_X[1], MODULE_ROW_Y[1]),
    1: ("GPIO0", MODULE_COL_X[1], MODULE_ROW_Y[0]),
}

LAYERS = """\
\t(layers
\t\t(0 "F.Cu" signal)
\t\t(2 "B.Cu" signal)
\t\t(9 "F.Adhes" user "F.Adhesive")
\t\t(11 "B.Adhes" user "B.Adhesive")
\t\t(13 "F.Paste" user)
\t\t(15 "B.Paste" user)
\t\t(5 "F.SilkS" user "F.Silkscreen")
\t\t(7 "B.SilkS" user "B.Silkscreen")
\t\t(1 "F.Mask" user)
\t\t(3 "B.Mask" user)
\t\t(17 "Dwgs.User" user "User.Drawings")
\t\t(19 "Cmts.User" user "User.Comments")
\t\t(21 "Eco1.User" user "User.Eco1")
\t\t(23 "Eco2.User" user "User.Eco2")
\t\t(25 "Edge.Cuts" user)
\t\t(27 "Margin" user)
\t\t(31 "F.CrtYd" user "F.Courtyard")
\t\t(29 "B.CrtYd" user "B.Courtyard")
\t\t(35 "F.Fab" user)
\t\t(33 "B.Fab" user)
\t)
"""


def tokenize(text: str) -> list:
    """Split an S-expression into nested lists, keeping quoted atoms whole."""
    tokens = re.findall(r'"(?:[^"\\]|\\.)*"|\(|\)|[^\s()]+', text)
    stack: list = []
    root: list = []
    for token in tokens:
        if token == "(":
            stack.append(root)
            root = []
        elif token == ")":
            node = root
            root = stack.pop()
            root.append(node)
        else:
            root.append(token)
    return root[0] if len(root) == 1 else root


def dump(node, indent: int = 0) -> str:
    pad = "\t" * indent
    if not isinstance(node, list):
        return str(node)
    if all(not isinstance(x, list) for x in node):
        return pad + "(" + " ".join(str(x) for x in node) + ")"
    parts = [pad + "(" + str(node[0])]
    for child in node[1:]:
        if isinstance(child, list):
            parts.append(dump(child, indent + 1))
        else:
            parts[-1] += " " + str(child)
    parts.append(pad + ")")
    return "\n".join(parts)


def stable_uuid(*parts: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "/".join(parts)))


def library_footprint(library: str, name: str) -> list:
    path = KICAD_FOOTPRINTS / f"{library}.pretty" / f"{name}.kicad_mod"
    if not path.exists():
        raise SystemExit(f"footprint not in the KiCad libraries: {library}:{name}")
    return tokenize(path.read_text())


def set_pad_net(footprint: list, pad_number: str, net: tuple) -> None:
    for node in footprint:
        if not (isinstance(node, list) and node and node[0] == "pad"):
            continue
        if str(node[1]).strip('"') != pad_number:
            continue
        node.append(["net", str(net[0]), f'"{net[1]}"'])
        return
    raise SystemExit(f"pad {pad_number} not in footprint {footprint[1]}")


def module_footprint(reference: str, value: str, x: float, y: float, rot: float = 0) -> list:
    """Build the Zero module footprint from the measured pad grid."""
    pads = []
    for number, (signal, px, py) in sorted(MODULE_PADS.items()):
        pads.append(
            [
                "pad",
                f'"{number}"',
                "thru_hole",
                "circle",
                ["at", f"{px:.4f}", f"{py:.4f}"],
                ["size", f"{PAD_DIAMETER}", f"{PAD_DIAMETER}"],
                ["drill", f"{PAD_DRILL}"],
                ["layers", '"*.Cu"', '"*.Mask"'],
                ["solder_mask_margin", "0"],
                ["uuid", stable_uuid(reference, "pad", str(number))],
            ]
        )
    outline = [
        ["fp_line", ["start", "0", "0"], ["end", f"{MODULE_WIDTH:.4f}", "0"],
         ["stroke", ["width", "0.12"], ["type", "solid"]], ["layer", '"F.SilkS"']],
        ["fp_line", ["start", f"{MODULE_WIDTH:.4f}", "0"],
         ["end", f"{MODULE_WIDTH:.4f}", f"{MODULE_HEIGHT:.4f}"],
         ["stroke", ["width", "0.12"], ["type", "solid"]], ["layer", '"F.SilkS"']],
        ["fp_line", ["start", f"{MODULE_WIDTH:.4f}", f"{MODULE_HEIGHT:.4f}"],
         ["end", "0", f"{MODULE_HEIGHT:.4f}"],
         ["stroke", ["width", "0.12"], ["type", "solid"]], ["layer", '"F.SilkS"']],
        ["fp_line", ["start", "0", f"{MODULE_HEIGHT:.4f}"], ["end", "0", "0"],
         ["stroke", ["width", "0.12"], ["type", "solid"]], ["layer", '"F.SilkS"']],
    ]
    return [
        "footprint",
        '"attack12:ZeroModule"',
        ["layer", '"F.Cu"'],
        ["uuid", stable_uuid(reference)],
        ["at", f"{x}", f"{y}", str(rot)],
        ["property", '"Reference"', f'"{reference}"',
         ["at", "0", "-1.5", "0"], ["layer", '"F.SilkS"'],
         ["uuid", stable_uuid(reference, "ref")]],
        ["property", '"Value"', f'"{value}"',
         ["at", "0", f"{MODULE_HEIGHT + 1.5:.4f}", "0"], ["layer", '"F.Fab"'],
         ["uuid", stable_uuid(reference, "val")]],
        ["attr", "through_hole"],
        *outline,
        *pads,
    ]


def pad_offsets(footprint: list) -> dict:
    """Pad centres in footprint-local millimetres, keyed by pad number."""
    offsets = {}
    for node in footprint:
        if not (isinstance(node, list) and node and node[0] == "pad"):
            continue
        number = str(node[1]).strip('"')
        at = next(x for x in node if isinstance(x, list) and x[0] == "at")
        offsets[number] = (float(at[1]), float(at[2]))
    return offsets


def rotate(px: float, py: float, deg: float) -> tuple:
    """Rotate a footprint-local point, with the board's Y axis pointing down.

    KiCad turns a footprint clockwise on screen for a positive angle, which is
    what the 90 and 270 branches below reproduce.
    """
    if deg % 360 == 0:
        return px, py
    if deg % 360 == 90:
        return py, -px
    if deg % 360 == 180:
        return -px, -py
    return -py, px


def footprint_of(part: dict) -> list:
    if part.get("module"):
        return module_footprint(part["ref"], part["value"], part["x"], part["y"], part["rot"])
    library, name = part["library"]
    return library_footprint(library, name)


def absolute(part: dict, pad: str) -> tuple:
    px, py = pad_offsets(footprint_of(part))[pad]
    dx, dy = rotate(px, py, part["rot"])
    return round(part["x"] + dx, 4), round(part["y"] + dy, 4)


# Reference, symbol, footprint, value, placement, pad to net.
COMPONENTS = [
    {
        "ref": "U1",
        "value": "RP2040 Zero (attacker)",
        "x": 22.257, "y": 29.922, "rot": 180,
        "module": True,
        "pads": {23: "DRV_5V", 22: "GND", 17: "DRV_IN", 20: "ENC_A",
                 18: "ENC_B", 19: "ENC_SW", 16: "TGT_UART"},
    },
    {
        "ref": "U2",
        "value": "RP2350 Zero (target)",
        "x": 47.0, "y": 5.0, "rot": 0,
        "module": True,
        "pads": {23: "TGT_5V", 22: "GND", 20: "ENC_A", 18: "ENC_B",
                 19: "ENC_SW", 1: "TGT_UART"},
    },
    {
        "ref": "Q1", "library": ("Package_TO_SOT_SMD", "SOT-23"),
        "value": "AO3400A", "x": 43.0, "y": 8.0, "rot": 0,
        "pads": {"1": "GATE", "2": "GND", "3": "TGT_5V"},
    },
    {
        "ref": "U3", "library": ("Package_TO_SOT_SMD", "SOT-23-6"),
        "value": "UCC27511ADBV", "x": 43.0, "y": 13.0, "rot": 0,
        "pads": {"1": "DRV_5V", "2": "DRV_ON", "3": "DRV_OFF",
                 "4": "GND", "5": "GND", "6": "DRV_IN"},
    },
    {
        "ref": "R1", "library": ("Resistor_SMD", "R_1206_3216Metric"),
        "value": "10", "x": 36.0, "y": 8.0, "rot": 0,
        "pads": {"1": "DRV_ON", "2": "GATE"},
    },
    {
        "ref": "R2", "library": ("Resistor_SMD", "R_1206_3216Metric"),
        "value": "10", "x": 36.0, "y": 11.0, "rot": 0,
        "pads": {"1": "DRV_OFF", "2": "GATE"},
    },
    {
        "ref": "R3", "library": ("Resistor_SMD", "R_0805_2012Metric"),
        "value": "10k", "x": 39.0, "y": 15.0, "rot": 90,
        "pads": {"1": "GATE", "2": "GND"},
    },
    {
        "ref": "C1", "library": ("Capacitor_SMD", "C_0603_1608Metric"),
        "value": "100n", "x": 33.0, "y": 13.0, "rot": 0,
        "pads": {"1": "DRV_5V", "2": "GND"},
    },
    {
        "ref": "C2", "library": ("Capacitor_SMD", "C_1206_3216Metric"),
        "value": "100u", "x": 33.0, "y": 16.0, "rot": 0,        "pads": {"1": "DRV_5V", "2": "GND"},
    },
]

NETS = ["GND", "TGT_5V", "DRV_5V", "GATE", "DRV_IN", "DRV_ON", "DRV_OFF",
        "ENC_A", "ENC_B", "ENC_SW", "TGT_UART"]

BOARD = (0.0, 0.0, 68.0, 34.0)

# Tracks and vias. The crowbar drain runs wide and short because it carries the
# pulse. The rest of the routing is not done: the three encoder lines need a
# crossing once the attacker module is turned around, and the supply and input
# corridors of the driver meet the gate net. Both want a placement pass first.
TRACKS = [
    ("TGT_5V", 1.5, "F.Cu", [(48.524, 7.895), (46.5, 7.895), (43.9375, 8.0)]),
]

VIAS = []


def build() -> str:
    net_index = {name: i + 1 for i, name in enumerate(NETS)}
    chunks = [
        "(kicad_pcb",
        "\t(version 20250513)",
        '\t(generator "pcbnew")',
        '\t(generator_version "10.0")',
        "\t(general\n\t\t(thickness 1.6)\n\t\t(legacy_teardrops no)\n\t)",
        '\t(paper "A4")',
        "\t(title_block\n\t\t(title \"attack12 VFI carrier\")\n\t\t(rev \"0.1\")\n\t)",
        LAYERS,
        "\t(setup\n\t\t(pad_to_mask_clearance 0)\n\t)",
        '\t(net 0 "")',
    ]
    for name, index in net_index.items():
        chunks.append(f'\t(net {index} "{name}")')

    for part in COMPONENTS:
        if part.get("module"):
            node = module_footprint(part["ref"], part["value"], part["x"], part["y"], part["rot"])
        else:
            library, name = part["library"]
            node = library_footprint(library, name)
            node[1] = f'"{library}:{name}"'
            node.insert(2, ["uuid", stable_uuid(part["ref"])])
            node.insert(3, ["at", str(part["x"]), str(part["y"]), str(part["rot"])])
            for prop in node:
                if isinstance(prop, list) and prop[0] == "property" and prop[1] == '"Reference"':
                    prop[2] = f'"{part["ref"]}"'
                if isinstance(prop, list) and prop[0] == "property" and prop[1] == '"Value"':
                    prop[2] = f'"{part["value"]}"'
        for pad, net in part["pads"].items():
            set_pad_net(node, str(pad), (net_index[net], net))
        chunks.append(dump(node, 1))

    for net, width, layer, points in TRACKS:
        for a, b in zip(points, points[1:]):
            chunks.append(
                dump(["segment", ["start", f"{a[0]}", f"{a[1]}"],
                      ["end", f"{b[0]}", f"{b[1]}"], ["width", str(width)],
                      ["layer", f'"{layer}"'],
                      ["net", str(net_index[net])],
                      ["uuid", stable_uuid("seg", net, str(a), str(b))]], 1)
            )

    for net, vx, vy in VIAS:
        chunks.append(
            dump(["via", ["at", str(vx), str(vy)], ["size", "0.8"],
                  ["drill", "0.4"], ["layers", '"F.Cu"', '"B.Cu"'],
                  ["net", str(net_index[net])],
                  ["uuid", stable_uuid("via", net, str(vx), str(vy))]], 1)
        )

    x0, y0, x1, y1 = BOARD
    chunks.append(
        dump(["zone", ["net", str(net_index["GND"])], ["net_name", '"GND"'],
              ["layer", '"B.Cu"'], ["uuid", stable_uuid("zone", "gnd")],
              ["hatch", "edge", "0.5"],
              ["connect_pads", ["clearance", "0.2"]],
              ["min_thickness", "0.25"], ["filled_areas_thickness", "no"],
              ["fill", ["thermal_gap", "0.3"], ["thermal_bridge_width", "0.3"]],
              ["polygon", ["pts",
                           ["xy", str(x0 + 0.3), str(y0 + 0.3)],
                           ["xy", str(x1 - 0.3), str(y0 + 0.3)],
                           ["xy", str(x1 - 0.3), str(y1 - 0.3)],
                           ["xy", str(x0 + 0.3), str(y1 - 0.3)]]]], 1)
    )
    for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)),
                 ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        chunks.append(
            dump(["gr_line", ["start", str(a[0]), str(a[1])],
                  ["end", str(b[0]), str(b[1])],
                  ["stroke", ["width", "0.15"], ["type", "solid"]],
                  ["layer", '"Edge.Cuts"'],
                  ["uuid", stable_uuid("edge", str(a), str(b))]], 1)
        )

    chunks.append(")")
    return "\n".join(chunks) + "\n"


def project() -> str:
    """The project file KiCad needs before it will open the board.

    Only the rules this board cares about are set: a 0.2 mm clearance and the
    track widths the routing uses. Everything else KiCad fills with defaults.
    """
    doc = {
        "board": {
            "3dviewports": [],
            "design_settings": {
                "defaults": {},
                "diff_pair_dimensions": [],
                "drc_exclusions": [],
                "meta": {"version": 2},
                "rule_severities": {},
                "rules": {
                    "max_error": 0.005,
                    "min_clearance": 0.2,
                    "min_copper_edge_clearance": 0.3,
                    "min_hole_clearance": 0.2,
                    "min_hole_to_hole": 0.25,
                    "min_through_hole_diameter": 0.3,
                    "min_track_width": 0.2,
                    "min_via_annular_width": 0.1,
                    "min_via_diameter": 0.5,
                },
                "teardrop_options": [
                    {"td_onpadsmd": True, "td_ontrackend": True,
                     "td_onroundshapesonly": False, "td_override": False,
                     "td_priority": 0}
                ],
                "teardrop_parameters": [
                    {"td_allow_use_two_tracks": True, "td_curve_segcount": 0,
                     "td_height_ratio": 1.0, "td_length_ratio": 1.0,
                     "td_maxheight": 2.0, "td_maxlen": 2.0,
                     "td_on_pad_in_zone": False}
                ],
                "track_widths": [0.0, 0.4, 0.6, 1.5],
                "tuning_pattern_settings": {},
                "via_dimensions": [{"diameter": 0.0, "drill": 0.0},
                                   {"diameter": 0.8, "drill": 0.4}],
                "zones_allow_external_fillets": False,
            },
            "layer_presets": [],
            "viewports": [],
        },
        "boards": [],
        "cvpcb": {"equivalence_files": []},
        "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
        "meta": {"filename": "attack12.kicad_pro", "version": 3},
        "net_settings": {
            "classes": [{
                "bus_width": 12, "clearance": 0.2, "diff_pair_gap": 0.25,
                "diff_pair_via_gap": 0.25, "diff_pair_width": 0.2,
                "line_style": 0, "microvia_diameter": 0.3,
                "microvia_drill": 0.1, "name": "Default",
                "pcb_color": "rgba(0, 0, 0, 0.000)",
                "priority": 2147483647,
                "schematic_color": "rgba(0, 0, 0, 0.000)",
                "track_width": 0.4, "via_diameter": 0.8, "via_drill": 0.4,
                "wire_width": 6,
            }],
            "meta": {"version": 4},
            "net_colors": None,
            "netclass_assignments": None,
            "netclass_patterns": [],
        },
        "pcbnew": {
            "last_paths": {"gencad": "", "idf": "", "netlist": "",
                           "specctra_dsn": "", "step": "", "vrml": ""},
            "page_layout_descr_file": "",
        },
        "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
        "sheets": [],
        "text_variables": {},
    }
    return json.dumps(doc, indent=2) + "\n"


def print_pads() -> int:
    for part in COMPONENTS:
        offsets = pad_offsets(footprint_of(part))
        for pad in sorted(part["pads"], key=lambda p: int(p)):
            x, y = absolute(part, str(pad))
            print(f"{part['ref']:>3}.{pad:<3} {part['pads'][pad]:<10} {x:8.4f} {y:8.4f}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--output", default=str(PROJECT / "attack12.kicad_pcb"))
    parser.add_argument("--pads", action="store_true",
                        help="print every routed pad and its absolute position")
    args = parser.parse_args()
    if args.pads:
        return print_pads()
    out = Path(args.output)
    out.write_text(build())
    pro = out.with_suffix(".kicad_pro")
    pro.write_text(project())
    print(f"wrote {out} ({out.stat().st_size} bytes, {len(COMPONENTS)} parts, {len(NETS)} nets)")
    print(f"wrote {pro} ({pro.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

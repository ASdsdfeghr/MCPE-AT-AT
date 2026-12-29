#!/usr/bin/env python3
"""
Procedural generator for the Imperial AT-AT Walker (Minecraft Bedrock 1.12.0 geometry + vanilla pixel-art texture).

Generates:
  - resource_pack/models/entity/at_at.geo.json
  - resource_pack/textures/entity/at_at.png
  - behavior_pack/pack_icon.png
  - resource_pack/pack_icon.png

Coordinate system (Bedrock 1.12.0 entity geometry):
  +Y = Up (Y=0 is ground plane)
  -Z = Forward (head & cannons face -Z)
  +Z = Backward (rear troop ramp & exhaust face +Z)
  +X = Left side (when viewed following Bedrock entity convention)
  -X = Right side (mirrored symmetrically across X=0)

True 1:1 Lore Scale (1 block = 16 geometry units):
  Height: 360 units (~22.5 blocks)
  Length: 320 units (~20.0 blocks, Z in [-160, +160])
  Width : 128 units (~8.0 blocks, X in [-64, +64])
"""

from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw

# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent.parent
RP_MODEL_PATH = ROOT_DIR / "resource_pack" / "models" / "entity" / "at_at.geo.json"
RP_TEX_PATH = ROOT_DIR / "resource_pack" / "textures" / "entity" / "at_at.png"
BP_ICON_PATH = ROOT_DIR / "behavior_pack" / "pack_icon.png"
RP_ICON_PATH = ROOT_DIR / "resource_pack" / "pack_icon.png"

GEO_IDENTIFIER = "geometry.atat.imperial_walker"
BLOCK_UNITS = 16

TARGET_WIDTH = 128   # 8.0 blocks (-64 .. +64)
TARGET_HEIGHT = 360  # 22.5 blocks (0 .. 360)
TARGET_LENGTH = 320  # 20.0 blocks (-160 .. +160)

TEX_W = 1024
TEX_H = 1024
UV_PAD = 2

# ---------------------------------------------------------------------------
# Color Palette (Muted Imperial Durasteel — Vanilla Minecraft Style)
# ---------------------------------------------------------------------------
def clamp(v: float) -> int:
    return max(0, min(255, int(round(v))))


def shade(rgb: Tuple[int, int, int], delta: int) -> Tuple[int, int, int]:
    return (clamp(rgb[0] + delta), clamp(rgb[1] + delta), clamp(rgb[2] + delta))


PAL = {
    "armor_light": (168, 172, 176),
    "armor_base": (138, 143, 148),
    "armor_mid": (118, 123, 129),
    "armor_dark": (92, 97, 103),
    "armor_belly": (78, 83, 89),
    "seam": (54, 58, 63),
    "joint_base": (68, 72, 78),
    "joint_dark": (42, 45, 50),
    "joint_deep": (28, 30, 34),
    "steel": (110, 115, 122),
    "chrome": (188, 194, 200),
    "rivet_hi": (182, 186, 190),
    "rivet_sh": (64, 68, 73),
    "grime": (96, 94, 90),
    "soot": (52, 50, 48),
    "stripe": (150, 142, 122),
    "visor_bezel": (34, 30, 32),
    "visor_dark": (146, 18, 22),
    "visor_mid": (218, 34, 34),
    "visor_bright": (255, 86, 60),
    "visor_core": (255, 186, 152),
    "amber_dim": (160, 110, 42),
    "amber_lit": (235, 175, 68),
}

FACE_DIRS = ("north", "south", "east", "west", "up", "down")


# ---------------------------------------------------------------------------
# Data Structures
# ---------------------------------------------------------------------------
@dataclass
class CubeSpec:
    origin: Tuple[float, float, float]
    size: Tuple[float, float, float]
    material: str = "armor_base"
    styles: Dict[str, str] = field(default_factory=dict)
    pivot: Optional[Tuple[float, float, float]] = None
    rotation: Optional[Tuple[float, float, float]] = None
    inflate: float = 0.0
    label: str = ""
    face_uvs: Dict[str, Tuple[int, int, int, int]] = field(default_factory=dict)

    def face_pixel_size(self, face: str) -> Tuple[int, int]:
        dx, dy, dz = self.size
        # Enforce integer texel sizes >= 1 at true 1:1 vanilla density (16 px / block)
        if face in ("north", "south"):
            return max(1, int(round(dx))), max(1, int(round(dy)))
        elif face in ("east", "west"):
            return max(1, int(round(dz))), max(1, int(round(dy)))
        else:  # up, down
            return max(1, int(round(dx))), max(1, int(round(dz)))


@dataclass
class BoneSpec:
    name: str
    parent: Optional[str]
    pivot: Tuple[float, float, float]
    rotation: Optional[Tuple[float, float, float]] = None
    cubes: List[CubeSpec] = field(default_factory=list)


class ATATBuilder:
    def __init__(self) -> None:
        self.bones: Dict[str, BoneSpec] = {}
        self.bone_order: List[str] = []

    def add_bone(
        self,
        name: str,
        parent: Optional[str],
        pivot: Tuple[float, float, float],
        rotation: Optional[Tuple[float, float, float]] = None,
    ) -> BoneSpec:
        if name in self.bones:
            raise ValueError(f"Duplicate bone name: {name}")
        if parent is not None and parent not in self.bones:
            raise ValueError(f"Parent bone '{parent}' not yet defined for '{name}'")
        bone = BoneSpec(name=name, parent=parent, pivot=pivot, rotation=rotation)
        self.bones[name] = bone
        self.bone_order.append(name)
        return bone

    def add_cube(
        self,
        bone: str,
        origin: Tuple[float, float, float],
        size: Tuple[float, float, float],
        material: str = "armor_base",
        styles: Optional[Dict[str, str]] = None,
        pivot: Optional[Tuple[float, float, float]] = None,
        rotation: Optional[Tuple[float, float, float]] = None,
        inflate: float = 0.0,
        label: str = "",
    ) -> None:
        self.bones[bone].cubes.append(
            CubeSpec(
                origin=origin,
                size=size,
                material=material,
                styles=dict(styles) if styles else {},
                pivot=pivot,
                rotation=rotation,
                inflate=inflate,
                label=label,
            )
        )

    def add_sym_cube(
        self,
        bone_l: str,
        bone_r: str,
        origin_l: Tuple[float, float, float],
        size: Tuple[float, float, float],
        material: str = "armor_base",
        styles_l: Optional[Dict[str, str]] = None,
        styles_r: Optional[Dict[str, str]] = None,
        pivot_l: Optional[Tuple[float, float, float]] = None,
        rotation_l: Optional[Tuple[float, float, float]] = None,
        inflate: float = 0.0,
        label: str = "",
    ) -> None:
        """Add a cube on the +X (left) side and its exact mirror on the -X (right) side."""
        x, y, z = origin_l
        dx, dy, dz = size
        origin_r = (-(x + dx), y, z)
        pivot_r = (-pivot_l[0], pivot_l[1], pivot_l[2]) if pivot_l else None
        rotation_r = (rotation_l[0], -rotation_l[1], -rotation_l[2]) if rotation_l else None

        sl = dict(styles_l) if styles_l else {}
        if styles_r is not None:
            sr = dict(styles_r)
        else:
            # Swap east/west face styles when mirroring across X=0
            sr = dict(sl)
            e_style = sl.get("east")
            w_style = sl.get("west")
            if e_style is not None:
                sr["west"] = e_style
            elif "west" in sr:
                del sr["west"]
            if w_style is not None:
                sr["east"] = w_style
            elif "east" in sr:
                del sr["east"]

        self.add_cube(bone_l, origin_l, size, material, sl, pivot_l, rotation_l, inflate, f"{label}_l")
        self.add_cube(bone_r, origin_r, size, material, sr, pivot_r, rotation_r, inflate, f"{label}_r")

    def add_centered_box(
        self,
        bone: str,
        half_w: float,
        y0: float,
        y1: float,
        z0: float,
        z1: float,
        material: str = "armor_base",
        styles: Optional[Dict[str, str]] = None,
        pivot: Optional[Tuple[float, float, float]] = None,
        rotation: Optional[Tuple[float, float, float]] = None,
        inflate: float = 0.0,
        label: str = "",
    ) -> None:
        self.add_cube(
            bone,
            (-half_w, y0, z0),
            (half_w * 2, y1 - y0, z1 - z0),
            material=material,
            styles=styles,
            pivot=pivot,
            rotation=rotation,
            inflate=inflate,
            label=label,
        )


# ---------------------------------------------------------------------------
# Geometry Construction — True 1:1 Lore-Accurate Imperial AT-AT Walker
# ---------------------------------------------------------------------------
def build_atat_geometry() -> ATATBuilder:
    b = ATATBuilder()

    # Exact hierarchy required:
    #   root -> body
    #   body -> neck -> head -> chin_cannon_l, chin_cannon_r, cheek_blaster_l, cheek_blaster_r
    #   body -> leg_{fl,fr,bl,br} -> hip_* -> upper_leg_* -> knee_* -> lower_leg_* -> ankle_* -> footpad_*
    b.add_bone("root", None, (0, 0, 0))
    b.add_bone("body", "root", (0, 214, 52))

    # =========================================================================
    # 1. MAIN ARMORED TROOP HULL & UNDERBELLY HATCH (`body`)
    #    Body Z spans from -44 (neck socket bulkhead) to +160 (rear bumper)
    #    Body Y spans from 196 (underbelly hatch) to 360 (dorsal crown)
    # =========================================================================

    # Lower structural underbelly keel & recessed troop drop hatch
    b.add_centered_box(
        "body", 32, 198, 218, -32, 148,
        material="armor_belly",
        styles={"down": "belly_hull", "north": "armor_dark", "south": "vent_horiz", "east": "armor_dark", "west": "armor_dark"},
        label="underbelly_core",
    )
    # Central underbelly drop hatch (distinct raised frame + double doors)
    b.add_centered_box(
        "body", 20, 194, 198, 28, 86,
        material="armor_dark",
        styles={"down": "belly_hatch", "north": "joint_trim", "south": "joint_trim", "east": "joint_trim", "west": "joint_trim"},
        label="underbelly_hatch",
    )
    # Underbelly fore/aft armor skids flanking the hatch
    b.add_centered_box(
        "body", 24, 195, 198, -22, 20,
        material="joint_base",
        styles={"down": "vent_horiz"},
        label="belly_front_skid",
    )
    b.add_centered_box(
        "body", 24, 195, 198, 94, 140,
        material="joint_base",
        styles={"down": "vent_horiz"},
        label="belly_rear_skid",
    )
    # Side belly engine intake skirts bridging the gap between front & rear legs
    b.add_sym_cube(
        "body", "body",
        (32, 204, 24), (10, 18, 60),
        material="armor_dark",
        styles_l={"east": "side_vents", "down": "belly_hull", "north": "joint_trim", "south": "joint_trim"},
        label="belly_mid_skirt",
    )
    # Underside spherical/cylindrical fuel coolant pods between front legs
    b.add_sym_cube(
        "body", "body",
        (16, 188, -16), (12, 10, 26),
        material="joint_base",
        styles_l={"down": "pipe_rib", "east": "pipe_rib", "west": "pipe_rib"},
        label="belly_coolant_pod",
    )

    # Lower hull drive-bay belt (wraps hip axles at Z=-4 and Z=+112)
    b.add_centered_box(
        "body", 40, 218, 254, -40, 152,
        material="armor_mid",
        styles={
            "north": "armor_glacis",
            "south": "rear_bulkhead",
            "east": "drive_belt",
            "west": "drive_belt",
            "down": "belly_hull",
            "up": "armor_panel",
        },
        label="hull_drive_belt",
    )
    # Front armored chin bulkhead surrounding neck collar
    b.add_centered_box(
        "body", 32, 224, 252, -46, -40,
        material="armor_dark",
        styles={"north": "joint_trim", "east": "armor_dark", "west": "armor_dark", "down": "joint_trim"},
        label="neck_socket_lower",
    )
    # Rear sloped armored lower bumper / exhaust plenum (reaches Z = +160!)
    b.add_centered_box(
        "body", 34, 220, 254, 152, 160,
        material="armor_dark",
        styles={"south": "rear_vents", "east": "armor_dark", "west": "armor_dark", "down": "belly_hull", "up": "armor_mid"},
        label="rear_bumper",
    )

    # Main armored troop transport hull (iconic tall flared slab)
    b.add_centered_box(
        "body", 44, 254, 322, -44, 154,
        material="armor_base",
        styles={
            "north": "front_bulkhead",
            "south": "rear_hull",
            "east": "hull_flank",
            "west": "hull_flank",
            "up": "armor_panel",
            "down": "armor_dark",
        },
        label="hull_main",
    )

    # Iconic AT-AT flank armor reliefs (forward drive bay, mid troop bay, rear reactor bay)
    # Offset outward by +2 units (X=44..46) to prevent z-fighting and create bold relief
    b.add_sym_cube(
        "body", "body",
        (44, 258, -36), (3, 56, 48),
        material="armor_light",
        styles_l={"east": "armor_bay_front", "north": "joint_trim", "south": "joint_trim", "up": "armor_light", "down": "armor_dark"},
        label="flank_panel_front",
    )
    b.add_sym_cube(
        "body", "body",
        (44, 260, 18), (4, 52, 74),
        material="armor_light",
        styles_l={"east": "armor_bay_mid", "north": "armor_mid", "south": "armor_mid", "up": "armor_light", "down": "armor_dark"},
        label="flank_panel_mid",
    )
    # Vertical structural expansion ribs across the middle troop compartment
    for i, rz in enumerate((28, 46, 64, 82)):
        b.add_sym_cube(
            "body", "body",
            (48, 264, rz), (1, 44, 4),
            material="armor_mid",
            styles_l={"east": "joint_trim"},
            label=f"flank_rib_{i}",
        )
    # Rear reactor flank armor relief
    b.add_sym_cube(
        "body", "body",
        (44, 258, 98), (3, 56, 50),
        material="armor_light",
        styles_l={"east": "armor_bay_rear", "north": "joint_trim", "south": "joint_trim", "up": "armor_light", "down": "armor_dark"},
        label="flank_panel_rear",
    )
    # Signature upper side-lip bumper strip running full length of hull flanks
    b.add_sym_cube(
        "body", "body",
        (44, 314, -40), (3, 6, 190),
        material="armor_mid",
        styles_l={"east": "armor_strip", "up": "armor_light", "down": "armor_dark"},
        label="flank_upper_trim",
    )
    # Lower horizontal armored skirt bar above drive drums
    b.add_sym_cube(
        "body", "body",
        (42, 246, -38), (4, 8, 188),
        material="armor_dark",
        styles_l={"east": "armor_strip", "up": "armor_mid", "down": "joint_dark"},
        label="flank_lower_trim",
    )

    # Front hull heavy glacis bevels flanking the neck tunnel
    b.add_sym_cube(
        "body", "body",
        (20, 254, -48), (20, 62, 4),
        material="armor_mid",
        styles_l={"north": "armor_glacis", "east": "armor_dark", "up": "armor_light"},
        label="front_cheek_armor",
    )
    # Upper front overhang brow above neck socket
    b.add_centered_box(
        "body", 38, 294, 320, -48, -44,
        material="armor_mid",
        styles={"north": "front_brow", "down": "joint_dark", "up": "armor_light", "east": "armor_mid", "west": "armor_mid"},
        label="front_upper_brow",
    )
    # Recessed rear troop embarkation ramp & twin reactor exhaust stacks
    b.add_centered_box(
        "body", 38, 256, 318, 154, 159,
        material="armor_mid",
        styles={"south": "rear_hatch", "east": "armor_dark", "west": "armor_dark", "up": "armor_light"},
        label="rear_ramp_housing",
    )
    b.add_sym_cube(
        "body", "body",
        (22, 278, 159), (10, 28, 1),
        material="joint_dark",
        styles_l={"south": "vent_horiz"},
        label="rear_exhaust_grille",
    )

    # Stepped sloped upper carapace (creates the unmistakable trapezoidal AT-AT roof)
    b.add_centered_box(
        "body", 38, 322, 336, -40, 148,
        material="armor_light",
        styles={"up": "roof_armor", "north": "armor_glacis", "south": "armor_glacis", "east": "armor_strip", "west": "armor_strip"},
        label="roof_tier_1",
    )
    b.add_centered_box(
        "body", 30, 336, 348, -32, 138,
        material="armor_light",
        styles={"up": "roof_armor", "north": "armor_glacis", "south": "armor_glacis", "east": "armor_strip", "west": "armor_strip"},
        label="roof_tier_2",
    )
    # Central armored dorsal spine
    b.add_centered_box(
        "body", 18, 348, 355, -22, 126,
        material="armor_base",
        styles={"up": "roof_spine", "north": "joint_trim", "south": "joint_trim", "east": "armor_mid", "west": "armor_mid"},
        label="roof_spine",
    )
    # Dorsal command hatches, cooling cowls, and armored sensor ridge reaching EXACT Y = 360
    b.add_centered_box(
        "body", 12, 355, 360, -8, 18,
        material="armor_mid",
        styles={"up": "roof_hatch", "north": "joint_trim", "south": "joint_trim", "east": "joint_trim", "west": "joint_trim"},
        label="dorsal_hatch_front",
    )
    b.add_centered_box(
        "body", 14, 355, 359, 38, 86,
        material="armor_dark",
        styles={"up": "vent_horiz", "north": "joint_trim", "south": "joint_trim", "east": "vent_horiz", "west": "vent_horiz"},
        label="dorsal_cooling_bank",
    )
    b.add_centered_box(
        "body", 10, 355, 360, 96, 118,
        material="armor_mid",
        styles={"up": "roof_hatch", "north": "joint_trim", "south": "joint_trim", "east": "joint_trim", "west": "joint_trim"},
        label="dorsal_hatch_rear",
    )
    # Shoulder drive-unit armor blisters protruding above front & rear legs
    for tag, hz in (("front", -4), ("rear", 112)):
        b.add_sym_cube(
            "body", "body",
            (40, 212, hz - 20), (8, 34, 40),
            material="armor_dark",
            styles_l={"east": "joint_drum", "north": "armor_dark", "south": "armor_dark", "up": "armor_mid", "down": "joint_dark"},
            label=f"hip_fender_{tag}",
        )

    # =========================================================================
    # 2. NECK (`neck`, child of `body`)
    #    Flexible ribbed armored bellows connecting hull bulkhead to cockpit head
    # =========================================================================
    b.add_bone("neck", "body", (0, 268, -42))

    # Inner dark flexible core spine (sunk inside body to -32 and inside head to -78 -> ZERO gap when pivoting)
    b.add_centered_box(
        "neck", 14, 254, 282, -80, -32,
        material="joint_dark",
        styles={"north": "joint_dark", "south": "joint_dark", "east": "neck_bellows", "west": "neck_bellows", "up": "neck_bellows", "down": "neck_bellows"},
        label="neck_core",
    )
    # 4 stepped octagonal bellows armor rings along the exposed neck
    for i, rz in enumerate((-74, -64, -54, -44)):
        ring_hw = 17 if i % 2 == 0 else 15.5
        ring_dy = 17 if i % 2 == 0 else 15
        b.add_centered_box(
            "neck", ring_hw, 268 - ring_dy, 268 + ring_dy, rz - 3, rz + 3,
            material="armor_dark" if i % 2 == 0 else "joint_base",
            styles={"east": "joint_trim", "west": "joint_trim", "up": "joint_trim", "down": "joint_trim", "north": "joint_dark", "south": "joint_dark"},
            label=f"neck_ring_{i}",
        )
    # Upper and lower armored hydraulic piston struts bracketing the neck
    b.add_sym_cube(
        "neck", "neck",
        (12, 280, -76), (5, 5, 36),
        material="steel",
        styles_l={"east": "hydraulic", "west": "hydraulic", "up": "hydraulic"},
        label="neck_piston_top",
    )
    b.add_sym_cube(
        "neck", "neck",
        (10, 249, -76), (5, 5, 36),
        material="steel",
        styles_l={"east": "hydraulic", "west": "hydraulic", "down": "hydraulic"},
        label="neck_piston_bot",
    )

    # =========================================================================
    # 3. COMMAND COCKPIT HEAD (`head`, child of `neck`)
    #    Iconic armored trapezoidal AT-AT head with glowing red visor & optics
    #    Z spans -138 (front visor armor) to -74 (rear socket)
    # =========================================================================
    b.add_bone("head", "neck", (0, 268, -76))

    # Main armored head chassis
    b.add_centered_box(
        "head", 23, 242, 294, -130, -74,
        material="armor_base",
        styles={
            "north": "head_face",
            "south": "rear_bulkhead",
            "east": "head_cheek",
            "west": "head_cheek",
            "up": "roof_armor",
            "down": "armor_dark",
        },
        label="head_main",
    )
    # Rear rounded/stepped turret collar wrapping neck joint
    b.add_centered_box(
        "head", 20, 248, 288, -74, -68,
        material="armor_mid",
        styles={"south": "joint_dark", "east": "armor_mid", "west": "armor_mid", "up": "armor_light", "down": "armor_dark"},
        label="head_rear_collar",
    )
    # Stepped angled upper forehead armor cap (classic sloping helmet silhouette)
    b.add_centered_box(
        "head", 20, 294, 303, -124, -78,
        material="armor_light",
        styles={"up": "roof_armor", "north": "armor_glacis", "south": "armor_glacis", "east": "armor_light", "west": "armor_light"},
        label="head_crown_1",
    )
    b.add_centered_box(
        "head", 14, 303, 308, -114, -84,
        material="armor_light",
        styles={"up": "roof_hatch", "north": "joint_trim", "south": "joint_trim"},
        label="head_crown_hatch",
    )
    # Heavy protruding front snout/jaw housing
    b.add_centered_box(
        "head", 20, 242, 288, -138, -130,
        material="armor_base",
        styles={"north": "head_snout", "east": "armor_mid", "west": "armor_mid", "up": "armor_light", "down": "armor_dark"},
        label="head_snout",
    )
    # Armored eyebrow overhang shielding the glowing red cockpit visor
    b.add_centered_box(
        "head", 21, 282, 290, -141, -136,
        material="armor_mid",
        styles={"north": "armor_strip", "down": "joint_dark", "up": "armor_light"},
        label="head_brow",
    )
    # ICONIC GLOWING RED COCKPIT VISOR (recessed 1u behind -141 brow lip)
    b.add_centered_box(
        "head", 17, 272, 282, -140, -138,
        material="visor_glow",
        styles={"north": "cockpit_visor", "east": "visor_bezel", "west": "visor_bezel", "up": "visor_bezel", "down": "visor_bezel"},
        label="cockpit_visor",
    )
    # Side viewport slits on left/right temples (subtle narrow red glow strips)
    b.add_sym_cube(
        "head", "head",
        (23, 274, -126), (1, 5, 16),
        material="visor_bezel",
        styles_l={"east": "side_visor", "north": "visor_bezel", "south": "visor_bezel"},
        label="head_side_visor",
    )
    # Lower chin armored gun-carriage housing
    b.add_centered_box(
        "head", 18, 234, 242, -128, -94,
        material="armor_dark",
        styles={"north": "joint_trim", "down": "belly_hull", "east": "armor_dark", "west": "armor_dark"},
        label="head_chin_mount",
    )
    # Cheek blaster armored blister pods (base attached firmly to head sides)
    b.add_sym_cube(
        "head", "head",
        (23, 252, -124), (4, 16, 22),
        material="armor_mid",
        styles_l={"east": "joint_drum", "north": "joint_trim", "south": "joint_trim", "up": "armor_light", "down": "armor_dark"},
        label="head_cheek_pod",
    )
    # Forehead optical sensor bump / targeting rangefinder
    b.add_centered_box(
        "head", 5, 290, 295, -137, -128,
        material="joint_base",
        styles={"north": "sensor_eye", "up": "armor_mid"},
        label="head_rangefinder",
    )
    # Top ear/antenna sensor pods on head flanks
    b.add_sym_cube(
        "head", "head",
        (19, 294, -104), (3, 12, 8),
        material="joint_base",
        styles_l={"east": "joint_trim", "north": "joint_dark"},
        label="head_sensor_ear",
    )

    # =========================================================================
    # 4. HEAD WEAPONS (`chin_cannon_l/r`, `cheek_blaster_l/r` — children of `head`)
    #    Chin cannon muzzle tips reach EXACT Z = -160!
    # =========================================================================
    b.add_bone("chin_cannon_l", "head", (11, 237, -118))
    b.add_bone("chin_cannon_r", "head", (-11, 237, -118))

    # Breech housing
    b.add_sym_cube(
        "chin_cannon_l", "chin_cannon_r",
        (7, 232, -136), (8, 10, 20),
        material="joint_base",
        styles_l={"east": "cannon_breech", "west": "cannon_breech", "up": "joint_trim", "down": "joint_dark"},
        label="chin_breech",
    )
    # Heavy cooling jacket sleeve
    b.add_sym_cube(
        "chin_cannon_l", "chin_cannon_r",
        (8.5, 234, -148), (5, 6, 12),
        material="steel",
        styles_l={"east": "cannon_sleeve", "west": "cannon_sleeve", "up": "cannon_sleeve", "down": "cannon_sleeve"},
        label="chin_jacket",
    )
    # Long main laser cannon barrel (reaches EXACT Z = -160!)
    b.add_sym_cube(
        "chin_cannon_l", "chin_cannon_r",
        (9.5, 235.5, -160), (3, 3, 12),
        material="joint_dark",
        styles_l={"north": "cannon_muzzle", "east": "cannon_barrel", "west": "cannon_barrel", "up": "cannon_barrel", "down": "cannon_barrel"},
        label="chin_barrel",
    )

    # Cheek medium blasters (mounted on outer cheek gimbal pods)
    b.add_bone("cheek_blaster_l", "head", (29, 258, -114))
    b.add_bone("cheek_blaster_r", "head", (-29, 258, -114))

    # Gimbal collar
    b.add_sym_cube(
        "cheek_blaster_l", "cheek_blaster_r",
        (27, 254, -120), (6, 8, 12),
        material="joint_base",
        styles_l={"east": "joint_drum", "north": "joint_trim", "south": "joint_trim"},
        label="cheek_gimbal",
    )
    # Blaster barrel extending forward
    b.add_sym_cube(
        "cheek_blaster_l", "cheek_blaster_r",
        (28.5, 256.5, -144), (3, 3, 24),
        material="joint_dark",
        styles_l={"north": "cannon_muzzle", "east": "cannon_barrel", "west": "cannon_barrel", "up": "cannon_barrel", "down": "cannon_barrel"},
        label="cheek_barrel",
    )
    # Muzzle stabilizer ring
    b.add_sym_cube(
        "cheek_blaster_l", "cheek_blaster_r",
        (28, 256, -138), (4, 4, 3),
        material="steel",
        styles_l={"north": "joint_trim"},
        label="cheek_collar",
    )

    # =========================================================================
    # 5. FOUR ARTICULATED LEGS (`leg_fl`, `leg_fr`, `leg_bl`, `leg_br`)
    #    Each has exact chain: leg_* -> hip_* -> upper_leg_* -> knee_* -> lower_leg_* -> ankle_* -> footpad_*
    #    Leg centerline X = ±42, outer footpad armor spurs reach EXACT ±64 (width = 128 = 8.0 blocks!)
    #    Footpad bottom sits flush at EXACT Y = 0!
    # =========================================================================
    leg_defs = [
        # (suffix, side_sign (+1=left/+X, -1=right/-X), hip_z, knee_z_offset, ankle_z_offset)
        # Subtle staggered lore-accurate standing stance with footpads flush at Y=0:
        ("fl", +1, -4, -3, -2),
        ("fr", -1, -4, -3, -2),
        ("bl", +1, 112, 3, 2),
        ("br", -1, 112, 3, 2),
    ]

    # Build paired legs symmetrically (left then right via mirror helpers where helpful)
    hip_y = 216
    knee_y = 116
    ankle_y = 20
    leg_cx = 42

    for suffix, sgn, hz, kz_off, az_off in leg_defs:
        cx = sgn * leg_cx
        kz = hz + kz_off
        az = hz + az_off

        leg_bone = f"leg_{suffix}"
        hip_bone = f"hip_{suffix}"
        upper_bone = f"upper_leg_{suffix}"
        knee_bone = f"knee_{suffix}"
        lower_bone = f"lower_leg_{suffix}"
        ankle_bone = f"ankle_{suffix}"
        foot_bone = f"footpad_{suffix}"

        b.add_bone(leg_bone, "body", (cx, hip_y, hz))
        b.add_bone(hip_bone, leg_bone, (cx, hip_y, hz))
        b.add_bone(upper_bone, hip_bone, (cx, hip_y, hz))
        b.add_bone(knee_bone, upper_bone, (cx, knee_y, kz))
        b.add_bone(lower_bone, knee_bone, (cx, knee_y, kz))
        b.add_bone(ankle_bone, lower_bone, (cx, ankle_y, az))
        b.add_bone(foot_bone, ankle_bone, (cx, 8, az))

        def place_box(bone: str, lx0: float, y0: float, z0: float, dx: float, dy: float, dz: float,
                      material: str, styles: Dict[str, str], label: str) -> None:
            """Place box given left-side coordinates (centered around +leg_cx), mirrored cleanly for sgn=-1."""
            if sgn == +1:
                b.add_cube(bone, (lx0, y0, z0), (dx, dy, dz), material, styles, label=f"{label}_{suffix}")
            else:
                rx0 = -(lx0 + dx)
                ms = dict(styles)
                e_s = styles.get("east")
                w_s = styles.get("west")
                if e_s is not None:
                    ms["west"] = e_s
                elif "west" in ms:
                    del ms["west"]
                if w_s is not None:
                    ms["east"] = w_s
                elif "east" in ms:
                    del ms["east"]
                b.add_cube(bone, (rx0, y0, z0), (dx, dy, dz), material, ms, label=f"{label}_{suffix}")

        # --- HIP DRIVE DRUM (`hip_*`) ---
        place_box(
            hip_bone, leg_cx - 12, hip_y - 16, hz - 16, 28, 32, 32,
            "joint_base",
            {"east": "joint_drum", "west": "joint_drum", "north": "joint_trim", "south": "joint_trim", "up": "armor_mid", "down": "joint_dark"},
            "hip_drum",
        )
        # Outer armored hip hub cap (protrudes cleanly to X = ±60)
        place_box(
            hip_bone, leg_cx + 16, hip_y - 11, hz - 11, 2, 22, 22,
            "armor_mid",
            {"east": "joint_drum", "north": "joint_trim", "south": "joint_trim", "up": "armor_light", "down": "armor_dark"},
            "hip_hub_cap",
        )

        # --- UPPER LEG (`upper_leg_*`) — heavy armored thigh fairing ---
        # Main vertical leg shaft connecting hip drum solidly down to knee drum
        uz = (hz + kz) / 2.0
        place_box(
            upper_bone, leg_cx - 10, knee_y + 6, uz - 12, 20, hip_y - knee_y - 12, 24,
            "armor_base",
            {"east": "leg_armor", "west": "leg_armor", "north": "leg_shin", "south": "leg_rear"},
            "upper_shaft",
        )
        # Outer sculpted armor plate
        place_box(
            upper_bone, leg_cx + 10, knee_y + 18, uz - 9, 3, hip_y - knee_y - 34, 18,
            "armor_light",
            {"east": "leg_plate", "north": "armor_mid", "south": "armor_mid", "up": "armor_light", "down": "armor_dark"},
            "upper_outer_plate",
        )
        # Front vertical armor rib
        place_box(
            upper_bone, leg_cx - 6, knee_y + 16, uz - 14, 12, hip_y - knee_y - 30, 2,
            "armor_mid",
            {"north": "leg_shin", "east": "joint_trim", "west": "joint_trim"},
            "upper_front_rib",
        )
        # Rear hydraulic piston rod
        place_box(
            upper_bone, leg_cx - 4, knee_y + 14, uz + 12, 8, hip_y - knee_y - 26, 4,
            "steel",
            {"south": "hydraulic", "east": "hydraulic", "west": "hydraulic"},
            "upper_piston",
        )

        # --- KNEE JOINT (`knee_*`) — iconic prominent AT-AT circular knee drum ---
        place_box(
            knee_bone, leg_cx - 12, knee_y - 12, kz - 13, 24, 24, 26,
            "joint_base",
            {"east": "joint_drum", "west": "joint_drum", "north": "joint_trim", "south": "joint_trim", "up": "armor_mid", "down": "armor_dark"},
            "knee_drum",
        )
        # Protruding armored knee shield cap on outer face
        place_box(
            knee_bone, leg_cx + 12, knee_y - 8, kz - 8, 3, 16, 16,
            "armor_light",
            {"east": "joint_drum", "north": "joint_trim", "south": "joint_trim", "up": "armor_light", "down": "armor_dark"},
            "knee_outer_cap",
        )
        # Front angled knee guard plate
        place_box(
            knee_bone, leg_cx - 9, knee_y - 9, kz - 16, 18, 18, 3,
            "armor_mid",
            {"north": "armor_bay_front", "east": "armor_dark", "west": "armor_dark", "up": "armor_light", "down": "armor_dark"},
            "knee_front_guard",
        )

        # --- LOWER LEG (`lower_leg_*`) — slightly slimmer armored shin ---
        lz = (kz + az) / 2.0
        place_box(
            lower_bone, leg_cx - 8.5, ankle_y + 6, lz - 10, 17, knee_y - ankle_y - 12, 20,
            "armor_base",
            {"east": "leg_armor", "west": "leg_armor", "north": "leg_shin", "south": "leg_rear"},
            "lower_shaft",
        )
        # Outer shin armor fairing
        place_box(
            lower_bone, leg_cx + 8.5, ankle_y + 18, lz - 7, 2.5, knee_y - ankle_y - 34, 14,
            "armor_light",
            {"east": "leg_plate", "north": "armor_mid", "south": "armor_mid", "up": "armor_light", "down": "armor_dark"},
            "lower_outer_plate",
        )
        # Front hydraulic guide rail
        place_box(
            lower_bone, leg_cx - 5, ankle_y + 14, lz - 12, 10, knee_y - ankle_y - 26, 2,
            "armor_mid",
            {"north": "leg_shin", "east": "joint_trim", "west": "joint_trim"},
            "lower_front_rib",
        )
        # Rear calf shock absorber piston
        place_box(
            lower_bone, leg_cx - 3.5, ankle_y + 12, lz + 10, 7, knee_y - ankle_y - 22, 4,
            "steel",
            {"south": "hydraulic", "east": "hydraulic", "west": "hydraulic"},
            "lower_piston",
        )
        # Lower cuff flare transitioning into ankle joint
        place_box(
            lower_bone, leg_cx - 10.5, ankle_y + 6, az - 12, 21, 12, 24,
            "armor_dark",
            {"east": "armor_strip", "west": "armor_strip", "north": "armor_strip", "south": "armor_strip", "up": "armor_mid", "down": "joint_dark"},
            "lower_cuff",
        )

        # --- ANKLE JOINT (`ankle_*`) ---
        place_box(
            ankle_bone, leg_cx - 10, ankle_y - 8, az - 10, 20, 14, 20,
            "joint_base",
            {"east": "joint_drum", "west": "joint_drum", "north": "joint_trim", "south": "joint_trim", "up": "armor_mid", "down": "joint_dark"},
            "ankle_gimbal",
        )
        # Small outer ankle axle bolts
        place_box(
            ankle_bone, leg_cx + 10, ankle_y - 5, az - 5, 2, 10, 10,
            "steel",
            {"east": "joint_drum"},
            "ankle_bolt_outer",
        )
        # Front & back ankle stabilizer hydraulic pistons
        for ptag, pz_off in (("front", -13), ("back", 9)):
            place_box(
                ankle_bone, leg_cx - 3, 12, az + pz_off, 6, 12, 4,
                "steel",
                {"north": "hydraulic", "south": "hydraulic", "east": "hydraulic", "west": "hydraulic"},
                f"ankle_piston_{ptag}",
            )

        # --- FOOTPAD (`footpad_*`) — iconic wide splayed armored AT-AT feet flush at Y = 0! ---
        # Stepped upper ankle dome socket (Y=8..14)
        place_box(
            foot_bone, leg_cx - 14, 8, az - 14, 28, 6, 28,
            "armor_mid",
            {"up": "foot_top", "north": "foot_side", "south": "foot_side", "east": "foot_side", "west": "foot_side"},
            "foot_dome",
        )
        # Main thick circular/octagonal base pad (Y=0..8), X from leg_cx-19 to leg_cx+19
        place_box(
            foot_bone, leg_cx - 19, 0, az - 19, 38, 8, 38,
            "armor_dark",
            {"up": "foot_top", "down": "foot_sole", "north": "foot_side", "south": "foot_side", "east": "foot_side", "west": "foot_side"},
            "foot_base",
        )
        # 4 wide armored toe claws (outer toe hits EXACT leg_cx + 22 = 64 -> total width 128 = 8.0 blocks!)
        # Outer toe (+X on left leg, -X on right leg)
        place_box(
            foot_bone, leg_cx + 19, 0, az - 10, 3, 6, 20,
            "armor_mid",
            {"up": "foot_top", "down": "foot_sole", "east": "foot_toe", "north": "foot_side", "south": "foot_side"},
            "foot_toe_outer",
        )
        # Inner toe
        place_box(
            foot_bone, leg_cx - 22, 0, az - 10, 3, 6, 20,
            "armor_mid",
            {"up": "foot_top", "down": "foot_sole", "west": "foot_toe", "north": "foot_side", "south": "foot_side"},
            "foot_toe_inner",
        )
        # Front toe
        place_box(
            foot_bone, leg_cx - 10, 0, az - 22, 20, 6, 3,
            "armor_mid",
            {"up": "foot_top", "down": "foot_sole", "north": "foot_toe", "east": "foot_side", "west": "foot_side"},
            "foot_toe_front",
        )
        # Rear toe
        place_box(
            foot_bone, leg_cx - 10, 0, az + 19, 20, 6, 3,
            "armor_mid",
            {"up": "foot_top", "down": "foot_sole", "south": "foot_toe", "east": "foot_side", "west": "foot_side"},
            "foot_toe_rear",
        )

    return b


# ---------------------------------------------------------------------------
# Non-Overlapping Per-Face UV Shelf Packer
# ---------------------------------------------------------------------------
def pack_uvs(builder: ATATBuilder, tex_w: int = TEX_W, tex_h: int = TEX_H, pad: int = UV_PAD) -> float:
    """Pack every cube face rectangle with strict zero overlap and padding."""
    items: List[Tuple[int, int, CubeSpec, str]] = []
    for bname in builder.bone_order:
        for cube in builder.bones[bname].cubes:
            for face in FACE_DIRS:
                w, h = cube.face_pixel_size(face)
                items.append((w, h, cube, face))

    # Sort tallest first for high shelf packing efficiency
    items.sort(key=lambda t: (t[1], t[0]), reverse=True)

    cur_x = pad
    cur_y = pad
    row_h = 0
    used_area = 0
    placed_rects: List[Tuple[int, int, int, int]] = []

    for w, h, cube, face in items:
        if cur_x + w + pad > tex_w:
            cur_x = pad
            cur_y += row_h + pad
            row_h = 0
        if cur_y + h + pad > tex_h:
            raise RuntimeError(
                f"UV atlas overflow! Needed more than {tex_w}x{tex_h} at y={cur_y + h + pad}. "
                f"Increase TEX_W/TEX_H."
            )
        cube.face_uvs[face] = (cur_x, cur_y, w, h)
        placed_rects.append((cur_x, cur_y, cur_x + w, cur_y + h))
        used_area += w * h
        cur_x += w + pad
        if h > row_h:
            row_h = h

    # Verify zero overlap across ALL placed rects (including checking strict separation)
    # Sort by x0 for fast sweep-line verification
    placed_rects.sort(key=lambda r: (r[0], r[1]))
    for i in range(len(placed_rects)):
        ax0, ay0, ax1, ay1 = placed_rects[i]
        assert 0 <= ax0 < ax1 <= tex_w and 0 <= ay0 < ay1 <= tex_h, "UV out of bounds!"
        for j in range(i + 1, len(placed_rects)):
            bx0, by0, bx1, by1 = placed_rects[j]
            if bx0 >= ax1:
                break
            # Overlap check
            if not (by1 <= ay0 or by0 >= ay1):
                raise RuntimeError(f"UV overlap detected between {placed_rects[i]} and {placed_rects[j]}")

    return (used_area / (tex_w * tex_h)) * 100.0


# ---------------------------------------------------------------------------
# Procedural Vanilla Pixel-Art Texture Painter
# ---------------------------------------------------------------------------
def _rng_for(seed_str: str) -> random.Random:
    return random.Random(hash(seed_str) & 0xFFFFFFFF)


def _draw_panel_bevel(px, x: int, y: int, w: int, h: int, base: Tuple[int, int, int], rng: random.Random,
                      noise: int = 4, rivets: bool = True, grime_bottom: bool = False) -> None:
    """Fill a rectangle with vanilla pixel-art grain, subtle 1px bevel, and optional corner rivets."""
    for dy in range(h):
        for dx in range(w):
            n = rng.randint(-noise, noise)
            # Subtle horizontal brushed-durasteel banding
            if dy % 8 == 0 and noise > 2:
                n -= 2
            c = shade(base, n)
            if grime_bottom and h >= 6 and dy >= h - max(2, h // 4):
                t = (dy - (h - max(2, h // 4))) / max(1, max(2, h // 4))
                if rng.random() < 0.35 + 0.45 * t:
                    c = (
                        clamp(c[0] * (1 - 0.3 * t) + PAL["grime"][0] * (0.3 * t)),
                        clamp(c[1] * (1 - 0.3 * t) + PAL["grime"][1] * (0.3 * t)),
                        clamp(c[2] * (1 - 0.3 * t) + PAL["grime"][2] * (0.3 * t)),
                    )
            if w >= 3 and h >= 3:
                if dy == 0 or dx == 0:
                    c = shade(base, 14 + rng.randint(-2, 2))
                elif dy == h - 1 or dx == w - 1:
                    c = shade(base, -18 + rng.randint(-2, 2))
            px[x + dx, y + dy] = (*c, 255)

    # Corner rivets on panels large enough
    if rivets and w >= 8 and h >= 8:
        offsets = [(2, 2), (w - 3, 2), (2, h - 3), (w - 3, h - 3)]
        for rx, ry in offsets:
            px[x + rx, y + ry] = (*PAL["rivet_sh"], 255)
            if rx + 1 < w - 1 and ry + 1 < h - 1 and w >= 12 and h >= 12:
                px[x + rx, y + ry] = (*PAL["rivet_hi"], 255)
                px[x + rx + 1, y + ry + 1] = (*PAL["rivet_sh"], 255)


def _draw_seam_rect(px, x: int, y: int, w: int, h: int) -> None:
    for dx in range(w):
        px[x + dx, y] = (*PAL["seam"], 255)
        px[x + dx, y + h - 1] = (*PAL["seam"], 255)
    for dy in range(h):
        px[x, y + dy] = (*PAL["seam"], 255)
        px[x + w - 1, y + dy] = (*PAL["seam"], 255)


def paint_face(img: Image.Image, x: int, y: int, w: int, h: int, style: str, base_mat: str, seed: str) -> None:
    px = img.load()
    rng = _rng_for(seed)
    base = PAL.get(base_mat, PAL["armor_base"])

    # Default fill with subtle vanilla pixel grain
    _draw_panel_bevel(px, x, y, w, h, base, rng, noise=4, rivets=(w >= 14 and h >= 14))

    if style in ("armor_bay_front", "armor_bay_mid", "armor_bay_rear", "hull_flank"):
        # Subdivide large armor wall into authentic Imperial durasteel plates + seams + recessed ribs
        _draw_panel_bevel(px, x, y, w, h, base, rng, noise=4, rivets=False, grime_bottom=True)
        cols = max(1, round(w / 24))
        rows = max(1, round(h / 20))
        cw = w / cols
        rh = h / rows
        for r in range(rows):
            for c in range(cols):
                px0 = x + int(round(c * cw))
                py0 = y + int(round(r * rh))
                px1 = x + int(round((c + 1) * cw))
                py1 = y + int(round((r + 1) * rh))
                pw, ph = px1 - px0, py1 - py0
                if pw >= 4 and ph >= 4:
                    p_tone = shade(base, rng.randint(-7, 7))
                    _draw_panel_bevel(px, px0, py0, pw, ph, p_tone, rng, noise=3, rivets=(pw >= 12 and ph >= 12))
                    _draw_seam_rect(px, px0, py0, pw, ph)
        # Signature horizontal seam & maintenance access door on mid troop bay
        if style == "armor_bay_mid" and w >= 40 and h >= 28:
            hy = y + h // 2 - 1
            for dx in range(2, w - 2):
                px[x + dx, hy] = (*PAL["seam"], 255)
                px[x + dx, hy + 1] = (*PAL["armor_light"], 255)
            # Subtle muted stripe badge near upper front corner
            for dy in range(4, min(10, h - 4)):
                for dx in range(5, min(14, w - 5)):
                    if (dx + dy) % 3 != 0:
                        px[x + dx, y + dy] = (*shade(PAL["stripe"], rng.randint(-4, 4)), 255)
        # Subtle recessed vertical grille slits on rear reactor bay
        if style == "armor_bay_rear" and w >= 24 and h >= 24:
            gx0, gy0 = x + w // 2 - 8, y + h // 3
            gw, gh = min(16, w - 6), min(18, h // 2)
            for dy in range(gh):
                for dx in range(gw):
                    col = PAL["joint_dark"] if dy % 3 == 1 else PAL["armor_dark"]
                    px[gx0 + dx, gy0 + dy] = (*col, 255)
            _draw_seam_rect(px, gx0, gy0, gw, gh)

    elif style == "drive_belt":
        _draw_panel_bevel(px, x, y, w, h, PAL["armor_dark"], rng, noise=5, rivets=False, grime_bottom=True)
        step = max(12, w // 10)
        for sx in range(step, w - 4, step):
            for dy in range(h):
                px[x + sx, y + dy] = (*PAL["seam"], 255)
                if sx + 1 < w:
                    px[x + sx + 1, y + dy] = (*PAL["armor_mid"], 255)
        if h >= 12:
            for dx in range(w):
                px[x + dx, y + h // 2] = (*PAL["seam"], 255)

    elif style == "roof_armor":
        _draw_panel_bevel(px, x, y, w, h, base, rng, noise=3, rivets=False)
        cols = max(1, round(w / 22))
        rows = max(1, round(h / 26))
        for r in range(rows):
            for c in range(cols):
                px0 = x + int(round(c * w / cols))
                py0 = y + int(round(r * h / rows))
                px1 = x + int(round((c + 1) * w / cols))
                py1 = y + int(round((r + 1) * h / rows))
                pw, ph = px1 - px0, py1 - py0
                if pw >= 4 and ph >= 4:
                    _draw_panel_bevel(px, px0, py0, pw, ph, shade(base, rng.randint(-6, 6)), rng, noise=2, rivets=(pw >= 12 and ph >= 12))
                    _draw_seam_rect(px, px0, py0, pw, ph)

    elif style == "roof_spine":
        _draw_panel_bevel(px, x, y, w, h, PAL["armor_mid"], rng, noise=3, rivets=True)
        if h >= 20:
            for ry in range(10, h - 6, 18):
                for dx in range(2, w - 2):
                    px[x + dx, y + ry] = (*PAL["seam"], 255)
                    px[x + dx, y + ry + 1] = (*PAL["steel"], 255)

    elif style == "roof_hatch":
        _draw_panel_bevel(px, x, y, w, h, PAL["armor_mid"], rng, noise=3, rivets=True)
        if w >= 8 and h >= 8:
            mx, my = max(2, w // 6), max(2, h // 6)
            _draw_panel_bevel(px, x + mx, y + my, w - 2 * mx, h - 2 * my, PAL["armor_light"], rng, noise=2, rivets=False)
            _draw_seam_rect(px, x + mx, y + my, w - 2 * mx, h - 2 * my)
            # Central hatch wheel / latch
            cx, cy = x + w // 2, y + h // 2
            px[cx, cy] = (*PAL["joint_dark"], 255)
            if w >= 12 and h >= 12:
                for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    px[cx + ox, cy + oy] = (*PAL["steel"], 255)

    elif style == "belly_hatch":
        _draw_panel_bevel(px, x, y, w, h, PAL["armor_dark"], rng, noise=4, rivets=True)
        if w >= 16 and h >= 16:
            # Double sliding drop-hatch doors
            _draw_panel_bevel(px, x + 3, y + 3, w - 6, h - 6, PAL["armor_mid"], rng, noise=3, rivets=False)
            _draw_seam_rect(px, x + 3, y + 3, w - 6, h - 6)
            mid_x = x + w // 2
            for dy in range(3, h - 3):
                px[mid_x - 1, y + dy] = (*PAL["joint_deep"], 255)
                px[mid_x, y + dy] = (*PAL["joint_dark"], 255)
            # Subtle warning stripe bands near door edges
            for dy in range(4, h - 4):
                if (dy // 3) % 2 == 0:
                    px[x + 4, y + dy] = (*PAL["stripe"], 255)
                    px[x + w - 5, y + dy] = (*PAL["stripe"], 255)

    elif style == "belly_hull":
        _draw_panel_bevel(px, x, y, w, h, PAL["armor_belly"], rng, noise=5, rivets=True)
        if w >= 18 and h >= 18:
            for sx in range(16, w - 6, 20):
                for dy in range(h):
                    px[x + sx, y + dy] = (*PAL["seam"], 255)

    elif style in ("vent_horiz", "side_vents", "rear_vents"):
        _draw_panel_bevel(px, x, y, w, h, PAL["joint_base"], rng, noise=3, rivets=False)
        for dy in range(1, h - 1):
            for dx in range(1, w - 1):
                mod = dy % 3
                if mod == 0:
                    c = shade(PAL["joint_deep"], rng.randint(-2, 2))
                elif mod == 1:
                    c = shade(PAL["joint_dark"], rng.randint(-3, 3))
                else:
                    c = shade(PAL["steel"], rng.randint(-3, 3))
                px[x + dx, y + dy] = (*c, 255)
        if w >= 12:
            for sx in range(10, w - 4, 12):
                for dy in range(h):
                    px[x + sx, y + dy] = (*PAL["armor_dark"], 255)

    elif style == "rear_hatch":
        _draw_panel_bevel(px, x, y, w, h, PAL["armor_mid"], rng, noise=4, rivets=True)
        if w >= 24 and h >= 24:
            # Central tall armored boarding ramp door
            rx0, ry0 = x + w // 4, y + 8
            rw, rh = w // 2, h - 12
            _draw_panel_bevel(px, rx0, ry0, rw, rh, PAL["armor_dark"], rng, noise=3, rivets=True)
            _draw_seam_rect(px, rx0, ry0, rw, rh)
            for dy in range(ry0 + 6, ry0 + rh - 4, 8):
                for dx in range(rx0 + 2, rx0 + rw - 2):
                    px[dx, dy] = (*PAL["seam"], 255)

    elif style in ("front_bulkhead", "rear_bulkhead", "armor_glacis", "front_brow"):
        _draw_panel_bevel(px, x, y, w, h, base, rng, noise=4, rivets=True)
        if w >= 18 and h >= 18:
            mid_x = x + w // 2
            for dy in range(h):
                px[mid_x, y + dy] = (*PAL["seam"], 255)
            for dy in range(h // 3, h, max(12, h // 3)):
                for dx in range(w):
                    px[x + dx, y + dy] = (*PAL["seam"], 255)

    elif style == "armor_strip":
        _draw_panel_bevel(px, x, y, w, h, base, rng, noise=3, rivets=False)
        for sx in range(8, w - 2, 12):
            for dy in range(h):
                px[x + sx, y + dy] = (*PAL["seam"], 255)
            if h >= 4:
                px[x + max(0, sx - 2), y + h // 2] = (*PAL["rivet_sh"], 255)

    elif style == "joint_drum":
        # Concentric circular gear/bearing hub pixel art on flat cube side faces!
        _draw_panel_bevel(px, x, y, w, h, PAL["joint_base"], rng, noise=4, rivets=False)
        cx = x + (w - 1) / 2.0
        cy = y + (h - 1) / 2.0
        max_r = min(w, h) / 2.0
        for dy in range(h):
            for dx in range(w):
                dist = math.hypot((x + dx) - cx, (y + dy) - cy) / max(1.0, max_r)
                if dist > 0.96:
                    c = PAL["seam"]
                elif dist > 0.80:
                    # Outer armored rim with subtle bolt ticks
                    ang = math.atan2((y + dy) - cy, (x + dx) - cx)
                    spoke = abs(math.sin(ang * 4.0)) < 0.22
                    c = shade(PAL["joint_dark"], -4) if spoke else shade(PAL["armor_mid"], rng.randint(-4, 4))
                elif dist > 0.68:
                    c = PAL["joint_deep"]
                elif dist > 0.42:
                    c = shade(PAL["steel"], rng.randint(-5, 5))
                elif dist > 0.28:
                    c = PAL["seam"]
                else:
                    c = shade(PAL["armor_light"], rng.randint(-3, 3))
                px[x + dx, y + dy] = (*c, 255)

    elif style == "joint_trim":
        _draw_panel_bevel(px, x, y, w, h, PAL["joint_base"], rng, noise=3, rivets=(w >= 8 and h >= 8))

    elif style == "joint_dark":
        _draw_panel_bevel(px, x, y, w, h, PAL["joint_dark"], rng, noise=3, rivets=False)

    elif style == "neck_bellows":
        # Deep accordion ribbing along the neck tube
        for dy in range(h):
            for dx in range(w):
                rib = (dx if w >= h else dy) % 6
                if rib in (0, 1):
                    c = PAL["joint_deep"]
                elif rib == 2:
                    c = PAL["joint_dark"]
                elif rib in (3, 4):
                    c = shade(PAL["joint_base"], rng.randint(-4, 4))
                else:
                    c = PAL["steel"]
                px[x + dx, y + dy] = (*c, 255)

    elif style == "hydraulic":
        # Gleaming chrome piston rod with dark grease collars
        horiz = w > h
        length = w if horiz else h
        for dy in range(h):
            for dx in range(w):
                pos = dx if horiz else dy
                cross = dy if horiz else dx
                c_span = h if horiz else w
                # Metallic specular highlight strip down the center of the cylinder
                ratio = abs((cross + 0.5) / max(1, c_span) - 0.35)
                if pos in (0, length - 1) or (length >= 12 and (pos % 10 in (0, 1))):
                    c = PAL["joint_dark"]
                elif ratio < 0.18:
                    c = PAL["chrome"]
                elif ratio < 0.42:
                    c = shade(PAL["steel"], 12)
                else:
                    c = shade(PAL["joint_base"], -6)
                px[x + dx, y + dy] = (*shade(c, rng.randint(-2, 2)), 255)

    elif style in ("leg_armor", "leg_plate", "leg_shin", "leg_rear"):
        _draw_panel_bevel(px, x, y, w, h, base, rng, noise=4, rivets=True, grime_bottom=True)
        if h >= 24:
            step = max(16, h // 4)
            for sy in range(step, h - 6, step):
                for dx in range(1, w - 1):
                    px[x + dx, y + sy] = (*PAL["seam"], 255)
                    if sy + 1 < h - 1:
                        px[x + dx, y + sy + 1] = (*PAL["armor_light"], 255)
        if style == "leg_shin" and w >= 8 and h >= 20:
            cx = x + w // 2
            for dy in range(3, h - 3):
                px[cx, y + dy] = (*PAL["seam"], 255)
                if w >= 12:
                    px[cx - 1, y + dy] = (*PAL["armor_light"], 255)
        if style == "leg_rear" and w >= 8 and h >= 16:
            # Recessed dark hydraulic trough down back of leg
            for dy in range(4, h - 4):
                for dx in range(2, w - 2):
                    if dy % 4 == 0:
                        px[x + dx, y + dy] = (*PAL["joint_dark"], 255)
                    else:
                        px[x + dx, y + dy] = (*shade(PAL["joint_base"], rng.randint(-4, 4)), 255)

    elif style in ("foot_top", "foot_side", "foot_toe"):
        _draw_panel_bevel(px, x, y, w, h, base, rng, noise=5, rivets=(w >= 10 and h >= 10), grime_bottom=True)
        if style == "foot_top" and w >= 16 and h >= 16:
            # Radial armored seam cross lines from ankle socket
            cx, cy = x + w // 2, y + h // 2
            for dx in range(2, w - 2):
                px[x + dx, cy] = (*PAL["seam"], 255)
            for dy in range(2, h - 2):
                px[cx, y + dy] = (*PAL["seam"], 255)
            _draw_seam_rect(px, x + 5, y + 5, w - 10, h - 10)
        if style == "foot_side" and w >= 12:
            for sx in range(8, w - 4, 10):
                for dy in range(h):
                    px[x + sx, y + dy] = (*PAL["seam"], 255)

    elif style == "foot_sole":
        # Heavy treaded underside of footpad
        for dy in range(h):
            for dx in range(w):
                if (dx % 4 == 0) or (dy % 4 == 0):
                    c = PAL["soot"]
                else:
                    c = shade(PAL["grime"], rng.randint(-8, 6))
                px[x + dx, y + dy] = (*c, 255)

    elif style == "head_face":
        _draw_panel_bevel(px, x, y, w, h, PAL["armor_base"], rng, noise=4, rivets=True)
        if w >= 20 and h >= 20:
            _draw_seam_rect(px, x + 4, y + 4, w - 8, h - 8)

    elif style == "head_snout":
        _draw_panel_bevel(px, x, y, w, h, PAL["armor_base"], rng, noise=3, rivets=True)
        if w >= 16 and h >= 18:
            # Lower armored snout vent grill underneath the visor
            vx0, vy0 = x + w // 2 - 7, y + h - 14
            vw, vh = 14, 9
            for dy in range(vh):
                for dx in range(vw):
                    px[vx0 + dx, vy0 + dy] = (*(PAL["joint_deep"] if dy % 2 == 0 else PAL["steel"]), 255)
            _draw_seam_rect(px, vx0, vy0, vw, vh)

    elif style == "head_cheek":
        _draw_panel_bevel(px, x, y, w, h, PAL["armor_base"], rng, noise=4, rivets=True)
        if w >= 20 and h >= 20:
            # Classic cheek panel seam diagonal-step look
            for dy in range(h):
                if dy == h // 2:
                    for dx in range(2, w - 2):
                        px[x + dx, y + dy] = (*PAL["seam"], 255)
            # Side armor access hatch
            _draw_panel_bevel(px, x + 8, y + 8, max(8, w // 4), max(8, h // 3), PAL["armor_light"], rng, noise=2, rivets=False)
            _draw_seam_rect(px, x + 8, y + 8, max(8, w // 4), max(8, h // 3))

    elif style == "cockpit_visor":
        # Glowing Imperial Red Cockpit Visor (crisp dark bezel, armored mullions, hot red glow!)
        for dy in range(h):
            for dx in range(w):
                if dy == 0 or dy == h - 1 or dx == 0 or dx == w - 1:
                    c = PAL["visor_bezel"]
                elif dy in (1, h - 2) or dx in (1, w - 2):
                    c = PAL["visor_dark"]
                else:
                    # Horizontal glowing core with subtle vertical window mullion struts
                    norm_y = abs((dy + 0.5) / h - 0.5) * 2.0
                    norm_x = abs((dx + 0.5) / w - 0.5) * 2.0
                    if norm_y < 0.25 and norm_x < 0.85:
                        c = PAL["visor_core"] if (dx + dy) % 3 != 0 else PAL["visor_bright"]
                    elif norm_y < 0.55:
                        c = PAL["visor_bright"]
                    else:
                        c = PAL["visor_mid"]
                    # Armored cockpit window vertical mullions (classic AT-AT bridge framing)
                    if dx in (w // 4, (3 * w) // 4) or dx == w // 2:
                        if 1 < dy < h - 2:
                            c = PAL["visor_bezel"] if (dx == w // 2) else shade(PAL["visor_dark"], -65)
                px[x + dx, y + dy] = (*c, 255)

    elif style == "side_visor":
        for dy in range(h):
            for dx in range(w):
                if dy == 0 or dy == h - 1 or dx == 0 or dx == w - 1:
                    c = PAL["visor_bezel"]
                elif dy == h // 2:
                    c = PAL["visor_bright"]
                else:
                    c = PAL["visor_dark"]
                px[x + dx, y + dy] = (*c, 255)

    elif style == "visor_bezel":
        _draw_panel_bevel(px, x, y, w, h, PAL["visor_bezel"], rng, noise=2, rivets=False)

    elif style == "sensor_eye":
        _draw_panel_bevel(px, x, y, w, h, PAL["joint_dark"], rng, noise=2, rivets=False)
        if w >= 4 and h >= 3:
            cx, cy = x + w // 2, y + h // 2
            px[cx, cy] = (*PAL["amber_lit"], 255)
            if cx - 1 >= x:
                px[cx - 1, cy] = (*PAL["amber_dim"], 255)

    elif style == "cannon_breech":
        _draw_panel_bevel(px, x, y, w, h, PAL["joint_base"], rng, noise=4, rivets=True)
        for sx in range(4, w - 2, 5):
            for dy in range(1, h - 1):
                px[x + sx, y + dy] = (*PAL["joint_deep"], 255)

    elif style == "cannon_sleeve":
        for dy in range(h):
            for dx in range(w):
                pos = dx if w >= h else dy
                c = PAL["joint_deep"] if pos % 3 == 0 else (PAL["chrome"] if pos % 3 == 1 else PAL["steel"])
                px[x + dx, y + dy] = (*c, 255)

    elif style == "cannon_barrel":
        for dy in range(h):
            for dx in range(w):
                c = PAL["steel"] if (dy == 0 or (h == 3 and dy == 1)) else PAL["joint_dark"]
                if (dx % 6 == 0):
                    c = PAL["joint_deep"]
                px[x + dx, y + dy] = (*c, 255)

    elif style == "cannon_muzzle":
        for dy in range(h):
            for dx in range(w):
                edge = dy == 0 or dy == h - 1 or dx == 0 or dx == w - 1
                px[x + dx, y + dy] = (*(PAL["steel"] if edge else PAL["joint_deep"]), 255)


def generate_texture(builder: ATATBuilder, out_path: Path) -> None:
    img = Image.new("RGBA", (TEX_W, TEX_H), (0, 0, 0, 0))
    for bname in builder.bone_order:
        bone = builder.bones[bname]
        for idx, cube in enumerate(bone.cubes):
            for face in FACE_DIRS:
                u, v, w, h = cube.face_uvs[face]
                style = cube.styles.get(face, cube.material)
                seed = f"{bname}_{idx}_{cube.label}_{face}"
                paint_face(img, u, v, w, h, style, cube.material, seed)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG")


# ---------------------------------------------------------------------------
# Pack Icon Generator (Crisp 64x64 Vanilla Pixel-Art AT-AT Silhouette)
# ---------------------------------------------------------------------------
def generate_pack_icon(out_path: Path, accent: Tuple[int, int, int]) -> None:
    size = 64
    img = Image.new("RGBA", (size, size), (22, 26, 32, 255))
    d = ImageDraw.Draw(img)

    # Atmospheric Hoth-twilight snowy horizon backdrop
    for y in range(size):
        if y < 44:
            t = y / 44.0
            col = (clamp(36 + 38 * t), clamp(46 + 44 * t), clamp(64 + 48 * t), 255)
        else:
            t = (y - 44) / 20.0
            col = (clamp(176 - 24 * t), clamp(188 - 22 * t), clamp(204 - 20 * t), 255)
        d.line([(0, y), (size - 1, y)], fill=col)

    # Subtle outer frame
    d.rectangle([0, 0, size - 1, size - 1], outline=accent, width=2)

    # Iconic AT-AT silhouette facing left
    armor = (138, 143, 148, 255)
    light = (170, 174, 178, 255)
    dark = (84, 89, 95, 255)
    joint = (52, 56, 62, 255)

    # Back legs
    for lx in (28, 44):
        d.rectangle([lx, 28, lx + 4, 52], fill=dark)
        d.rectangle([lx - 1, 38, lx + 5, 42], fill=joint)
        d.rectangle([lx - 2, 51, lx + 6, 54], fill=joint)
    # Front legs
    for lx in (24, 48):
        d.rectangle([lx, 28, lx + 4, 53], fill=armor)
        d.rectangle([lx - 1, 39, lx + 5, 43], fill=joint)
        d.rectangle([lx - 2, 52, lx + 6, 55], fill=dark)
    # Main armored body
    d.rectangle([23, 13, 53, 27], fill=armor)
    d.rectangle([26, 10, 50, 13], fill=light)
    d.rectangle([25, 26, 51, 30], fill=dark)
    d.rectangle([28, 16, 48, 24], outline=joint, width=1)
    # Neck
    d.rectangle([17, 19, 23, 24], fill=joint)
    # Head
    d.rectangle([8, 15, 18, 25], fill=armor)
    d.rectangle([9, 13, 17, 15], fill=light)
    # Glowing red cockpit visor
    d.rectangle([8, 18, 11, 20], fill=(245, 42, 36, 255))
    d.point((9, 19), fill=(255, 180, 148, 255))
    # Chin cannon
    d.rectangle([4, 24, 12, 26], fill=joint)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG")


# ---------------------------------------------------------------------------
# Export Bedrock 1.12.0 .geo.json
# ---------------------------------------------------------------------------
def _fmt_num(v: float) -> int | float:
    return int(round(v)) if abs(v - round(v)) < 1e-6 else round(v, 3)


def export_geo_json(builder: ATATBuilder, out_path: Path) -> dict:
    bones_out = []
    min_x = min_y = min_z = float("inf")
    max_x = max_y = max_z = float("-inf")
    total_cubes = 0

    for bname in builder.bone_order:
        bone = builder.bones[bname]
        bobj: dict = {"name": bone.name}
        if bone.parent is not None:
            bobj["parent"] = bone.parent
        bobj["pivot"] = [_fmt_num(c) for c in bone.pivot]
        if bone.rotation is not None:
            bobj["rotation"] = [_fmt_num(c) for c in bone.rotation]
        if bone.cubes:
            cubes_out = []
            for cube in bone.cubes:
                ox, oy, oz = cube.origin
                dx, dy, dz = cube.size
                min_x = min(min_x, ox)
                min_y = min(min_y, oy)
                min_z = min(min_z, oz)
                max_x = max(max_x, ox + dx)
                max_y = max(max_y, oy + dy)
                max_z = max(max_z, oz + dz)
                total_cubes += 1

                uv_map = {}
                for face in FACE_DIRS:
                    u, v, w, h = cube.face_uvs[face]
                    uv_map[face] = {"uv": [u, v], "uv_size": [w, h]}

                cobj: dict = {
                    "origin": [_fmt_num(ox), _fmt_num(oy), _fmt_num(oz)],
                    "size": [_fmt_num(dx), _fmt_num(dy), _fmt_num(dz)],
                    "uv": uv_map,
                }
                if cube.pivot is not None:
                    cobj["pivot"] = [_fmt_num(c) for c in cube.pivot]
                if cube.rotation is not None:
                    cobj["rotation"] = [_fmt_num(c) for c in cube.rotation]
                if cube.inflate:
                    cobj["inflate"] = _fmt_num(cube.inflate)
                cubes_out.append(cobj)
            bobj["cubes"] = cubes_out
        bones_out.append(bobj)

    w_span = max_x - min_x
    h_span = max_y - min_y
    l_span = max_z - min_z

    geo = {
        "format_version": "1.12.0",
        "minecraft:geometry": [
            {
                "description": {
                    "identifier": GEO_IDENTIFIER,
                    "texture_width": TEX_W,
                    "texture_height": TEX_H,
                    "visible_bounds_width": 12,
                    "visible_bounds_height": 26,
                    "visible_bounds_offset": [0, 12, 0],
                },
                "bones": bones_out,
            }
        ],
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(geo, indent=2) + "\n", encoding="utf-8")

    # Strict self-checks
    assert abs(w_span - TARGET_WIDTH) <= 1.0, f"Width {w_span} != {TARGET_WIDTH}"
    assert abs(h_span - TARGET_HEIGHT) <= 1.0, f"Height {h_span} != {TARGET_HEIGHT}"
    assert abs(l_span - TARGET_LENGTH) <= 1.0, f"Length {l_span} != {TARGET_LENGTH}"
    assert abs(min_y) < 1e-6, f"Footpads must rest at Y=0, got min_y={min_y}"
    assert abs(min_x + max_x) < 1e-6, f"Model not symmetric in X: [{min_x}, {max_x}]"

    print(f"[GEO] Wrote {out_path.relative_to(ROOT_DIR)}")
    print(f"      Bones : {len(bones_out)} | Cubes: {total_cubes}")
    print(f"      Bounds: X=[{min_x}, {max_x}] ({w_span:.1f}u / {w_span/BLOCK_UNITS:.2f} blk)")
    print(f"              Y=[{min_y}, {max_y}] ({h_span:.1f}u / {h_span/BLOCK_UNITS:.2f} blk)")
    print(f"              Z=[{min_z}, {max_z}] ({l_span:.1f}u / {l_span/BLOCK_UNITS:.2f} blk)")
    return geo


def validate_hierarchy(builder: ATATBuilder) -> None:
    expected_parents = {
        "root": None,
        "body": "root",
        "neck": "body",
        "head": "neck",
        "chin_cannon_l": "head",
        "chin_cannon_r": "head",
        "cheek_blaster_l": "head",
        "cheek_blaster_r": "head",
    }
    for s in ("fl", "fr", "bl", "br"):
        expected_parents[f"leg_{s}"] = "body"
        expected_parents[f"hip_{s}"] = f"leg_{s}"
        expected_parents[f"upper_leg_{s}"] = f"hip_{s}"
        expected_parents[f"knee_{s}"] = f"upper_leg_{s}"
        expected_parents[f"lower_leg_{s}"] = f"knee_{s}"
        expected_parents[f"ankle_{s}"] = f"lower_leg_{s}"
        expected_parents[f"footpad_{s}"] = f"ankle_{s}"

    for bone_name, exp_parent in expected_parents.items():
        if bone_name not in builder.bones:
            raise AssertionError(f"Missing required bone: {bone_name}")
        actual_parent = builder.bones[bone_name].parent
        if actual_parent != exp_parent:
            raise AssertionError(f"Bone '{bone_name}' parent mismatch: {actual_parent} != {exp_parent}")
    print(f"[HIERARCHY] Verified all {len(expected_parents)} bones and parent links.")


def generate_hitbox_geo_json(out_path: Path) -> None:
    geo = {
        "format_version": "1.12.0",
        "minecraft:geometry": [
            {
                "description": {
                    "identifier": "geometry.atat.hitbox_invisible",
                    "texture_width": 16,
                    "texture_height": 16,
                    "visible_bounds_width": 1,
                    "visible_bounds_height": 1,
                    "visible_bounds_offset": [0, 0, 0],
                },
                "bones": [
                    {
                        "name": "root",
                        "pivot": [0, 0, 0],
                    }
                ],
            }
        ],
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(geo, indent=2) + "\n", encoding="utf-8")
    print(f"[GEO] Wrote {out_path.relative_to(ROOT_DIR)} (invisible hitbox geometry)")


def generate_laser_assets(geo_path: Path, tex_path: Path) -> None:
    """Procedurally generate glowing red plasma bolt geometries (heavy & light) and emissive texture."""
    # 32x32 emissive plasma texture:
    #   [0..16, 0..16]  -> bright incandescent crimson/orange outer plasma
    #   [16..32, 0..16] -> white-hot plasma core
    img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    px = img.load()
    for y in range(16):
        for x in range(16):
            edge = (x in (0, 15) or y in (0, 15))
            mid = (x in (1, 14) or y in (1, 14))
            if edge:
                px[x, y] = (190, 18, 18, 255)
            elif mid:
                px[x, y] = (242, 42, 32, 255)
            else:
                px[x, y] = (255, 86, 56, 255)
    for y in range(16):
        for x in range(16, 32):
            lx = x - 16
            edge = (lx in (0, 15) or y in (0, 15))
            if edge:
                px[x, y] = (255, 130, 96, 255)
            else:
                px[x, y] = (255, 244, 232, 255)

    tex_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(tex_path, "PNG")

    outer_uv = {f: {"uv": [0, 0], "uv_size": [16, 16]} for f in FACE_DIRS}
    core_uv = {f: {"uv": [16, 0], "uv_size": [16, 16]} for f in FACE_DIRS}

    geo = {
        "format_version": "1.12.0",
        "minecraft:geometry": [
            {
                "description": {
                    "identifier": "geometry.atat.heavy_laser",
                    "texture_width": 32,
                    "texture_height": 32,
                    "visible_bounds_width": 4,
                    "visible_bounds_height": 2,
                    "visible_bounds_offset": [0, 0.25, 0],
                },
                "bones": [
                    {
                        "name": "bolt",
                        "pivot": [0, 4, 0],
                        "cubes": [
                            # Bright white-hot plasma core (long along Z)
                            {"origin": [-1.5, 2.5, -18], "size": [3, 3, 36], "uv": core_uv},
                            # Outer red plasma halo (slightly shorter & wider)
                            {"origin": [-2.8, 1.2, -16], "size": [5.6, 5.6, 32], "uv": outer_uv},
                        ],
                    }
                ],
            },
            {
                "description": {
                    "identifier": "geometry.atat.light_laser",
                    "texture_width": 32,
                    "texture_height": 32,
                    "visible_bounds_width": 3,
                    "visible_bounds_height": 2,
                    "visible_bounds_offset": [0, 0.25, 0],
                },
                "bones": [
                    {
                        "name": "bolt",
                        "pivot": [0, 3, 0],
                        "cubes": [
                            {"origin": [-0.9, 2.1, -11], "size": [1.8, 1.8, 22], "uv": core_uv},
                            {"origin": [-1.7, 1.3, -9.5], "size": [3.4, 3.4, 19], "uv": outer_uv},
                        ],
                    }
                ],
            },
        ],
    }
    geo_path.parent.mkdir(parents=True, exist_ok=True)
    geo_path.write_text(json.dumps(geo, indent=2) + "\n", encoding="utf-8")
    print(f"[GEO] Wrote {geo_path.relative_to(ROOT_DIR)} (heavy_laser + light_laser)")
    print(f"[TEX] Wrote {tex_path.relative_to(ROOT_DIR)}")


def generate_snowtrooper_assets(geo_path: Path, tex_path: Path) -> None:
    """Procedurally generate vanilla-styled Imperial Snowtrooper geometry + non-overlapping 128x128 texture."""
    st = ATATBuilder()
    st.add_bone("root", None, (0, 0, 0))
    st.add_bone("body", "root", (0, 24, 0))
    st.add_bone("head", "body", (0, 24, 0))
    st.add_bone("right_arm", "body", (-5, 22, 0))
    st.add_bone("left_arm", "body", (5, 22, 0))
    st.add_bone("right_leg", "root", (-2, 12, 0))
    st.add_bone("left_leg", "root", (2, 12, 0))

    # Head: insulated Snowtrooper helmet dome + hanging faceplate shroud & dark slit goggles
    st.add_cube("head", (-4, 24, -4), (8, 8, 8), "snow_white", {"north": "st_face", "up": "st_armor", "south": "st_cloth", "east": "st_cloth", "west": "st_cloth"}, label="head_main")
    st.add_cube("head", (-4.5, 29.5, -4.5), (9, 3, 9), "snow_armor", {"north": "st_brow", "up": "st_armor", "south": "st_armor", "east": "st_armor", "west": "st_armor"}, label="helmet_dome")
    # Hanging chin/neck thermal cowl
    st.add_cube("head", (-3.5, 22.5, -4.4), (7, 3, 2), "snow_cloth", {"north": "st_shroud"}, label="face_shroud")

    # Torso: white Imperial chestplate + survival backpack + kama coat tail
    st.add_cube("body", (-4, 12, -2), (8, 12, 4), "snow_cloth", {"north": "st_chest", "south": "st_armor", "east": "st_cloth", "west": "st_cloth"}, label="torso")
    st.add_cube("body", (-4.3, 17, -2.5), (8.6, 6.5, 5), "snow_armor", {"north": "st_chestplate", "south": "st_armor"}, label="chest_armor")
    st.add_cube("body", (-3, 15, 2), (6, 8, 3), "snow_pack", {"south": "st_backpack", "up": "st_armor", "east": "st_pack", "west": "st_pack"}, label="backpack")
    # Cold-weather kama / trench skirt hanging over upper thighs
    st.add_cube("body", (-4.2, 7.5, -2.2), (8.4, 5, 4.4), "snow_cloth", {"north": "st_shroud", "south": "st_shroud", "east": "st_cloth", "west": "st_cloth"}, label="kama_coat")

    # Arms (white thermal sleeves + shoulder pauldrons + dark insulated gloves)
    st.add_cube("right_arm", (-8, 12, -2), (4, 12, 4), "snow_cloth", {"north": "st_sleeve", "south": "st_sleeve", "west": "st_sleeve", "down": "st_glove"}, label="arm_r")
    st.add_cube("right_arm", (-8.4, 20.5, -2.3), (4.6, 3.5, 4.6), "snow_armor", {"west": "st_armor", "up": "st_armor"}, label="pauldron_r")
    st.add_cube("left_arm", (4, 12, -2), (4, 12, 4), "snow_cloth", {"north": "st_sleeve", "south": "st_sleeve", "east": "st_sleeve", "down": "st_glove"}, label="arm_l")
    st.add_cube("left_arm", (3.8, 20.5, -2.3), (4.6, 3.5, 4.6), "snow_armor", {"east": "st_armor", "up": "st_armor"}, label="pauldron_l")

    # E-11 Blaster Rifle mounted in right hand (pointing forward -Z when arm raises)
    st.add_cube("right_arm", (-7, 12.5, -8.5), (2, 2.5, 8.5), "blaster_dark", {"north": "cannon_muzzle", "east": "st_blaster", "west": "st_blaster", "up": "st_blaster"}, label="e11_receiver")
    st.add_cube("right_arm", (-6.5, 13.2, -11.5), (1, 1.2, 3), "blaster_dark", {"north": "cannon_muzzle"}, label="e11_barrel")
    st.add_cube("right_arm", (-6.5, 15.0, -6.5), (1, 1.2, 3.5), "blaster_steel", {}, label="e11_scope")

    # Legs (insulated trousers + dark gray/black snow boots)
    st.add_cube("right_leg", (-4, 0, -2), (4, 12, 4), "snow_cloth", {"north": "st_leg", "south": "st_leg", "west": "st_leg", "down": "st_glove"}, label="leg_r")
    st.add_cube("left_leg", (0, 0, -2), (4, 12, 4), "snow_cloth", {"north": "st_leg", "south": "st_leg", "east": "st_leg", "down": "st_glove"}, label="leg_l")

    st_w, st_h = 128, 128
    util = pack_uvs(st, st_w, st_h, pad=1)

    # Paint Snowtrooper vanilla pixel-art texture
    st_pal = {
        "snow_white": (228, 232, 236),
        "snow_armor": (236, 240, 244),
        "snow_cloth": (204, 210, 216),
        "snow_pack": (182, 188, 194),
        "blaster_dark": (36, 39, 44),
        "blaster_steel": (78, 84, 92),
    }
    img = Image.new("RGBA", (st_w, st_h), (0, 0, 0, 0))
    px = img.load()

    for bname in st.bone_order:
        for idx, cube in enumerate(st.bones[bname].cubes):
            for face in FACE_DIRS:
                u, v, w, h = cube.face_uvs[face]
                style = cube.styles.get(face, cube.material)
                rng = _rng_for(f"st_{bname}_{idx}_{cube.label}_{face}")
                base = st_pal.get(cube.material, (220, 224, 228))
                _draw_panel_bevel(px, u, v, w, h, base, rng, noise=4, rivets=False)

                if style == "st_face" and w >= 8 and h >= 8:
                    # Iconic Snowtrooper dark horizontal goggle visor + nose bridge + vent slits
                    for dx in range(1, w - 1):
                        px[u + dx, v + 2] = (24, 26, 30, 255)
                        px[u + dx, v + 3] = (32, 36, 42, 255)
                    # Center nose bridge divider
                    px[u + w // 2, v + 3] = (224, 228, 232, 255)
                    # Subtle breather slits
                    px[u + 2, v + 5] = (92, 96, 102, 255)
                    px[u + w - 3, v + 5] = (92, 96, 102, 255)
                elif style == "st_chestplate" and w >= 8 and h >= 6:
                    # Chest control panel with tiny Imperial red/blue status pips
                    px[u + w // 2 - 1, v + 2] = (64, 68, 74, 255)
                    px[u + w // 2, v + 2] = (64, 68, 74, 255)
                    px[u + w // 2 - 1, v + 3] = (210, 42, 38, 255)
                    px[u + w // 2, v + 3] = (62, 132, 212, 255)
                elif style == "st_backpack" and w >= 6 and h >= 6:
                    for dy in range(1, h - 1):
                        if dy % 2 == 0:
                            for dx in range(1, w - 1):
                                px[u + dx, v + dy] = (118, 124, 130, 255)
                elif style == "st_leg" and h >= 10:
                    # Lower 4px dark winter boot + knee pad seam
                    for dy in range(h - 4, h):
                        for dx in range(w):
                            px[u + dx, v + dy] = (*shade((54, 58, 64), rng.randint(-4, 4)), 255)
                    for dx in range(w):
                        px[u + dx, v + h // 2] = (146, 152, 158, 255)
                elif style == "st_sleeve" and h >= 10:
                    # Lower 3px dark insulated glove
                    for dy in range(h - 3, h):
                        for dx in range(w):
                            px[u + dx, v + dy] = (*shade((48, 52, 58), rng.randint(-4, 4)), 255)
                elif style == "st_glove":
                    for dy in range(h):
                        for dx in range(w):
                            px[u + dx, v + dy] = (46, 50, 56, 255)
                elif style == "st_blaster":
                    for dy in range(h):
                        for dx in range(w):
                            col = (68, 74, 82) if (dx % 3 == 0 and dy == 0) else (34, 37, 42)
                            px[u + dx, v + dy] = (*col, 255)

    tex_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(tex_path, "PNG")

    bones_out = []
    for bname in st.bone_order:
        bone = st.bones[bname]
        bobj: dict = {"name": bone.name, "pivot": [_fmt_num(c) for c in bone.pivot]}
        if bone.parent is not None:
            bobj["parent"] = bone.parent
        if bone.cubes:
            bobj["cubes"] = [
                {
                    "origin": [_fmt_num(c) for c in cube.origin],
                    "size": [_fmt_num(c) for c in cube.size],
                    "uv": {f: {"uv": [cube.face_uvs[f][0], cube.face_uvs[f][1]], "uv_size": [cube.face_uvs[f][2], cube.face_uvs[f][3]]} for f in FACE_DIRS},
                }
                for cube in bone.cubes
            ]
        bones_out.append(bobj)

    geo = {
        "format_version": "1.12.0",
        "minecraft:geometry": [
            {
                "description": {
                    "identifier": "geometry.atat.snowtrooper",
                    "texture_width": st_w,
                    "texture_height": st_h,
                    "visible_bounds_width": 2,
                    "visible_bounds_height": 3,
                    "visible_bounds_offset": [0, 1.0, 0],
                },
                "bones": bones_out,
            }
        ],
    }
    geo_path.parent.mkdir(parents=True, exist_ok=True)
    geo_path.write_text(json.dumps(geo, indent=2) + "\n", encoding="utf-8")
    print(f"[GEO] Wrote {geo_path.relative_to(ROOT_DIR)} (Snowtrooper, {len(bones_out)} bones, UV {util:.1f}%)")
    print(f"[TEX] Wrote {tex_path.relative_to(ROOT_DIR)}")


def generate_tow_cable_icon(out_path: Path) -> None:
    """Generate a crisp 16x16 vanilla pixel-art Harpoon Tow Cable icon."""
    img = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    px = img.load()

    dark = (42, 46, 52, 255)
    steel = (118, 126, 136, 255)
    light = (190, 198, 206, 255)
    cable = (152, 158, 166, 255)
    cable_sh = (82, 88, 96, 255)
    accent = (228, 66, 48, 255)
    accent_hi = (255, 134, 96, 255)

    # Coiled metallic tow-cable loop (bottom-left to center)
    loop_pts = [
        (3, 12), (4, 13), (5, 13), (6, 13), (7, 12), (8, 11),
        (8, 10), (7, 9), (6, 9), (5, 9), (4, 10), (3, 11),
        (2, 10), (2, 9), (3, 8), (4, 7), (5, 7), (6, 7),
        (7, 8), (8, 8), (9, 7), (10, 6),
    ]
    for x, y in loop_pts:
        px[x, y] = cable if (x + y) % 2 == 0 else cable_sh
    # Highlight glints on cable coil
    for x, y in ((4, 12), (6, 10), (4, 8), (9, 7)):
        px[x, y] = light

    # Magnetic harpoon grapple head (top-right diagonal)
    harpoon_body = [(10, 5), (11, 4), (12, 3), (13, 2)]
    for x, y in harpoon_body:
        px[x, y] = light
    # Barbed prongs
    for x, y in ((9, 4), (10, 3), (11, 2), (12, 4), (13, 3), (13, 4), (12, 5), (11, 6)):
        px[x, y] = steel
    for x, y in ((8, 3), (14, 1), (14, 2), (13, 1), (12, 6)):
        px[x, y] = dark
    # Red magnetic lock beacon on grapple collar
    px[10, 5] = accent
    px[11, 5] = accent_hi

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG")
    print(f"[ICO] Wrote {out_path.relative_to(ROOT_DIR)} (16x16 tow cable icon)")


def generate_damage_decal_assets(geo_path: Path, tex_path: Path) -> None:
    """
    Generate vanilla pixel-art 3-variant damage decal sheet (96x32) and flat thin quad
    geometry (damage_decal.geo.json) sitting 0.04 blocks (0.64 geo units) proud of surface.
      Tile 0 (x= 0..31): Ricochet Scratch (diagonal metallic silver/dark gouge mark)
      Tile 1 (x=32..63): Laser Scorch (charred black/orange plasma burn)
      Tile 2 (x=64..95): Blast Dent / Breach Hole (jagged dark hole + exposed gray/red wiring)
    """
    sheet_w, sheet_h = 96, 32
    img = Image.new("RGBA", (sheet_w, sheet_h), (0, 0, 0, 0))
    px = img.load()

    # Helper to safely plot pixel inside a 32x32 tile
    def put(tile_idx: int, x: int, y: int, rgba: tuple[int, int, int, int]) -> None:
        if 0 <= x < 32 and 0 <= y < 32:
            # Keep pixel (0, 0) guaranteed transparent for culled edge faces
            if tile_idx == 0 and x == 0 and y == 0:
                return
            px[tile_idx * 32 + x, y] = rgba

    # --- TILE 0: Ricochet Scratch (diagonal metallic silver/dark gouge) ---
    rng0 = _rng_for("decal_ricochet_scratch")
    # Main deep diagonal gouge + secondary parallel graze
    for t in range(4, 28):
        x = t
        y = 30 - t + (1 if t in (11, 12, 18, 19) else 0)
        # Dark recessed metallic groove center
        put(0, x, y, (34, 38, 44, 255))
        put(0, x, y + 1, (54, 60, 68, 255))
        # Bright scraped silver burrs on both lips of the gouge
        if 5 <= t <= 26:
            put(0, x, y - 1, (218, 224, 232, 255) if t % 2 == 0 else (184, 192, 202, 255))
        if 7 <= t <= 25:
            put(0, x + 1, y + 1, (168, 176, 186, 255))
            if t % 3 == 0:
                put(0, x - 1, y - 1, (238, 242, 248, 255))
    # Secondary grazing ricochet streak slightly offset
    for t in range(9, 23):
        x = t + 3
        y = 32 - t
        put(0, x, y, (46, 50, 58, 255))
        put(0, x, y - 1, (196, 204, 214, 255))
    # Tiny metallic flake impact point near center
    for dx, dy in ((-1, 0), (0, -1), (1, 0), (0, 1)):
        if rng0.random() < 0.75:
            put(0, 15 + dx, 15 + dy, (242, 246, 252, 255))
    put(0, 15, 15, (28, 30, 36, 255))

    # --- TILE 1: Laser Scorch (charred black/orange plasma burn) ---
    rng1 = _rng_for("decal_laser_scorch")
    cx, cy = 15.5, 15.5
    for y in range(2, 30):
        for x in range(2, 30):
            dx = x - cx
            dy = y - cy
            ang = math.atan2(dy, dx)
            # Jagged star-like scorch boundary
            wobble = 1.6 * math.sin(ang * 5.0 + 0.7) + 1.1 * math.cos(ang * 3.0 - 0.4)
            dist = math.hypot(dx, dy) + wobble * 0.55 + rng1.uniform(-0.85, 0.85)
            if dist > 11.8:
                continue
            if dist < 2.8:
                # White-orange hot plasma center ember
                col = (255, 186, 72, 255) if dist < 1.5 else (238, 92, 28, 255)
            elif dist < 5.0:
                # Glowing burnt orange-red scorch ring
                col = (198, 62, 22, 255) if rng1.random() < 0.55 else (138, 38, 18, 255)
            elif dist < 8.4:
                # Deep carbonized black soot
                v = rng1.randint(20, 34)
                col = (v + 4, v, v, 255)
            else:
                # Outer smoky charcoal splatter (dithered pixel-art edge)
                if rng1.random() < (11.8 - dist) / 3.6:
                    v = rng1.randint(36, 56)
                    col = (v + 6, v + 2, v, 255)
                else:
                    continue
            put(1, x, y, col)

    # --- TILE 2: Blast Dent / Breach Hole (jagged hole + exposed gray/red wiring) ---
    rng2 = _rng_for("decal_blast_breach")
    for y in range(1, 31):
        for x in range(1, 31):
            dx = x - cx
            dy = y - cy
            ang = math.atan2(dy, dx)
            jagged = 2.4 * math.sin(ang * 6.0 + 0.5) + 1.5 * math.cos(ang * 4.0 - 1.1)
            dist = math.hypot(dx, dy) + jagged * 0.6 + rng2.uniform(-0.6, 0.6)
            if dist > 13.6:
                continue
            if dist < 7.8:
                # Deep dark breached armor cavity
                v = rng2.randint(14, 22)
                put(2, x, y, (v, v + 1, v + 4, 255))
            elif dist < 10.2:
                # Torn, bent durasteel crater rim (bright upper-left catchlight, dark lower-right lip)
                if dx + dy < 0:
                    v = rng2.randint(156, 186)
                else:
                    v = rng2.randint(68, 92)
                put(2, x, y, (v, v + 3, v + 6, 255))
            else:
                # Outer blast soot & shrapnel pitting around the breach
                if rng2.random() < (13.6 - dist) / 3.4:
                    v = rng2.randint(28, 46)
                    put(2, x, y, (v, v + 1, v + 3, 255))

    # Exposed horizontal/vertical internal structural gray steel ribs inside cavity
    for x in range(9, 23):
        if x % 2 == 0:
            put(2, x, 13, (108, 114, 124, 255))
            put(2, x, 19, (92, 98, 108, 255))
    for y in range(10, 22):
        put(2, 12, y, (84, 90, 98, 255))
        put(2, 19, y, (76, 82, 90, 255))

    # Severed internal red power conduit & copper wiring sparking inside the breach
    red_wire = [(10, 16), (11, 16), (12, 17), (13, 17), (14, 16), (15, 15), (16, 15), (17, 16), (18, 17), (19, 17), (20, 16)]
    for idx, (wx, wy) in enumerate(red_wire):
        put(2, wx, wy, (240, 56, 40, 255) if idx % 2 == 0 else (188, 34, 28, 255))
    copper_wire = [(11, 12), (12, 13), (13, 14), (14, 14), (15, 13), (16, 12), (17, 12), (18, 13)]
    for wx, wy in copper_wire:
        put(2, wx, wy, (206, 132, 62, 255))
    # Bright exposed spark/wire tip highlight
    put(2, 15, 16, (255, 222, 118, 255))
    put(2, 16, 14, (255, 164, 72, 255))

    tex_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(tex_path, "PNG")

    # Build flat thin quad geometry sitting 0.04 blocks (0.64 units) proud along -Z normal.
    # All non-front faces map to transparent pixel (0,0) so entity_alphatest culls them cleanly.
    clear_uv = {"uv": [0, 0], "uv_size": [1, 1]}

    def make_decal_bone(name: str, tile_idx: int, size_u: float) -> dict:
        half = size_u / 2.0
        uv_map = {f: clear_uv for f in FACE_DIRS}
        uv_map["north"] = {"uv": [tile_idx * 32, 0], "uv_size": [32, 32]}
        return {
            "name": name,
            "parent": "decal_spin",
            "pivot": [0, 0, 0],
            "cubes": [
                {
                    "origin": [_fmt_num(-half), _fmt_num(-half), -0.68],
                    "size": [_fmt_num(size_u), _fmt_num(size_u), 0.08],
                    "uv": uv_map,
                }
            ],
        }

    geo = {
        "format_version": "1.12.0",
        "minecraft:geometry": [
            {
                "description": {
                    "identifier": "geometry.atat.damage_decal",
                    "texture_width": sheet_w,
                    "texture_height": sheet_h,
                    "visible_bounds_width": 3,
                    "visible_bounds_height": 3,
                    "visible_bounds_offset": [0, 0, 0],
                },
                "bones": [
                    {"name": "decal_root", "pivot": [0, 0, 0]},
                    {"name": "decal_spin", "parent": "decal_root", "pivot": [0, 0, 0]},
                    make_decal_bone("decal_scratch", 0, 18.4),  # 1.15 blocks
                    make_decal_bone("decal_scorch", 1, 21.6),   # 1.35 blocks
                    make_decal_bone("decal_breach", 2, 29.6),   # 1.85 blocks
                ],
            }
        ],
    }
    geo_path.parent.mkdir(parents=True, exist_ok=True)
    geo_path.write_text(json.dumps(geo, indent=2) + "\n", encoding="utf-8")
    print(f"[GEO] Wrote {geo_path.relative_to(ROOT_DIR)} (damage_decal 3-variant proud quad)")
    print(f"[TEX] Wrote {tex_path.relative_to(ROOT_DIR)} ({sheet_w}x{sheet_h})")


def generate_trooper_bolt_assets(geo_path: Path, tex_path: Path) -> None:
    """Generate elongated glowing red Star Wars E-11 blaster bolt geometry + emissive texture."""
    img = Image.new("RGBA", (32, 16), (0, 0, 0, 0))
    px = img.load()

    # Left 16x16 (0..15): Bright glowing crimson-red outer plasma halo
    for y in range(16):
        for x in range(16):
            edge = x in (0, 15) or y in (0, 15)
            near_edge = x in (1, 14) or y in (1, 14)
            if edge:
                px[x, y] = (232, 22, 18, 175)
            elif near_edge:
                px[x, y] = (255, 52, 34, 220)
            else:
                px[x, y] = (255, 86, 52, 240)

    # Right 16x16 (16..31): Searing white-hot inner plasma core
    for y in range(16):
        for x in range(16, 32):
            lx = x - 16
            edge = lx in (0, 15) or y in (0, 15)
            if edge:
                px[x, y] = (255, 148, 112, 255)
            else:
                px[x, y] = (255, 250, 242, 255)

    tex_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(tex_path, "PNG")

    outer_uv = {f: {"uv": [0, 0], "uv_size": [16, 16]} for f in FACE_DIRS}
    core_uv = {f: {"uv": [16, 0], "uv_size": [16, 16]} for f in FACE_DIRS}

    geo = {
        "format_version": "1.12.0",
        "minecraft:geometry": [
            {
                "description": {
                    "identifier": "geometry.atat.trooper_bolt",
                    "texture_width": 32,
                    "texture_height": 16,
                    "visible_bounds_width": 3,
                    "visible_bounds_height": 2,
                    "visible_bounds_offset": [0, 0.1, 0],
                },
                "bones": [
                    {
                        "name": "bolt",
                        "pivot": [0, 1.5, 0],
                        "cubes": [
                            # Thin elongated white-hot core along Z (~1.2 blocks long)
                            {"origin": [-0.45, 1.05, -9.5], "size": [0.9, 0.9, 19.0], "uv": core_uv},
                            # Bright glowing red outer plasma sheath
                            {"origin": [-0.95, 0.55, -8.5], "size": [1.9, 1.9, 17.0], "uv": outer_uv},
                        ],
                    }
                ],
            }
        ],
    }
    geo_path.parent.mkdir(parents=True, exist_ok=True)
    geo_path.write_text(json.dumps(geo, indent=2) + "\n", encoding="utf-8")
    print(f"[GEO] Wrote {geo_path.relative_to(ROOT_DIR)} (E-11 trooper_bolt)")
    print(f"[TEX] Wrote {tex_path.relative_to(ROOT_DIR)} (32x16 emissive bolt)")


def main() -> None:
    builder = build_atat_geometry()
    validate_hierarchy(builder)
    util = pack_uvs(builder, TEX_W, TEX_H, UV_PAD)
    print(f"[UV]  Packed {TEX_W}x{TEX_H} atlas cleanly with 0 overlaps ({util:.1f}% texel utilization).")

    export_geo_json(builder, RP_MODEL_PATH)
    generate_hitbox_geo_json(ROOT_DIR / "resource_pack" / "models" / "entity" / "atat_hitbox.geo.json")
    generate_laser_assets(
        ROOT_DIR / "resource_pack" / "models" / "entity" / "atat_laser.geo.json",
        ROOT_DIR / "resource_pack" / "textures" / "entity" / "atat_laser.png",
    )
    generate_damage_decal_assets(
        ROOT_DIR / "resource_pack" / "models" / "entity" / "damage_decal.geo.json",
        ROOT_DIR / "resource_pack" / "textures" / "entity" / "damage_decal.png",
    )
    generate_trooper_bolt_assets(
        ROOT_DIR / "resource_pack" / "models" / "entity" / "trooper_bolt.geo.json",
        ROOT_DIR / "resource_pack" / "textures" / "entity" / "trooper_bolt.png",
    )
    generate_snowtrooper_assets(
        ROOT_DIR / "resource_pack" / "models" / "entity" / "snowtrooper.geo.json",
        ROOT_DIR / "resource_pack" / "textures" / "entity" / "snowtrooper.png",
    )
    generate_tow_cable_icon(ROOT_DIR / "resource_pack" / "textures" / "items" / "tow_cable.png")
    generate_texture(builder, RP_TEX_PATH)
    print(f"[TEX] Wrote {RP_TEX_PATH.relative_to(ROOT_DIR)}")

    # Generate distinct subtle-accented pack icons for BP (red Imperial accent) and RP (steel blue accent)
    generate_pack_icon(BP_ICON_PATH, (196, 46, 42, 255))
    generate_pack_icon(RP_ICON_PATH, (116, 152, 184, 255))
    print(f"[ICO] Wrote {BP_ICON_PATH.relative_to(ROOT_DIR)} and {RP_ICON_PATH.relative_to(ROOT_DIR)}")


if __name__ == "__main__":
    main()

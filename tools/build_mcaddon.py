#!/usr/bin/env python3
"""
Validate and package the Imperial AT-AT Walker add-on into dist/Imperial_ATAT_v1.mcaddon.

Performs:
  1. Strict JSON parsing on all files in behavior_pack/ and resource_pack/.
  2. JavaScript syntax verification on behavior_pack/scripts/*.js via `node --check`.
  3. Cross-reference validation (manifests, UUID links, geometry, texture, animations,
     animation controllers, render controllers, and bone names).
  4. Packaging of behavior_pack/ and resource_pack/ into dist/Imperial_ATAT_v1.mcaddon
     and ZIP integrity verification.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict

ROOT_DIR = Path(__file__).resolve().parent.parent
BP_DIR = ROOT_DIR / "behavior_pack"
RP_DIR = ROOT_DIR / "resource_pack"
DIST_DIR = ROOT_DIR / "dist"
OUTPUT_PATH = DIST_DIR / "Imperial_ATAT_v1.mcaddon"

IGNORED_NAMES = {".DS_Store", "Thumbs.db", "__pycache__", ".gitkeep"}


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise RuntimeError(f"Invalid JSON in {path.relative_to(ROOT_DIR)}: {exc}") from exc


def validate_uuid(val: str, label: str) -> None:
    try:
        uuid.UUID(val)
    except Exception as exc:
        raise RuntimeError(f"Invalid UUID for {label}: {val!r}") from exc


def validate_all_json(pack_dir: Path) -> Dict[Path, Any]:
    parsed: Dict[Path, Any] = {}
    for p in sorted(pack_dir.rglob("*.json")):
        parsed[p] = load_json(p)
    return parsed


def validate_scripts(bp_dir: Path) -> int:
    js_files = sorted(bp_dir.rglob("*.js"))
    if not js_files:
        return 0
    node = shutil.which("node")
    if not node:
        print("[WARN] `node` not found; skipping JS syntax check.")
        return 0
    for js in js_files:
        # Check ESM syntax cleanly using Node's input-type=module flag on stdin/file
        res = subprocess.run(
            [node, "--input-type=module", "--check"],
            stdin=js.open("rb"),
            capture_output=True,
            text=False,
        )
        if res.returncode != 0:
            err = res.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"JS syntax error in {js.relative_to(ROOT_DIR)}:\n{err}")
    return len(js_files)


def validate_cross_references(bp_json: Dict[Path, Any], rp_json: Dict[Path, Any]) -> None:
    bp_manifest = bp_json[BP_DIR / "manifest.json"]
    rp_manifest = rp_json[RP_DIR / "manifest.json"]

    for name, mf in (("BP", bp_manifest), ("RP", rp_manifest)):
        if mf.get("format_version") != 2:
            raise RuntimeError(f"{name} manifest format_version must be 2")
        if mf["header"].get("min_engine_version") != [1, 26, 0]:
            raise RuntimeError(f"{name} min_engine_version must be [1, 26, 0]")
        validate_uuid(mf["header"]["uuid"], f"{name}.header.uuid")
        for idx, mod in enumerate(mf.get("modules", [])):
            validate_uuid(mod["uuid"], f"{name}.modules[{idx}].uuid")

    # Verify BP <-> RP UUID dependencies
    bp_uuid = bp_manifest["header"]["uuid"]
    rp_uuid = rp_manifest["header"]["uuid"]
    bp_dep_uuids = {d["uuid"] for d in bp_manifest.get("dependencies", []) if "uuid" in d}
    rp_dep_uuids = {d["uuid"] for d in rp_manifest.get("dependencies", []) if "uuid" in d}
    if rp_uuid not in bp_dep_uuids:
        raise RuntimeError("BP manifest is missing dependency on RP header UUID")
    if bp_uuid not in rp_dep_uuids:
        raise RuntimeError("RP manifest is missing dependency on BP header UUID")

    # Verify @minecraft/server 2.5.0 dependency
    server_deps = [
        d for d in bp_manifest.get("dependencies", [])
        if d.get("module_name") == "@minecraft/server"
    ]
    if not server_deps or server_deps[0].get("version") != "2.5.0":
        raise RuntimeError("BP manifest must depend on @minecraft/server version 2.5.0")

    # Verify script entry exists
    for mod in bp_manifest.get("modules", []):
        if mod.get("type") == "script":
            entry = BP_DIR / mod["entry"]
            if not entry.is_file():
                raise RuntimeError(f"Script entry missing: {entry.relative_to(ROOT_DIR)}")

    # Collect all geometries & bones across resource_pack/models/entity/*.geo.json
    geo_bones: Dict[str, set[str]] = {}
    for geo_path in sorted((RP_DIR / "models" / "entity").glob("*.geo.json")):
        geo_doc = rp_json[geo_path]
        if geo_doc.get("format_version") != "1.12.0":
            raise RuntimeError(f"Geometry {geo_path.name} format_version must be '1.12.0'")
        for geo_entry in geo_doc.get("minecraft:geometry", []):
            gid = geo_entry["description"]["identifier"]
            geo_bones[gid] = {b["name"] for b in geo_entry.get("bones", [])}

    # Collect all animations, animation controllers, and render controllers
    anim_doc: Dict[str, Any] = {}
    for p in sorted((RP_DIR / "animations").glob("*.json")):
        anim_doc.update(rp_json[p].get("animations", {}))

    ac_doc: Dict[str, Any] = {}
    for p in sorted((RP_DIR / "animation_controllers").glob("*.json")):
        ac_doc.update(rp_json[p].get("animation_controllers", {}))

    rc_doc: Dict[str, Any] = {}
    for p in sorted((RP_DIR / "render_controllers").glob("*.json")):
        rc_doc.update(rp_json[p].get("render_controllers", {}))

    # Collect all BP entities and RP client entities
    bp_entities: Dict[str, Dict[str, Any]] = {}
    for p in sorted((BP_DIR / "entities").glob("*.json")):
        desc = bp_json[p]["minecraft:entity"]["description"]
        bp_entities[desc["identifier"]] = desc

    rp_entities: Dict[str, Dict[str, Any]] = {}
    for p in sorted((RP_DIR / "entity").glob("*.json")):
        desc = rp_json[p]["minecraft:client_entity"]["description"]
        rp_entities[desc["identifier"]] = desc

    if set(bp_entities.keys()) != set(rp_entities.keys()):
        raise RuntimeError(
            f"BP/RP entity set mismatch: BP={sorted(bp_entities)} vs RP={sorted(rp_entities)}"
        )

    for ident, rp_desc in rp_entities.items():
        # Verify geometry references
        ent_bones: set[str] = set()
        for gkey, gid in rp_desc.get("geometry", {}).items():
            if gid not in geo_bones:
                raise RuntimeError(f"Client entity '{ident}' geometry.{gkey} references unknown '{gid}'")
            ent_bones |= geo_bones[gid]

        # Verify texture PNGs
        for tkey, trel in rp_desc.get("textures", {}).items():
            tex_path = RP_DIR / f"{trel}.png"
            if not tex_path.is_file():
                raise RuntimeError(f"Missing texture for '{ident}' ({tkey}): {tex_path.relative_to(ROOT_DIR)}")

        # Verify animations & referenced bones
        for anim_key, anim_id in rp_desc.get("animations", {}).items():
            if anim_id.startswith("animation."):
                if anim_id not in anim_doc:
                    raise RuntimeError(f"Animation '{anim_id}' ({anim_key}) not found for '{ident}'")
                for bone in anim_doc[anim_id].get("bones", {}):
                    if bone not in ent_bones:
                        raise RuntimeError(f"Animation '{anim_id}' references unknown bone '{bone}'")
            elif anim_id.startswith("controller.animation."):
                if anim_id not in ac_doc:
                    raise RuntimeError(f"Animation controller '{anim_id}' not found for '{ident}'")

        # Verify render controllers
        for rc_entry in rp_desc.get("render_controllers", []):
            rc_id = rc_entry if isinstance(rc_entry, str) else next(iter(rc_entry.keys()))
            if rc_id not in rc_doc:
                raise RuntimeError(f"Render controller '{rc_id}' not found for '{ident}'")

    # Verify sound_definitions.json audio files exist (.ogg or .wav)
    sd_path = RP_DIR / "sounds" / "sound_definitions.json"
    if sd_path.is_file():
        sd_doc = rp_json[sd_path].get("sound_definitions", {})
        for s_id, s_cfg in sd_doc.items():
            for entry in s_cfg.get("sounds", []):
                sname = entry if isinstance(entry, str) else entry["name"]
                if not ((RP_DIR / f"{sname}.ogg").is_file() or (RP_DIR / f"{sname}.wav").is_file()):
                    raise RuntimeError(f"Missing audio file for sound '{s_id}': {sname}.ogg/.wav")

    # Verify item_texture.json icon files exist
    it_path = RP_DIR / "textures" / "item_texture.json"
    if it_path.is_file():
        it_doc = rp_json[it_path].get("texture_data", {})
        for key, entry in it_doc.items():
            trel = entry["textures"] if isinstance(entry["textures"], str) else entry["textures"][0]
            if not (RP_DIR / f"{trel}.png").is_file():
                raise RuntimeError(f"Missing item texture for '{key}': {trel}.png")

    # Verify pack icons exist
    for pack in (BP_DIR, RP_DIR):
        if not (pack / "pack_icon.png").is_file():
            raise RuntimeError(f"Missing pack_icon.png in {pack.name}/")


def build_zip(out_path: Path) -> int:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()

    file_count = 0
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for pack_dir in (BP_DIR, RP_DIR):
            for item in sorted(pack_dir.rglob("*")):
                if item.is_dir():
                    continue
                if any(part in IGNORED_NAMES for part in item.parts):
                    continue
                arcname = item.relative_to(ROOT_DIR).as_posix()
                zf.write(item, arcname)
                file_count += 1

    # Integrity verification
    with zipfile.ZipFile(out_path, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"ZIP integrity check failed on entry: {bad}")

    return file_count


def main() -> None:
    bp_json = validate_all_json(BP_DIR)
    rp_json = validate_all_json(RP_DIR)
    print(f"[JSON] Validated {len(bp_json)} BP + {len(rp_json)} RP JSON files.")

    js_count = validate_scripts(BP_DIR)
    print(f"[JS]   Syntax-checked {js_count} JavaScript module(s) cleanly.")

    validate_cross_references(bp_json, rp_json)
    print("[LINK] Verified manifests, UUIDs, entity ID, geometry, texture, bones, animations & controllers.")

    count = build_zip(OUTPUT_PATH)
    size_kb = OUTPUT_PATH.stat().st_size / 1024.0
    print(f"[PACK] Built {OUTPUT_PATH.relative_to(ROOT_DIR)} ({count} files, {size_kb:.1f} KiB) — ZIP OK.")


if __name__ == "__main__":
    main()

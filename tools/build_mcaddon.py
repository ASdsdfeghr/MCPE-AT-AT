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

    # Verify BP entity <-> RP client entity identifier match
    bp_entity = bp_json[BP_DIR / "entities" / "at_at.json"]["minecraft:entity"]["description"]
    rp_entity = rp_json[RP_DIR / "entity" / "at_at.entity.json"]["minecraft:client_entity"]["description"]
    if bp_entity["identifier"] != rp_entity["identifier"]:
        raise RuntimeError(
            f"Identifier mismatch: BP={bp_entity['identifier']} vs RP={rp_entity['identifier']}"
        )

    # Verify geometry exists & collect bone names
    geo_doc = rp_json[RP_DIR / "models" / "entity" / "at_at.geo.json"]
    if geo_doc.get("format_version") != "1.12.0":
        raise RuntimeError("Geometry format_version must be '1.12.0'")
    geo_entry = geo_doc["minecraft:geometry"][0]
    geo_id = geo_entry["description"]["identifier"]
    if rp_entity["geometry"]["default"] != geo_id:
        raise RuntimeError(f"Client entity geometry mismatch: {rp_entity['geometry']['default']} != {geo_id}")
    bone_names = {b["name"] for b in geo_entry["bones"]}

    # Verify texture PNG exists
    tex_rel = rp_entity["textures"]["default"] + ".png"
    tex_path = RP_DIR / tex_rel
    if not tex_path.is_file():
        raise RuntimeError(f"Missing entity texture: {tex_path.relative_to(ROOT_DIR)}")

    # Verify pack icons exist
    for pack in (BP_DIR, RP_DIR):
        if not (pack / "pack_icon.png").is_file():
            raise RuntimeError(f"Missing pack_icon.png in {pack.name}/")

    # Verify animations & referenced bones exist
    anim_doc = rp_json[RP_DIR / "animations" / "at_at.animation.json"]["animations"]
    for anim_key, anim_id in rp_entity["animations"].items():
        if anim_id.startswith("animation."):
            if anim_id not in anim_doc:
                raise RuntimeError(f"Animation '{anim_id}' ({anim_key}) not found in at_at.animation.json")
            for bone in anim_doc[anim_id].get("bones", {}):
                if bone not in bone_names:
                    raise RuntimeError(f"Animation '{anim_id}' references unknown bone '{bone}'")

    # Verify animation controller exists
    ac_doc = rp_json[RP_DIR / "animation_controllers" / "at_at.animation_controllers.json"]["animation_controllers"]
    for anim_key, anim_id in rp_entity["animations"].items():
        if anim_id.startswith("controller.animation."):
            if anim_id not in ac_doc:
                raise RuntimeError(f"Animation controller '{anim_id}' not found")

    # Verify render controller exists
    rc_doc = rp_json[RP_DIR / "render_controllers" / "at_at.render_controllers.json"]["render_controllers"]
    for rc_id in rp_entity["render_controllers"]:
        if rc_id not in rc_doc:
            raise RuntimeError(f"Render controller '{rc_id}' not found")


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

#!/usr/bin/env python3
"""
Validate and package the Imperial AT-AT Walker add-on into:
  - dist/Imperial_ATAT_v1.mcaddon  (behavior_pack/ and resource_pack/ at archive root)
  - dist/ATAT_BP.mcpack            (BP manifest.json at archive root)
  - dist/ATAT_RP.mcpack            (RP manifest.json at archive root)

Performs:
  1. Strict UTF-8 (no BOM) JSON parsing on all files in behavior_pack/ and resource_pack/.
  2. JavaScript syntax verification on behavior_pack/scripts/*.js via `node --check`.
  3. Strict manifest audit (format_version == 2, distinct valid UUIDv4 strings across all
     headers and modules, valid min_engine_version, exact BP <-> RP dependency UUID & version
     match, @minecraft/server 2.5.0 dependency).
  4. Cross-reference validation (entities, geometries, textures, bones, animations,
     animation controllers, render controllers, sound_definitions, and item_texture).
  5. POSIX-normalized ZIP_DEFLATED packaging and ZIP integrity verification.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
BP_DIR = ROOT_DIR / "behavior_pack"
RP_DIR = ROOT_DIR / "resource_pack"
DIST_DIR = ROOT_DIR / "dist"

OUTPUT_MCADDON = DIST_DIR / "Imperial_ATAT_v1.mcaddon"
OUTPUT_BP_MCPACK = DIST_DIR / "ATAT_BP.mcpack"
OUTPUT_RP_MCPACK = DIST_DIR / "ATAT_RP.mcpack"

IGNORED_NAMES = {".DS_Store", "Thumbs.db", "__pycache__", ".gitkeep"}


def normalize_arcname(rel_path: Path | str) -> str:
    """Normalize archive entry name to clean POSIX forward-slash relative path."""
    arcname = str(rel_path).replace("\\", "/")
    while arcname.startswith("./"):
        arcname = arcname[2:]
    if not arcname or arcname.startswith("/") or ".." in arcname.split("/"):
        raise RuntimeError(f"Unsafe archive entry path: {arcname!r}")
    return arcname


def load_json(path: Path) -> Any:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raise RuntimeError(f"UTF-8 BOM detected in {path.relative_to(ROOT_DIR)} (MCPE requires BOM-free UTF-8)")
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise RuntimeError(f"Invalid JSON in {path.relative_to(ROOT_DIR)}: {exc}") from exc


def validate_uuidv4(val: Any, label: str, seen: Dict[str, str]) -> str:
    if not isinstance(val, str):
        raise RuntimeError(f"UUID for {label} must be a string, got {val!r}")
    try:
        parsed = uuid.UUID(val)
    except Exception as exc:
        raise RuntimeError(f"Invalid UUID syntax for {label}: {val!r}") from exc
    if parsed.version != 4:
        raise RuntimeError(f"UUID for {label} must be UUIDv4 (got version {parsed.version}): {val!r}")
    canonical = str(parsed).lower()
    if canonical in seen:
        raise RuntimeError(f"Duplicate UUID {canonical!r} reused by {label} and {seen[canonical]}")
    seen[canonical] = label
    return canonical


def validate_version_array(val: Any, label: str) -> List[int]:
    if (
        not isinstance(val, list)
        or len(val) != 3
        or not all(isinstance(n, int) and not isinstance(n, bool) and n >= 0 for n in val)
    ):
        raise RuntimeError(f"Invalid version array for {label}: {val!r} (expected [major, minor, patch])")
    return val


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


def validate_manifests(bp_manifest: Dict[str, Any], rp_manifest: Dict[str, Any]) -> None:
    seen_uuids: Dict[str, str] = {}

    for name, mf in (("BP", bp_manifest), ("RP", rp_manifest)):
        if mf.get("format_version") != 2:
            raise RuntimeError(f"{name} manifest format_version must be 2, got {mf.get('format_version')!r}")
        header = mf.get("header")
        if not isinstance(header, dict):
            raise RuntimeError(f"{name} manifest missing 'header' object")

        validate_uuidv4(header.get("uuid"), f"{name}.header.uuid", seen_uuids)
        validate_version_array(header.get("version"), f"{name}.header.version")
        min_eng = validate_version_array(header.get("min_engine_version"), f"{name}.header.min_engine_version")
        if min_eng[0] < 1:
            raise RuntimeError(f"{name}.header.min_engine_version looks invalid: {min_eng}")

        modules = mf.get("modules")
        if not isinstance(modules, list) or not modules:
            raise RuntimeError(f"{name} manifest must declare at least one module")
        for idx, mod in enumerate(modules):
            mtype = mod.get("type", "unknown")
            validate_uuidv4(mod.get("uuid"), f"{name}.modules[{idx}({mtype})].uuid", seen_uuids)
            validate_version_array(mod.get("version"), f"{name}.modules[{idx}({mtype})].version")

    bp_uuid = bp_manifest["header"]["uuid"].lower()
    bp_ver = bp_manifest["header"]["version"]
    rp_uuid = rp_manifest["header"]["uuid"].lower()
    rp_ver = rp_manifest["header"]["version"]

    # Exact BP -> RP dependency match (UUID and version)
    bp_rp_deps = [d for d in bp_manifest.get("dependencies", []) if "uuid" in d and d["uuid"].lower() == rp_uuid]
    if not bp_rp_deps:
        raise RuntimeError(f"BP manifest is missing dependency on RP header UUID {rp_uuid}")
    if bp_rp_deps[0].get("version") != rp_ver:
        raise RuntimeError(
            f"BP->RP dependency version mismatch: BP expects {bp_rp_deps[0].get('version')}, RP header is {rp_ver}"
        )

    # Exact RP -> BP dependency match (UUID and version)
    rp_bp_deps = [d for d in rp_manifest.get("dependencies", []) if "uuid" in d and d["uuid"].lower() == bp_uuid]
    if not rp_bp_deps:
        raise RuntimeError(f"RP manifest is missing dependency on BP header UUID {bp_uuid}")
    if rp_bp_deps[0].get("version") != bp_ver:
        raise RuntimeError(
            f"RP->BP dependency version mismatch: RP expects {rp_bp_deps[0].get('version')}, BP header is {bp_ver}"
        )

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

    print(f"[UUID] Verified {len(seen_uuids)} distinct valid UUIDv4 strings:")
    for u, label in seen_uuids.items():
        print(f"       {label:30s} = {u}")
    print(f"[DEPS] Exact BP<->RP match verified: version={bp_ver}, min_engine_version={bp_manifest['header']['min_engine_version']}")


def validate_cross_references(bp_json: Dict[Path, Any], rp_json: Dict[Path, Any]) -> None:
    validate_manifests(bp_json[BP_DIR / "manifest.json"], rp_json[RP_DIR / "manifest.json"])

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

    # Validate BP entity property definitions (type, range, default)
    bp_prop_defs: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for ident, bp_desc in bp_entities.items():
        props = bp_desc.get("properties", {})
        if len(props) > 32:
            raise RuntimeError(f"Entity '{ident}' exceeds Bedrock 32-property limit ({len(props)})")
        bp_prop_defs[ident] = props
        for pname, pcfg in props.items():
            ptype = pcfg.get("type")
            pdef = pcfg.get("default")
            if ptype in ("float", "int"):
                prange = pcfg.get("range")
                if not isinstance(prange, list) or len(prange) != 2 or prange[0] >= prange[1]:
                    raise RuntimeError(f"Entity '{ident}' property '{pname}' has invalid range: {prange!r}")
                if not (prange[0] <= pdef <= prange[1]):
                    raise RuntimeError(
                        f"Entity '{ident}' property '{pname}' default {pdef!r} outside range {prange!r}"
                    )
            elif ptype == "bool":
                if not isinstance(pdef, bool):
                    raise RuntimeError(f"Entity '{ident}' bool property '{pname}' has non-bool default {pdef!r}")

    prop_ref_re = re.compile(r"\b(?:q|query)\.property\(\s*'([^']+)'\s*\)")
    math_arity = {
        "sin": 1, "cos": 1, "tan": 1, "asin": 1, "acos": 1, "atan": 1, "abs": 1, "sqrt": 1,
        "floor": 1, "ceil": 1, "round": 1, "min": 2, "max": 2, "atan2": 2, "pow": 2, "mod": 2,
        "clamp": 3, "lerp": 3,
    }

    def check_molang(expr: str, ctx: str, allowed_props: Dict[str, Dict[str, Any]]) -> None:
        # Balanced parentheses & single quotes
        depth = 0
        in_sq = False
        for ch in expr:
            if ch == "'":
                in_sq = not in_sq
            elif not in_sq:
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth < 0:
                        raise RuntimeError(f"Unmatched ')' in Molang ({ctx}): {expr!r}")
        if in_sq:
            raise RuntimeError(f"Unclosed single quote in Molang ({ctx}): {expr!r}")
        if depth != 0:
            raise RuntimeError(f"Unbalanced parentheses in Molang ({ctx}): {expr!r}")

        # Verify every q.property('...') exists with client_sync: true
        for m in prop_ref_re.finditer(expr):
            pname = m.group(1)
            if pname not in allowed_props:
                raise RuntimeError(f"Molang ({ctx}) references undeclared property '{pname}': {expr!r}")
            if not allowed_props[pname].get("client_sync", False):
                raise RuntimeError(f"Molang ({ctx}) references non-client_sync property '{pname}'")

        # Verify math.<fn>(...) arities
        for m in re.finditer(r"\bmath\.([a-z0-9_]+)\s*\(", expr):
            fn = m.group(1)
            if fn not in math_arity:
                raise RuntimeError(f"Unknown Molang math function 'math.{fn}' ({ctx}): {expr!r}")
            # Count top-level commas inside matching parens
            start = m.end()
            d = 1
            commas = 0
            has_arg = False
            i = start
            while i < len(expr) and d > 0:
                c = expr[i]
                if c == "(":
                    d += 1
                    has_arg = True
                elif c == ")":
                    d -= 1
                elif c == "," and d == 1:
                    commas += 1
                elif not c.isspace() and d == 1:
                    has_arg = True
                i += 1
            argc = (commas + 1) if has_arg else 0
            if argc != math_arity[fn]:
                raise RuntimeError(
                    f"Molang math.{fn}() expects {math_arity[fn]} args, got {argc} ({ctx}): {expr!r}"
                )

    def walk_molang_strings(obj: Any, ctx: str, allowed_props: Dict[str, Dict[str, Any]]) -> None:
        if isinstance(obj, str):
            check_molang(obj, ctx, allowed_props)
        elif isinstance(obj, list):
            for idx, item in enumerate(obj):
                walk_molang_strings(item, f"{ctx}[{idx}]", allowed_props)
        elif isinstance(obj, dict):
            for k, v in obj.items():
                walk_molang_strings(v, f"{ctx}.{k}", allowed_props)

    for ident, rp_desc in rp_entities.items():
        ent_bones: set[str] = set()
        ent_props = bp_prop_defs.get(ident, {})
        for gkey, gid in rp_desc.get("geometry", {}).items():
            if gid not in geo_bones:
                raise RuntimeError(f"Client entity '{ident}' geometry.{gkey} references unknown '{gid}'")
            ent_bones |= geo_bones[gid]

        for tkey, trel in rp_desc.get("textures", {}).items():
            tex_path = RP_DIR / f"{trel}.png"
            if not tex_path.is_file():
                raise RuntimeError(f"Missing texture for '{ident}' ({tkey}): {tex_path.relative_to(ROOT_DIR)}")

        scripts_block = rp_desc.get("scripts", {})
        for skey in ("initialize", "pre_animation"):
            for idx, stmt in enumerate(scripts_block.get(skey, [])):
                check_molang(stmt, f"{ident}.scripts.{skey}[{idx}]", ent_props)
        for idx, anim_entry in enumerate(scripts_block.get("animate", [])):
            if isinstance(anim_entry, dict):
                for akey, cond in anim_entry.items():
                    if isinstance(cond, str):
                        check_molang(cond, f"{ident}.scripts.animate[{idx}].{akey}", ent_props)

        for anim_key, anim_id in rp_desc.get("animations", {}).items():
            if anim_id.startswith("animation."):
                if anim_id not in anim_doc:
                    raise RuntimeError(f"Animation '{anim_id}' ({anim_key}) not found for '{ident}'")
                for bone, bcfg in anim_doc[anim_id].get("bones", {}).items():
                    if bone not in ent_bones:
                        raise RuntimeError(f"Animation '{anim_id}' references unknown bone '{bone}'")
                    walk_molang_strings(bcfg, f"{anim_id}.{bone}", ent_props)
            elif anim_id.startswith("controller.animation."):
                if anim_id not in ac_doc:
                    raise RuntimeError(f"Animation controller '{anim_id}' not found for '{ident}'")
                for sname, scfg in ac_doc[anim_id].get("states", {}).items():
                    for tidx, tr in enumerate(scfg.get("transitions", [])):
                        if isinstance(tr, dict):
                            for dst, cond in tr.items():
                                if isinstance(cond, str):
                                    check_molang(cond, f"{anim_id}.{sname}->({dst})[{tidx}]", ent_props)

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

    for pack in (BP_DIR, RP_DIR):
        if not (pack / "pack_icon.png").is_file():
            raise RuntimeError(f"Missing pack_icon.png in {pack.name}/")


def _iter_pack_files(pack_dir: Path) -> List[Path]:
    files: List[Path] = []
    for item in sorted(pack_dir.rglob("*")):
        if item.is_dir():
            continue
        if any(part in IGNORED_NAMES for part in item.parts):
            continue
        files.append(item)
    return files


def verify_zip(zip_path: Path, required_entries: List[str]) -> List[str]:
    with zipfile.ZipFile(zip_path, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"ZIP integrity check failed on {zip_path.name} entry: {bad}")
        names = zf.namelist()
        for name in names:
            if "\\" in name:
                raise RuntimeError(f"Backslash found in ZIP entry {name!r} of {zip_path.name}")
            if name.startswith("/") or ".." in name.split("/"):
                raise RuntimeError(f"Unsafe ZIP entry path {name!r} in {zip_path.name}")
        name_set = set(names)
        for req in required_entries:
            if req not in name_set:
                raise RuntimeError(f"Required archive entry {req!r} missing from {zip_path.name}")
        return names


def build_mcaddon(out_path: Path) -> List[str]:
    """Build .mcaddon with behavior_pack/ and resource_pack/ directly at ZIP root."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()

    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for pack_dir in (BP_DIR, RP_DIR):
            for item in _iter_pack_files(pack_dir):
                rel = item.relative_to(ROOT_DIR)
                arcname = normalize_arcname(rel).replace("\\", "/")
                zf.write(item, arcname)

    return verify_zip(out_path, ["behavior_pack/manifest.json", "resource_pack/manifest.json"])


def build_mcpack(pack_dir: Path, out_path: Path) -> List[str]:
    """Build standalone .mcpack with manifest.json directly at ZIP root."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()

    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for item in _iter_pack_files(pack_dir):
            rel = item.relative_to(pack_dir)
            arcname = normalize_arcname(rel).replace("\\", "/")
            zf.write(item, arcname)

    return verify_zip(out_path, ["manifest.json"])


def main() -> None:
    bp_json = validate_all_json(BP_DIR)
    rp_json = validate_all_json(RP_DIR)
    print(f"[JSON] Validated {len(bp_json)} BP + {len(rp_json)} RP JSON files (UTF-8, no BOM).")

    js_count = validate_scripts(BP_DIR)
    print(f"[JS]   Syntax-checked {js_count} JavaScript module(s) cleanly.")

    validate_cross_references(bp_json, rp_json)
    print("[LINK] Verified entities, geometries, textures, bones, animations, controllers, sounds & items.")

    addon_entries = build_mcaddon(OUTPUT_MCADDON)
    bp_entries = build_mcpack(BP_DIR, OUTPUT_BP_MCPACK)
    rp_entries = build_mcpack(RP_DIR, OUTPUT_RP_MCPACK)

    print(
        f"[PACK] Built {OUTPUT_MCADDON.relative_to(ROOT_DIR)} "
        f"({len(addon_entries)} files, {OUTPUT_MCADDON.stat().st_size / 1024.0:.1f} KiB) — ZIP_DEFLATED OK"
    )
    print(
        f"[PACK] Built {OUTPUT_BP_MCPACK.relative_to(ROOT_DIR)} "
        f"({len(bp_entries)} files, {OUTPUT_BP_MCPACK.stat().st_size / 1024.0:.1f} KiB) — ZIP_DEFLATED OK"
    )
    print(
        f"[PACK] Built {OUTPUT_RP_MCPACK.relative_to(ROOT_DIR)} "
        f"({len(rp_entries)} files, {OUTPUT_RP_MCPACK.stat().st_size / 1024.0:.1f} KiB) — ZIP_DEFLATED OK"
    )

    print("\n[TREE] Internal archive entries in dist/Imperial_ATAT_v1.mcaddon:")
    for entry in addon_entries:
        print(f"  {entry}")


if __name__ == "__main__":
    main()

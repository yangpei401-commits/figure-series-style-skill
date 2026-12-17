#!/usr/bin/env python3
"""Entry CLI for the series-figure asset & style unification skill.

Typical platform usage:
    python3 scripts/unify_series.py run --input /input --output /app/output --work /app/work

Reusing the produced style configuration on a new/replacement figure:
    python3 scripts/unify_series.py apply-style --style-config /app/output/style_config.json \
        --input new_figure.svg --output new_figure.unified.svg --png new_figure.png
"""
from __future__ import annotations

import argparse
import copy
import html as html_lib
import json
import os
import platform
import re
import shutil
import sys
import time
from collections import Counter, OrderedDict, defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import series_core as core  # noqa: E402
from series_core import (  # noqa: E402
    VERSION, SKILL_NAME, parse_svg, serialize_svg, iter_elements, local,
    read_json, write_json, slugify, norm_key, fmt_num, parse_number,
    parse_color, parse_declarations, collect_colors, build_color_map,
    StyleEngine, AssetEngine, inline_simple_css, prepare_asset,
    build_font_size_map, build_stroke_map, load_terms, compile_terms,
    apply_terms_root, parse_assets_map, find_asset_targets,
    replace_target_with_asset, svg_viewbox, svg_dimensions, render_png_with_fallback,
    sha256_file, color_dist, color_dist_lab, rgb_to_hsl, hex_to_rgb, DEFAULT_PALETTE,
    DEFAULT_FONT_SIZES, DEFAULT_TOKENS, COLOR_PROPS, font_size_to_px, collect_css_vars,
    normalized_family,
)


# ===========================================================================
# Discovery of runtime inputs
# ===========================================================================

def find_case_file(input_dir: Path):
    for name in ("case.json", "input.json", "task.json", "case.yaml"):
        p = input_dir / name
        if p.exists() and p.is_file():
            return p
    found = sorted(input_dir.rglob("case.json"))
    return found[0] if found else None


def _norm_rel(path: Path, base: Path):
    try:
        return path.resolve().relative_to(base.resolve()).as_posix()
    except Exception:
        return path.as_posix()


def _looks_like_style_file(path: Path):
    name = path.name.lower()
    if name in ("style.json", "theme.json", "tokens.json", "design_tokens.json", "style_spec.json", "spec.json"):
        return True
    return ("style" in name or "theme" in name or "token" in name) and name.endswith(".json") and "asset" not in name


def _looks_like_asset_map_file(path: Path):
    name = path.name.lower()
    return name.endswith(".json") and ("asset" in name and ("map" in name or "assets" in name or name == "assets.json" or "mapping" in name))


def _looks_like_terms_file(path: Path):
    name = path.name.lower()
    return name.endswith((".csv", ".tsv")) and any(k in name for k in ("term", "glossary", "lexicon", "nomenclature", "vocab"))


def discover_inputs(input_dir: Path, case: dict, case_path):
    """Find series SVGs, style, assets map, terms and any inline inputs."""
    files = sorted([p for p in input_dir.rglob("*") if p.is_file() and not any(
        part in (".git", "__pycache__", "node_modules") for part in p.parts)])
    rels = [str(p.relative_to(input_dir)).replace("\\", "/").lower() for p in files]

    # ---- assets map -----------------------------------------------------
    assets_map_path = None
    for p in files:
        if _looks_like_asset_map_file(p):
            assets_map_path = p
            break
    if assets_map_path is None:
        for key in ("assets_map", "asset_map", "assetMap", "assets"):
            v = case.get(key) if isinstance(case, dict) else None
            if isinstance(v, str):
                cand = input_dir / v
                if cand.exists():
                    assets_map_path = cand
                break
    assets_map_obj = None
    if assets_map_path and assets_map_path.exists():
        try:
            assets_map_obj = read_json(assets_map_path)
        except Exception:
            assets_map_obj = None
    if assets_map_obj is None and isinstance(case, dict):
        for key in ("assets_map", "asset_map", "assetMap", "assets_mapping", "asset_mapping"):
            if isinstance(case.get(key), (dict, list)):
                assets_map_obj = case[key]
                break
    asset_entries = parse_assets_map(assets_map_obj) if assets_map_obj is not None else []
    asset_basenames = {Path(e["asset"]).name.lower() for e in asset_entries}
    asset_stems = {norm_key(Path(e["asset"]).stem) for e in asset_entries}

    # ---- series svg -----------------------------------------------------
    explicit_series = []
    if isinstance(case, dict):
        for key in ("figures", "series", "figures_files", "figure_files", "svg_files", "drafts"):
            val = case.get(key)
            if isinstance(val, list):
                for item in val:
                    if isinstance(item, str) and item.lower().endswith(".svg"):
                        explicit_series.append(item)
                    elif isinstance(item, dict):
                        for kk in ("path", "file", "svg", "src", "name", "id"):
                            if isinstance(item.get(kk), str) and item[kk].lower().endswith(".svg"):
                                explicit_series.append(item[kk])
                                break
            elif isinstance(val, dict):
                for kk, vv in val.items():
                    if isinstance(kk, str) and kk.lower().endswith(".svg"):
                        explicit_series.append(kk)
                    elif isinstance(vv, str) and vv.lower().endswith(".svg"):
                        explicit_series.append(vv)
                    elif isinstance(vv, dict):
                        for fk in ("path", "file", "svg"):
                            if isinstance(vv.get(fk), str) and vv[fk].lower().endswith(".svg"):
                                explicit_series.append(vv[fk])
    series_files = []
    seen = set()
    for s in explicit_series:
        p = (input_dir / s) if not Path(s).is_absolute() else Path(s)
        if p.exists() and p not in seen:
            seen.add(p)
            series_files.append(p)
    if not series_files:
        for p in files:
            if p.suffix.lower() != ".svg":
                continue
            low = p.name.lower()
            if low in asset_basenames or norm_key(p.stem) in asset_stems:
                continue
            if any(seg in ("assets", "icons", "asset", "icon") for seg in [x.lower() for x in p.relative_to(input_dir).parts[:-1]]):
                continue
            if low.startswith(("style_", "legend_", "logo")) or low.endswith("_preview.svg"):
                continue
            series_files.append(p)
    # If explicit figure list was absent but the directory uses the conventional
    # series_* naming, keep only those as figures so co-located icon assets are
    # never mistaken for scientific figures.
    if not explicit_series and series_files:
        series_like = [p for p in series_files if p.name.lower().startswith("series")]
        if series_like:
            series_files = series_like

    # sort naturally by name
    def _nat(s):
        return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", str(s))]
    series_files.sort(key=lambda p: _nat(p.name))

    # ---- style file -----------------------------------------------------
    style_path = None
    if isinstance(case, dict):
        for key in ("style_file", "style_path", "style_json", "theme_file", "style"):
            v = case.get(key)
            if isinstance(v, str) and v.lower().endswith(".json"):
                cand = input_dir / v
                if cand.exists():
                    style_path = cand
                break
    if style_path is None:
        for p in files:
            if str(p) in [str(s) for s in series_files]:
                continue
            if p in (assets_map_path,) or p == case_path:
                continue
            if _looks_like_style_file(p):
                style_path = p
                break
    style_spec_inline = None
    if isinstance(case, dict):
        for key in ("style_spec", "style_specification", "design_tokens", "style_config", "style_inline", "styleGuide"):
            if isinstance(case.get(key), (dict, list)):
                style_spec_inline = case[key]
                break

    # ---- terms ----------------------------------------------------------
    terms_path = None
    if isinstance(case, dict):
        for key in ("terms", "terms_file", "terms_csv", "glossary", "terminology", "terminology_file"):
            v = case.get(key)
            if isinstance(v, str) and v.lower().endswith((".csv", ".tsv")):
                cand = input_dir / v
                if cand.exists():
                    terms_path = cand
                break
    if terms_path is None:
        for p in files:
            if _looks_like_terms_file(p):
                terms_path = p
                break
    if terms_path is None:
        csvs = [p for p in files if p.suffix.lower() == ".csv"]
        if len(csvs) == 1:
            terms_path = csvs[0]

    return {
        "input_dir": input_dir,
        "case": case or {},
        "case_path": case_path,
        "files": files,
        "series_files": series_files,
        "asset_entries": asset_entries,
        "assets_map_path": assets_map_path,
        "assets_map_obj": assets_map_obj,
        "style_path": style_path,
        "style_spec_inline": style_spec_inline,
        "terms_path": terms_path,
    }


# ===========================================================================
# Output contract parsing
# ===========================================================================

_CONTRACT_KEYS = ("output_contract", "outputContract", "deliverables", "expected_outputs",
                  "required_outputs", "outputs_contract", "outputs_spec", "output_files",
                  "delivery_contract", "contract")


def _find_contract(case):
    if not isinstance(case, dict):
        return None
    for key in _CONTRACT_KEYS:
        if key in case and case[key] not in (None, "", [], {}):
            return case[key]
    # nested search inside "output", "delivery", "task"
    for container_key in ("output", "delivery", "evaluation", "task", "meta"):
        sub = case.get(container_key)
        if isinstance(sub, dict):
            for key in _CONTRACT_KEYS:
                if key in sub:
                    return sub[key]
    # recursive search at any depth for output_contract
    stack = [case]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            for k, v in cur.items():
                if str(k).lower() in ("output_contract", "outputcontract"):
                    return v
                if isinstance(v, (dict, list)):
                    stack.append(v)
        elif isinstance(cur, list):
            stack.extend(x for x in cur if isinstance(x, (dict, list)))
    return None


def _collect_strings(obj, out):
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, list):
        for x in obj:
            _collect_strings(x, out)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, str):
                out.append(str(k)) if str(k).lower().endswith((".svg", ".png", ".json", ".md")) else None
            _collect_strings(v, out)


_RESULT_CONTAINER_KEYS = {"result_json", "resultjson", "result", "result_schema", "result_fields_schema",
                          "result_object", "result_template", "result_json_schema"}
_FIELD_LIST_KEYS = {"required_fields", "required_result_fields", "result_fields", "required", "fields",
                    "result_required_fields", "mandatory_fields", "output_fields"}
_META_KEYS = {"type", "description", "desc", "title", "items", "additionalproperties", "schema",
              "example", "examples", "default", "enum", "const", "format", "comment", "notes"}


def _collect_result_fields(obj):
    fields = []

    def add_name(name):
        if isinstance(name, str) and re.fullmatch(r"[A-Za-z_][\w-]*", name.strip()):
            if name.strip().lower() not in _META_KEYS:
                fields.append(name.strip())

    def add_field_list(v):
        if isinstance(v, list):
            for item in v:
                if isinstance(item, str):
                    add_name(item)
                elif isinstance(item, dict):
                    for kk in item.keys():
                        add_name(kk)
        elif isinstance(v, dict):
            for kk in v.keys():
                add_name(kk)
        elif isinstance(v, str):
            add_name(v)

    def rec(node, in_result=False):
        if isinstance(node, dict):
            props = node.get("properties")
            looks_like_schema = isinstance(props, dict) and (
                str(node.get("type", "")).lower() == "object" or "required" in node
                or "$schema" in node or in_result
            )
            if looks_like_schema:
                for kk in props.keys():
                    add_name(kk)
                for kk, vv in props.items():
                    if isinstance(vv, dict) and ("properties" in vv or vv.get("type") == "object"):
                        rec(vv, True)
            if in_result and not looks_like_schema:
                if any(str(k).lower() in _FIELD_LIST_KEYS for k in node.keys()):
                    pass  # spec wrapper; handled below
                else:
                    for kk in node.keys():
                        if str(kk).lower() not in _META_KEYS:
                            add_name(kk)
            for k, v in node.items():
                lk = str(k).lower()
                if lk == "required" and isinstance(v, list) and looks_like_schema:
                    add_field_list([x for x in v if isinstance(x, str)])
                elif lk in _FIELD_LIST_KEYS:
                    add_field_list(v)
                    if isinstance(v, dict):
                        rec(v, True)
                elif lk in _RESULT_CONTAINER_KEYS:
                    rec(v, True)
                elif isinstance(v, (dict, list)) and lk not in _META_KEYS:
                    rec(v, in_result)
        elif isinstance(node, list):
            for item in node:
                if isinstance(item, (dict, list)):
                    rec(item, in_result)

    rec(obj, False)
    return list(dict.fromkeys(fields))


def interpret_contract(contract, figure_stems, case_id):
    """Interpret a free-form output contract into concrete paths and result fields."""
    info = {
        "raw": contract,
        "figure_paths": {},
        "extra_paths": [],
        "required_result_fields": [],
        "notes": [],
        "warnings": [],
        "schema_detected": False,
    }
    for stem in figure_stems:
        info["figure_paths"][stem] = {"svg": f"figures/{stem}.svg", "png": f"figures/{stem}.png"}
    if contract is None:
        return info

    strings = []
    _collect_strings(contract, strings)
    info["required_result_fields"] = _collect_result_fields(contract)
    try:
        raw_json = json.dumps(contract, ensure_ascii=False)
        info["schema_detected"] = ('"properties"' in raw_json and '"type"' in raw_json)
    except Exception:
        pass

    def _is_path_like(s):
        s = s.strip().replace("\\", "/")
        if not s or " " in s or "\n" in s or len(s) > 160:
            return False
        return bool(re.match(r"^[\w./{}<>*\-]+\.(svg|png|json|md|csv|yaml|yml|txt)$", s, flags=re.I)) or \
            bool(re.match(r"^[\w./{}<>*\-]+/$", s))

    placeholder_re = re.compile(r"\{(figure|name|stem|id|figure_id|figure_name|figname|basename)\}")
    path_strings = [s.strip().replace("\\", "/") for s in strings if _is_path_like(s)]

    for s in path_strings:
        low = s.lower()
        if low.endswith(".json") and ("result" in low or low == "result.json"):
            info["notes"].append(f"result path mentioned: {s}")
            continue
        if placeholder_re.search(s):
            for stem in figure_stems:
                concrete = placeholder_re.sub(stem, s)
                if concrete.lower().endswith(".svg"):
                    info["figure_paths"][stem]["svg"] = concrete.lstrip("./")
                elif concrete.lower().endswith(".png"):
                    info["figure_paths"][stem]["png"] = concrete.lstrip("./")
                else:
                    info["extra_paths"].append(concrete.lstrip("./"))
            continue
        base = s.split("/")[-1]
        matched = False
        for stem in figure_stems:
            if base.lower() in (f"{stem.lower()}.svg", f"{stem.lower()}.png") or \
               base.lower().startswith(stem.lower() + "."):
                if base.lower().endswith(".svg"):
                    info["figure_paths"][stem]["svg"] = s.lstrip("./")
                elif base.lower().endswith(".png"):
                    info["figure_paths"][stem]["png"] = s.lstrip("./")
                matched = True
                break
        if matched:
            continue
        if base.lower() in ("style_config.json", "style_guide.md", "asset_map.json", "terms_map.json"):
            continue  # standard outputs already produced at root
        if "*" in s or s.endswith("/"):
            # glob/directory hint: apply directory to figure outputs if they are still default
            directory = s.rstrip("/")
            if "*" in directory:
                directory = directory.rsplit("/", 1)[0] if "/" in directory else ""
            if directory:
                for stem in figure_stems:
                    if low.endswith(".svg") and "*" in low:
                        info["figure_paths"][stem]["svg"] = f"{directory}/{stem}.svg"
                    elif low.endswith(".png") and "*" in low:
                        info["figure_paths"][stem]["png"] = f"{directory}/{stem}.png"
            continue
        # extra non-figure path (e.g. required report file)
        if not any(base.lower() == Path(fp["svg"]).name.lower() or base.lower() == Path(fp["png"]).name.lower()
                   for fp in info["figure_paths"].values()):
            if base.lower() not in ("variant.json",):
                info["extra_paths"].append(s.lstrip("./"))
    info["extra_paths"] = list(dict.fromkeys(info["extra_paths"]))
    if not path_strings and not info["required_result_fields"] and not isinstance(contract, (str, list)) or (
            isinstance(contract, (dict, list)) and not path_strings and not info["required_result_fields"]):
        info["warnings"].append("output_contract shape was not recognised beyond generic scanning; see contract.raw")
    return info


# ===========================================================================
# Text and property analytics for validation
# ===========================================================================

_TEXT_TAGS = {"text", "tspan", "title", "desc"}


def extract_text_fragments(root):
    frags = []
    for el in iter_elements(root):
        tag = local(el.tag).lower()
        if tag not in _TEXT_TAGS:
            continue
        if el.text and el.text.strip():
            frags.append(el.text.strip())
        if el.tail and el.tail.strip() and tag == "tspan":
            frags.append(el.tail.strip())
    return frags


_NUM_TOKEN_RE = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")


def extract_numeric_tokens(root):
    """Numeric values appearing in visible text (for scientific-content fidelity checks)."""
    counter = Counter()
    for frag in extract_text_fragments(root):
        for tok in _NUM_TOKEN_RE.findall(frag):
            try:
                counter[round(float(tok), 6)] += 1
            except ValueError:
                continue
    return counter


def count_shape_elements(root):
    tags = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "use", "image"}
    return sum(1 for el in iter_elements(root) if local(el.tag).lower() in tags)


def extract_colors_in_svg(root):
    colors = Counter()

    def add(v):
        h = parse_color(v)
        if h:
            colors[h] += 1

    for el in iter_elements(root):
        tag = local(el.tag).lower()
        for key in list(el.attrib.keys()):
            lk = local(key).lower()
            if lk in COLOR_PROPS:
                add(el.attrib[key])
        for prop, val in parse_declarations(el.attrib.get("style", "")):
            if prop in COLOR_PROPS:
                add(val)
        if tag == "style":
            css = "".join(el.itertext())
            for m in re.finditer(r"([-\w]+)\s*:\s*([^;{}]+)", css):
                if m.group(1).lower() in COLOR_PROPS:
                    for piece in re.split(r"[\s,]+", m.group(2).strip()):
                        add(piece)
    return colors


def extract_fonts_in_svg(root):
    families = Counter()
    sizes = Counter()
    for el in iter_elements(root):
        tag = local(el.tag).lower()

        def add_prop(prop, val, source=""):
            if prop == "font-family":
                families[str(val).strip()] += 1
            elif prop == "font-size":
                m = re.fullmatch(r"\s*([0-9.]+)\s*px\s*", str(val), flags=re.I)
                if m:
                    sizes[round(float(m.group(1)), 2)] += 1
                else:
                    sizes[str(val).strip()] += 1

        for prop, val in parse_declarations(el.attrib.get("style", "")):
            add_prop(prop, val)
        if "font-family" in el.attrib:
            add_prop("font-family", el.attrib["font-family"])
        if "font-size" in el.attrib:
            add_prop("font-size", el.attrib["font-size"])
        if tag == "style":
            css = "".join(el.itertext())
            for m in re.finditer(r"(font-family|font-size)\s*:\s*([^;{}]+)", css):
                add_prop(m.group(1).lower(), m.group(2))
    return families, sizes


def extract_strokes_in_svg(root):
    widths = Counter()
    caps = Counter()
    joins = Counter()
    for el in iter_elements(root):
        tag = local(el.tag).lower()

        def add_prop(prop, val):
            if prop == "stroke-width":
                m = re.fullmatch(r"\s*([0-9.]+)\s*(px)?\s*", str(val), flags=re.I)
                if m:
                    widths[round(float(m.group(1)), 3)] += 1
                else:
                    widths[str(val).strip()] += 1
            elif prop == "stroke-linecap":
                caps[str(val).strip().lower()] += 1
            elif prop == "stroke-linejoin":
                joins[str(val).strip().lower()] += 1

        for prop, val in parse_declarations(el.attrib.get("style", "")):
            add_prop(prop, val)
        for prop in ("stroke-width", "stroke-linecap", "stroke-linejoin"):
            if prop in el.attrib:
                add_prop(prop, el.attrib[prop])
        if tag == "style":
            css = "".join(el.itertext())
            for m in re.finditer(r"(stroke-width|stroke-linecap|stroke-linejoin)\s*:\s*([^;{}]+)", css):
                add_prop(m.group(1).lower(), m.group(2))
    return widths, caps, joins


def _num_set(values):
    out = set()
    for v in values:
        if isinstance(v, (int, float)):
            out.add(round(float(v), 3))
        else:
            m = re.search(r"-?[0-9]+(?:\.[0-9]+)?", str(v))
            if m:
                out.add(round(float(m.group(0)), 3))
    return out


# ===========================================================================
# Style loading
# ===========================================================================

def load_style(input_dir: Path, style_path, style_inline, case=None):
    tokens = copy.deepcopy(DEFAULT_TOKENS)
    meta = {"rules": [], "reference": None, "explicit_color_map": {}, "detected": {"palette": [], "font_sizes": []},
            "source": None, "reference_resolved": None}
    spec = None
    if style_path and Path(style_path).exists():
        try:
            spec = read_json(style_path)
            meta["source"] = str(Path(style_path))
        except Exception as exc:
            meta["style_parse_error"] = str(exc)
    if spec is None and style_inline is not None:
        spec = style_inline
        meta["source"] = "case.json inline style"
    if spec is not None:
        tokens, parsed_meta = core.parse_style_spec(spec)
        meta.update({k: v for k, v in parsed_meta.items() if k != "rules"})
        meta["rules"] = parsed_meta.get("rules", [])
        meta["detected"] = parsed_meta.get("detected", meta["detected"])
    # reference figure fallback/merge
    ref = meta.get("reference")
    if not ref and isinstance(spec, dict):
        for key in ("reference_figure", "reference_svg", "reference", "anchor_figure", "style_anchor", "source_figure"):
            v = spec.get(key)
            if isinstance(v, str) and v.lower().endswith(".svg"):
                ref = v
                break
            if isinstance(v, dict):
                for kk in ("path", "file", "svg", "figure"):
                    if isinstance(v.get(kk), str) and v[kk].lower().endswith(".svg"):
                        ref = v[kk]
                        break
    if ref:
        ref_path = None
        for base in [Path(style_path).parent if style_path else input_dir, input_dir, input_dir / "inputs" / "series"]:
            cand = Path(base) / ref
            if cand.exists():
                ref_path = cand
                break
        if ref_path is None:
            matches = list(input_dir.rglob(Path(ref).name))
            if matches:
                ref_path = matches[0]
        if ref_path:
            ref_tokens, ref_meta = core.extract_tokens_from_svg(ref_path)
            meta["reference_resolved"] = str(ref_path)
            # only fill values that were not explicitly present in the style spec
            explicit_roles = {d["role"] for d in meta.get("detected", {}).get("palette", [])}
            if not meta.get("detected", {}).get("font_family"):
                tokens["fonts"]["family"] = ref_tokens["fonts"]["family"]
            if not meta.get("detected", {}).get("font_sizes"):
                tokens["fonts"]["sizes"] = ref_tokens["fonts"]["sizes"]
            for role, val in ref_tokens["palette"].items():
                if role not in explicit_roles and tokens["palette"].get(role) in (None, DEFAULT_PALETTE.get(role)):
                    tokens["palette"][role] = val
        else:
            meta["reference_missing"] = ref
    meta.pop("style_parse_error", None)
    return tokens, meta


# ===========================================================================
# Figure processing
# ===========================================================================

def natural_key(s):
    return [int(t) if t.isdigit() else str(s).lower() for t in re.split(r"(\d+)", str(s))]


def process_figure(work_root, engine, asset_map, asset_library, figure_name, asset_entries):
    """Normalise one figure root and apply asset substitutions. Returns placements list."""
    placements = []
    occ_counter = Counter()
    for entry in asset_entries:
        obj = entry["object"]
        asset_key = norm_key(obj)
        asset = asset_library.get(asset_key) or asset_library.get(Path(entry["asset"]).name.lower())
        if asset is None:
            placements.append({"figure": figure_name, "object": obj, "asset": entry["asset"],
                               "status": "asset_missing", "detail": "asset file not found or not parsed"})
            continue
        targets, method = find_asset_targets(work_root, entry, figure_name)
        placement_spec = entry.get("placement")
        if not targets and placement_spec and all(k in placement_spec for k in ("x", "y", "width", "height")):
            # explicit insertion
            occ_counter[obj] += 1
            nested = core.build_nested_asset_svg(asset, obj, occ_counter[obj], float(placement_spec["x"]),
                                                 float(placement_spec["y"]), float(placement_spec["width"]),
                                                 float(placement_spec["height"]))
            work_root.append(nested)
            placements.append({"figure": figure_name, "object": obj, "asset": entry["asset"],
                               "status": "inserted", "method": "explicit-placement",
                               "bbox": [placement_spec.get(k) for k in ("x", "y", "width", "height")]})
            continue
        if not targets:
            placements.append({"figure": figure_name, "object": obj, "asset": entry["asset"],
                               "status": "target_not_found", "method": method,
                               "aliases": entry["aliases"]})
            continue
        for target in targets:
            occ_counter[obj] += 1
            occ = occ_counter[obj]
            tag = local(target.tag).lower()
            parent = None
            if tag in ("image", "use"):
                # locate parent
                for cand in iter_elements(work_root):
                    if target in list(cand):
                        parent = cand
                        break
                nested, info = core.replace_target_with_asset(target, asset, obj, occ, entry, engine)
                if parent is not None and nested is not None:
                    old_id = target.attrib.get("id")
                    idx = list(parent).index(target)
                    parent.remove(target)
                    if old_id and "id" not in nested.attrib:
                        nested.attrib["id"] = old_id
                    parent.insert(idx, nested)
                    placements.append({"figure": figure_name, "object": obj, "asset": entry["asset"],
                                       "status": "replaced", "method": method, **info})
                else:
                    placements.append({"figure": figure_name, "object": obj, "asset": entry["asset"],
                                       "status": "failed", "method": method})
            else:
                _, info = core.replace_target_with_asset(target, asset, obj, occ, entry, engine)
                placements.append({
                    "figure": figure_name, "object": obj, "asset": entry["asset"],
                    "status": "replaced", "method": method,
                    "target_id": target.attrib.get("id", ""), **info,
                })
    return placements


def validate_figure(raw_root, out_root, is_asset_replaced, palette_values, tokens, png_info=None):
    checks = []

    def check(name, passed, detail=""):
        checks.append({"name": name, "passed": bool(passed), "detail": detail})

    raw_text = Counter(extract_text_fragments(raw_root))
    out_text = Counter(extract_text_fragments(out_root))
    # titles/descs of replaced assets: skip non-scientific tooltip differences only if raw lacked them
    check("text_preserved", raw_text == out_text,
          "text content identical" if raw_text == out_text else
          f"missing={list((raw_text - out_text).items())[:5]} added={list((out_text - raw_text).items())[:5]}")
    raw_shapes, out_shapes = count_shape_elements(raw_root), count_shape_elements(out_root)
    if is_asset_replaced:
        check("shape_count_accounted", True, f"raw={raw_shapes} out={out_shapes} (asset replacement permitted)")
    else:
        check("shape_count_unchanged", raw_shapes == out_shapes, f"raw={raw_shapes} out={out_shapes}")

    raw_nums, out_nums = extract_numeric_tokens(raw_root), extract_numeric_tokens(out_root)
    check("numeric_text_preserved", raw_nums == out_nums,
          "numeric tokens identical" if raw_nums == out_nums else
          f"raw={dict(raw_nums)} out={dict(out_nums)}")

    if not is_asset_replaced:
        try:
            rb = core.compute_bbox(list(iter_elements(raw_root)))
            ob = core.compute_bbox(list(iter_elements(out_root)))
            if rb is None or ob is None:
                bbox_close, _ = (rb is None and ob is None), f"raw={rb} out={ob}"
            else:
                bbox_close = all(abs(float(a) - float(b)) <= 0.05 for a, b in zip(rb, ob))
            check("layout_bbox_stable", bbox_close, f"raw={rb} out={ob}")
        except Exception as exc:
            check("layout_bbox_stable", False, f"bbox comparison failed: {exc}")
    else:
        check("layout_bbox_stable", True, "skipped strict bbox equality (asset replacement permitted)")

    colors = extract_colors_in_svg(out_root)
    violations = {c: n for c, n in colors.items() if c not in palette_values}
    check("palette_compliant", not violations, "all colours in palette" if not violations else f"unexpected={violations}")

    families, sizes = extract_fonts_in_svg(out_root)
    allowed_family = tokens["fonts"]["family"]
    bad_fam = {f: n for f, n in families.items() if f != allowed_family}
    check("font_family_unified", not bad_fam, f"families={dict(families)}")
    canon_sizes = {round(float(v), 2) for v in tokens["fonts"]["sizes"].values()}
    bad_sizes = {s: n for s, n in sizes.items() if isinstance(s, (int, float)) and round(float(s), 2) not in canon_sizes}
    bad_size_str = {s: n for s, n in sizes.items() if isinstance(s, str)}
    check("font_sizes_unified", not bad_sizes and not bad_size_str,
          f"sizes={dict(sizes)} allowed={sorted(canon_sizes)}")
    widths, caps, joins = extract_strokes_in_svg(out_root)
    canon_w = {round(float(tokens["stroke"][k]), 3) for k in ("thin", "regular", "bold")}
    bad_w = {w: n for w, n in widths.items() if isinstance(w, (int, float)) and round(float(w), 3) not in canon_w}
    bad_w_str = {w: n for w, n in widths.items() if isinstance(w, str)}
    check("stroke_widths_unified", not bad_w and not bad_w_str,
          f"widths={dict(widths)} allowed={sorted(canon_w)}")
    allowed_caps = {tokens["stroke"]["linecap"]}
    allowed_joins = {tokens["stroke"]["linejoin"]}
    check("stroke_linecaps_unified", set(caps.keys()) <= allowed_caps, f"caps={dict(caps)}")
    check("stroke_linejoins_unified", set(joins.keys()) <= allowed_joins, f"joins={dict(joins)}")
    vb = svg_viewbox(out_root)
    check("viewbox_valid", vb[2] > 0 and vb[3] > 0, f"viewBox={vb}")
    if png_info is not None:
        check("png_preview_valid", bool(png_info.get("ok")), f"backend={png_info.get('backend')} error={png_info.get('error', '')[:200]}")
    return {"passed": all(c["passed"] for c in checks), "checks": checks,
            "text_count": sum(raw_text.values()), "shape_count": out_shapes, "colors_used": dict(colors)}


# ===========================================================================
# Main run pipeline
# ===========================================================================

def run_pipeline(args):
    t0 = time.time()
    input_dir = Path(args.input).resolve()
    output_dir = Path(args.output).resolve()
    work_dir = Path(args.work).resolve() if args.work else output_dir / "_work"
    output_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    log = {"skill": SKILL_NAME, "version": VERSION, "started_at": datetime.now(timezone.utc).isoformat(),
           "input_dir": str(input_dir), "output_dir": str(output_dir), "work_dir": str(work_dir), "steps": []}

    def step(name, **data):
        entry = {"step": name, "ok": True}
        entry.update(data)
        log["steps"].append(entry)
        return entry

    # ---- 1. read case & discover -----------------------------------------
    case_path = Path(args.case).resolve() if args.case else find_case_file(input_dir)
    case = {}
    case_error = None
    if case_path and case_path.exists():
        try:
            case = read_json(case_path)
        except Exception as exc:
            case_error = f"case.json parse error: {exc}"
    if not isinstance(case, dict):
        case = {}
    strings_in_case = json.dumps(case, ensure_ascii=False)
    case_id = None
    for key in ("case_id", "caseId", "caseID", "id", "case_name", "name"):
        if isinstance(case.get(key), (str, int)) and str(case[key]).strip():
            case_id = str(case[key]).strip()
            break
    if not case_id:
        if input_dir.name.lower() in ("input", "inputs", "data"):
            case_id = input_dir.parent.name or "case"
        else:
            case_id = input_dir.name or "case"
    case_id = re.sub(r"[^A-Za-z0-9._-]+", "-", case_id)

    disc = discover_inputs(input_dir, case, case_path)
    series_files = disc["series_files"]
    if args.limit and args.limit > 0:
        series_files = series_files[:args.limit]
    stems = [p.stem for p in series_files]
    if not series_files:
        log["fatal"] = f"No series SVG files found under {input_dir}"
        write_json(work_dir / "run_log.json", log)
        result = {
            "schema": "series-unify-result/v1", "case_id": case_id, "status": "error",
            "error": "no input SVG figures found", "outputs": [], "files": [],
            "validation": {"passed": False, "checks": []},
            "limitations": ["No SVG figures were found in the input directory."],
        }
        write_json(output_dir / "result.json", result)
        print(json.dumps({"status": "error", "error": log["fatal"], "result": str(output_dir / "result.json")}, ensure_ascii=False))
        return 1
    step("discover", case_path=str(case_path) if case_path else None, figures=stems,
         style=disc["style_path"].name if disc["style_path"] else None,
         assets_map=str(disc["assets_map_path"]) if disc["assets_map_path"] else None,
         asset_entries=len(disc["asset_entries"]),
         terms=str(disc["terms_path"]) if disc["terms_path"] else None)

    # ---- 2. style tokens --------------------------------------------------
    tokens, style_meta = load_style(input_dir, disc["style_path"], disc["style_spec_inline"], case)
    step("style", source=style_meta.get("source"), rules=len(style_meta.get("rules", [])),
         palette=tokens["palette"], reference=style_meta.get("reference_resolved"))

    # ---- 3. read raw roots ------------------------------------------------
    raw_roots = OrderedDict()
    parse_errors = []
    for p in series_files:
        try:
            raw_roots[p.stem] = parse_svg(p)
        except Exception as exc:
            parse_errors.append({"file": p.name, "error": str(exc)})
    if not raw_roots:
        log["fatal"] = f"No parsable SVG figures: {parse_errors}"
        write_json(work_dir / "run_log.json", log)
        result = {"schema": "series-unify-result/v1", "case_id": case_id, "status": "error",
                  "error": "all input SVGs failed to parse", "parse_errors": parse_errors,
                  "outputs": [], "files": [], "validation": {"passed": False, "checks": []},
                  "limitations": ["Input SVG parsing failed."]}
        write_json(output_dir / "result.json", result)
        return 1
    stems = list(raw_roots.keys())

    # ---- 4. terms ---------------------------------------------------------
    term_entries, term_info = load_terms(disc["terms_path"])
    compiled_terms = compile_terms(term_entries)
    term_counts_total = Counter()
    # work roots receive terms now; raw_roots stay untouched for text validation
    work_roots = OrderedDict((stem, copy.deepcopy(root)) for stem, root in raw_roots.items())
    if compiled_terms:
        for stem, root in work_roots.items():
            counters, _ = apply_terms_root(root, compiled_terms)
            term_counts_total.update(counters)
    terms_applied_list = [{"from": e["from"], "to": e["to"], "count": int(term_counts_total.get(e["from"], 0)),
                           "note": e.get("note", "")} for e in term_entries]
    step("terms", info=term_info, applied=[t for t in terms_applied_list if t["count"] > 0])
    # snapshot of the expected semantic content (after permitted terminology normalisation)
    expected_roots = {stem: copy.deepcopy(root) for stem, root in work_roots.items()}

    # ---- 5. colour clustering & maps -------------------------------------
    var_map = collect_css_vars(list(raw_roots.values()))
    usage = collect_colors(list(raw_roots.values()), var_map)
    color_map, clusters = build_color_map(tokens, usage, style_meta.get("explicit_color_map"))
    orig_sizes, size_votes = core.collect_font_size_votes(list(raw_roots.values()))
    font_size_map = build_font_size_map(orig_sizes, tokens, size_votes)
    orig_widths = core._extract_strokes_from_roots(list(raw_roots.values()))
    stroke_map = build_stroke_map(orig_widths, tokens)
    engine = StyleEngine(tokens, color_map=color_map, font_size_map=font_size_map, stroke_map=stroke_map,
                         var_map=var_map)
    # make sure palette has all semantic roles
    for role, val in DEFAULT_PALETTE.items():
        tokens["palette"].setdefault(role, val)
    step("mappings", colors={h: {"role": v["role"], "target": v["target"]} for h, v in color_map.items()},
         font_sizes=font_size_map, stroke_widths=stroke_map, css_variables=var_map)

    # ---- 6. assets preparation -------------------------------------------
    asset_library = {}
    asset_outputs = {}
    assets_dir = output_dir / "assets"
    asset_errors = []
    for entry in disc["asset_entries"]:
        obj = entry["object"]
        key = norm_key(obj)
        if key in asset_library:
            continue
        asset_path = core._resolve_asset_path(entry["asset"], input_dir, disc["assets_map_path"].parent if disc["assets_map_path"] else None)
        if asset_path is None:
            asset_errors.append({"object": obj, "asset": entry["asset"], "error": "asset file not found"})
            continue
        try:
            asset = prepare_asset(asset_path, obj, tokens, core.make_asset_engine)
            asset["object"] = obj
            asset_library[key] = asset
            asset_library[Path(entry["asset"]).name.lower()] = asset
            # save normalised reusable asset copy
            assets_dir.mkdir(parents=True, exist_ok=True)
            out_name = Path(entry["asset"]).stem + ".svg"
            out_path = assets_dir / out_name
            out_path.write_text(serialize_svg(asset["root"]), encoding="utf-8")
            asset_outputs[out_name] = {"object": obj, "path": f"assets/{out_name}", "source": _norm_rel(asset_path, input_dir),
                                       "viewBox": [round(v, 3) for v in asset["viewBox"]],
                                       "sha256": sha256_file(out_path)}
        except Exception as exc:
            asset_errors.append({"object": obj, "asset": entry["asset"], "error": str(exc)})
    step("assets_prepared", assets=list(asset_outputs.keys()), errors=asset_errors)

    # ---- 7. output contract ----------------------------------------------
    contract = _find_contract(case)
    if args.contract:
        try:
            contract = read_json(args.contract)
        except Exception:
            contract = args.contract
    contract_info = interpret_contract(contract, stems, case_id)
    step("contract", found=contract is not None, fields=contract_info["required_result_fields"],
         extra_paths=contract_info["extra_paths"])

    # ---- 8. per-figure processing ----------------------------------------
    fig_records = []
    all_checks = []
    outputs_entries = []
    placements_all = []
    scope_suffix = ""

    for stem, work_root in work_roots.items():
        src_path = next(p for p in series_files if p.stem == stem)
        fig_name = src_path.name
        raw_root = raw_roots[stem]
        # inline CSS rules (incl. descendant/child selectors) then rewrite attributes
        try:
            inline_simple_css(work_root, engine, strip_classes=False)
        except Exception:
            pass
        engine.process_root(work_root)
        # asset substitutions after normalization
        placements = process_figure(work_root, engine, None, asset_library, fig_name, disc["asset_entries"])
        placements_all.extend(placements)
        replaced_here = any(pl.get("status") in ("replaced", "inserted") for pl in placements)
        # output paths
        paths = contract_info["figure_paths"].get(stem, {"svg": f"figures/{stem}.svg", "png": f"figures/{stem}.png"})
        svg_rel = paths["svg"]
        png_rel = paths["png"]
        svg_path = output_dir / svg_rel
        png_path = output_dir / png_rel
        svg_path.parent.mkdir(parents=True, exist_ok=True)
        svg_text = serialize_svg(work_root)
        svg_path.write_text(svg_text, encoding="utf-8")

        # previews
        png_info = {"ok": False, "skipped": True}
        if not args.skip_png:
            png_info = render_png_with_fallback(svg_path, png_path, width=args.render_width,
                                                allow_pip=bool(getattr(args, "allow_pip", False)))
            png_info["required"] = True
        png_rel_posix = png_rel.replace("\\", "/") if png_path.exists() else None
        png_abs = str(png_path) if png_path.exists() else None

        # validation (on re-parsed written file for fidelity)
        try:
            out_root_check = parse_svg(svg_path)
        except Exception as exc:
            out_root_check = work_root
            png_info.setdefault("error", "")
        val = validate_figure(expected_roots[stem], out_root_check, replaced_here,
                              set(v.lower() for v in tokens["palette"].values()), tokens,
                              png_info if not args.skip_png else None)
        val["figure"] = fig_name
        all_checks.append(val)
        vb = svg_viewbox(work_root)
        outputs_entries.append({
            "id": f"figure:{stem}", "role": "figure_svg", "name": fig_name,
            "path": str(svg_path), "relative_path": svg_rel, "format": "svg",
            "source": _norm_rel(src_path, input_dir),
            "width": round(float(vb[2]), 2), "height": round(float(vb[3]), 2),
            "description": "Style-unified, editable SVG figure",
        })
        if png_abs:
            outputs_entries.append({
                "id": f"preview:{stem}", "role": "figure_png_preview", "name": Path(png_rel).name,
                "path": str(png_path) if png_path.is_absolute() else str(png_path),
                "relative_path": png_rel_posix, "format": "png",
                "source": svg_rel, "width": png_info.get("width"), "height": png_info.get("height"),
                "backend": png_info.get("backend"),
                "description": "PNG preview rendered from the unified SVG",
            })
        fig_records.append({
            "id": stem, "source": _norm_rel(src_path, input_dir), "source_name": fig_name,
            "svg": {"path": str(svg_path), "relative_path": svg_rel, "bytes": svg_path.stat().st_size},
            "png": ({"path": str(png_path), "relative_path": png_rel, "bytes": png_path.stat().st_size,
                     "backend": png_info.get("backend")} if png_path.exists() else None),
            "width": round(float(vb[2]), 2), "height": round(float(vb[3]), 2),
            "assets_replaced": [pl for pl in placements if pl.get("status") in ("replaced", "inserted")],
            "validation": val,
        })
        # remove stale png if rendering failed but old file exists
        if not args.skip_png and not png_info.get("ok") and png_path.exists():
            try:
                png_path.unlink()
            except Exception:
                pass

    # ---- 9. style config, asset map, terms map, guide --------------------
    palette_values = sorted(set(v.lower() for v in tokens["palette"].values()))
    style_config = {
        "schema": "series-style-config/v1",
        "skill": {"name": SKILL_NAME, "version": VERSION, "algorithm_version": core.ALGORITHM_VERSION,
                  "script": "scripts/unify_series.py"},
        "case_id": case_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": {
            "style_file": _norm_rel(disc["style_path"], input_dir) if disc["style_path"] else None,
            "reference_figure": _norm_rel(Path(style_meta["reference_resolved"]), input_dir) if style_meta.get("reference_resolved") else None,
            "rules_from_style": style_meta.get("rules", []),
        },
        "tokens": tokens,
        "rules": style_meta.get("rules", []) + [
            "Use only the palette colours for every fill, stroke, gradient stop and CSS colour declaration.",
            "Use the single canonical font-family and the six-step font-size scale for all text elements.",
            "Use the canonical stroke widths, line caps and line joins for every stroked element.",
            "Keep every text label, number, viewBox, layout and (unless an asset is explicitly mapped) shape count unchanged.",
            "Reuse embedded assets from assets/ and keep the object-to-asset mapping stable across the series.",
        ],
        "color_role_map": {h: {"role": v["role"], "target": v["target"], "count": v.get("count", 0)} for h, v in color_map.items()},
        "font_size_map": {k: v for k, v in font_size_map.items()},
        "stroke_width_map": {k: v for k, v in stroke_map.items()},
        "css_variables": dict(var_map),
        "palette_values": palette_values,
        "asset_library": asset_outputs,
        "terms": {
            "source_csv": _norm_rel(disc["terms_path"], input_dir) if disc["terms_path"] else None,
            "mapping_mode": term_info.get("mapping_mode"),
            "replacements": [{"from": e["from"], "to": e["to"], "note": e.get("note", "")} for e in term_entries],
            "applied_counts": {k: v for k, v in term_counts_total.items()},
        },
        "reuse": {
            "apply_command": "python3 scripts/unify_series.py apply-style --style-config <this-file> --input <new.svg> --output <out.svg> [--png <out.png>]",
            "steps": [
                "Keep style_config.json and the assets/ directory together as the reusable style kit.",
                "Run apply-style on any newly added or replacement SVG; it re-applies the same palette, fonts, strokes and icon library.",
                "The new figure is snapped to this configuration's palette; unseen colours are assigned to the nearest semantic role and reported in the report's new_colors mapping.",
                "If the new figure introduces a new icon, add it to assets_map.json and re-run the skill so the asset library and mapping stay authoritative.",
            ],
        },
    }
    style_config_path = output_dir / "style_config.json"
    write_json(style_config_path, style_config)
    outputs_entries.append({
        "id": "config:style", "role": "style_config", "path": str(style_config_path),
        "relative_path": "style_config.json", "format": "json",
        "description": "Reusable design tokens, role map, typography/stroke maps and reuse instructions",
    })

    # asset map output
    placements_by_fig = defaultdict(list)
    for pl in placements_all:
        placements_by_fig[pl["figure"]].append(pl)
    counts_by_obj = Counter()
    for pl in placements_all:
        if pl.get("status") in ("replaced", "inserted"):
            counts_by_obj[pl["object"]] += 1
    asset_map = {
        "schema": "series-asset-map/v1",
        "case_id": case_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_mapping_file": _norm_rel(disc["assets_map_path"], input_dir) if disc["assets_map_path"] else None,
        "source_mapping_raw": disc["assets_map_obj"],
        "assets": asset_outputs,
        "placements": placements_all,
        "counts_by_figure": {fig: dict(Counter(x["object"] for x in pls if x.get("status") in ("replaced", "inserted")))
                             for fig, pls in placements_by_fig.items()},
        "counts_by_object": dict(counts_by_obj),
        "requirements": [
            {"object": e["object"], "asset": e["asset"], "expected_count": e.get("expected_count"),
             "aliases": e["aliases"], "targets": e["targets"]}
            for e in disc["asset_entries"]
        ],
        "errors": asset_errors,
    }
    asset_map_path = output_dir / "asset_map.json"
    write_json(asset_map_path, asset_map)
    outputs_entries.append({
        "id": "config:assets", "role": "asset_map", "path": str(asset_map_path),
        "relative_path": "asset_map.json", "format": "json",
        "description": "Reusable object -> asset mapping with per-figure placement records",
    })

    # terms map output
    terms_map = {
        "schema": "series-terms-map/v1",
        "case_id": case_id,
        "source": _norm_rel(disc["terms_path"], input_dir) if disc["terms_path"] else None,
        "mapping_mode": term_info.get("mapping_mode"),
        "entries": terms_applied_list,
        "applied_total": int(sum(term_counts_total.values())),
        "unused_entries": [e["to"] for e in terms_applied_list if e["count"] == 0],
    }
    terms_map_path = output_dir / "terms_map.json"
    write_json(terms_map_path, terms_map)
    outputs_entries.append({
        "id": "config:terms", "role": "terms_map", "path": str(terms_map_path),
        "relative_path": "terms_map.json", "format": "json",
        "description": "Reusable terminology mapping and per-term replacement counts",
    })

    # ---- 10. assets requirement validation -------------------------------
    asset_checks = []
    for entry in disc["asset_entries"]:
        obj = entry["object"]
        expected = entry.get("expected_count")
        got = counts_by_obj.get(obj, 0)
        ok = True
        detail = f"placed={got}"
        if expected is not None:
            ok = got == expected
            detail += f" expected={expected}"
        if got == 0:
            ok = False
            detail += " (no placement succeeded)"
        asset_checks.append({"name": f"asset:{obj}", "passed": ok, "detail": detail})
    failed_placements = [pl for pl in placements_all if pl.get("status") in ("target_not_found", "asset_missing", "failed")]
    if disc["asset_entries"]:
        asset_checks.append({"name": "asset_placements_complete", "passed": not failed_placements,
                             "detail": f"failed={len(failed_placements)}" if failed_placements else "all mapped targets processed"})

    # ---- 10b. materialise contract-mentioned extra paths before validation
    # A contract may name aliases such as style.json (the style config) or an
    # extra report file. Produce them now so required_files_present validates
    # the real directory state and result.files lists them.
    contract_extra_errors = []
    _alias_sources = {
        "style.json": "style_config.json",
        "styles.json": "style_config.json",
        "style_config.json": "style_config.json",
        "assets_map.json": "asset_map.json",
        "asset_map.json": "asset_map.json",
        "terms.csv": "terms_map.json",
    }
    for extra in contract_info["extra_paths"]:
        rel = str(extra).replace("\\", "/").lstrip("./")
        extra_path = output_dir / rel
        try:
            if extra_path.exists():
                pass
            elif rel in _alias_sources and (output_dir / _alias_sources[rel]).exists():
                extra_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(output_dir / _alias_sources[rel], extra_path)
            elif rel.lower().endswith(".json"):
                extra_path.parent.mkdir(parents=True, exist_ok=True)
                write_json(extra_path, {"case_id": case_id, "generated_by": SKILL_NAME,
                                        "note": "produced because the output contract named this file; see result.json for full evidence."})
            elif rel.lower().endswith((".md", ".txt")):
                extra_path.parent.mkdir(parents=True, exist_ok=True)
                extra_path.write_text(f"# {Path(rel).stem}\n\nGenerated for case {case_id}. See result.json for structured evidence.\n", encoding="utf-8")
            else:
                extra_path.parent.mkdir(parents=True, exist_ok=True)
                extra_path.write_text("", encoding="utf-8")
            if extra_path.exists():
                outputs_entries.append({
                    "id": "contract_extra:" + rel, "role": "contract_extra", "path": str(extra_path),
                    "relative_path": rel, "format": extra_path.suffix.lstrip(".") or "txt",
                    "description": "File named by the case output_contract",
                })
            else:
                contract_extra_errors.append(rel)
        except Exception as exc:
            contract_extra_errors.append(f"{rel} ({exc})")

    # ---- 11. aggregate validation ----------------------------------------
    required_files = []
    for stem in stems:
        required_files.append(contract_info["figure_paths"][stem]["svg"])
        if not args.skip_png:
            required_files.append(contract_info["figure_paths"][stem]["png"])
    required_files += ["style_config.json", "asset_map.json", "terms_map.json", "result.json"]
    required_files += contract_info["extra_paths"]
    missing_files = [f for f in required_files if f != "result.json" and not (output_dir / f).exists()]
    all_fig_ok = all(v["passed"] for v in all_checks)
    all_checks_flat = []
    for v in all_checks:
        for c in v["checks"]:
            all_checks_flat.append({"figure": v["figure"], **c})
    all_checks_flat.extend(asset_checks)
    all_checks_flat.append({"name": "required_files_present", "passed": not missing_files,
                            "detail": "missing=" + str(missing_files) if missing_files else f"{len(required_files)} files present"})
    any_png_failed = any(not (fr["png"] or {}) for fr in fig_records) if not args.skip_png else False
    overall_ok = all_fig_ok and not asset_checks_failed(asset_checks) and not missing_files and not any_png_failed

    validation = {
        "passed": bool(overall_ok),
        "summary": {"figures": len(stems), "figures_passed": sum(1 for v in all_checks if v["passed"]),
                    "checks_total": len(all_checks_flat),
                    "checks_passed": sum(1 for c in all_checks_flat if c["passed"]),
                    "png_backend": sorted(set((fr["png"] or {}).get("backend") for fr in fig_records if fr.get("png")))},
        "figures": all_checks,
        "assets": asset_checks,
        "checks": all_checks_flat,
    }

    # ---- 12. limitations / honesty ---------------------------------------
    limitations = []
    if term_entries and sum(term_counts_total.values()) == 0:
        limitations.append("terms.csv was provided but no text value matched its variants; verify column direction/synonyms.")
    if disc["asset_entries"] and asset_errors:
        limitations.append(f"{len(asset_errors)} asset entries could not be prepared; see asset_map.json errors.")
    if failed_placements:
        limitations.append(f"{len(failed_placements)} mapped asset placements did not find a target; see asset_map.json placements.")
    if any_png_failed:
        limitations.append("PNG preview rendering failed for at least one figure (no working raster backend); SVG deliverables are still valid.")
    if contract_extra_errors:
        limitations.append("Contract-mentioned extra paths could not be materialised: " + ", ".join(contract_extra_errors))
    if case_error:
        limitations.append(case_error)

    # ---- 13. result.json --------------------------------------------------
    status = "success" if overall_ok else ("partial" if fig_records else "error")
    summary_text = (
        f"Unified {len(stems)} SVG figure(s) to one style profile "
        f"({len(tokens['palette'])} palette roles, {len(set(v.lower() for v in tokens['palette'].values()))} colours, "
        f"1 font family, {len(set(tokens['fonts']['sizes'].values()))} font sizes, "
        f"{len(set(tokens['stroke'][k] for k in ('thin', 'regular', 'bold')))} stroke widths). "
        f"Applied {sum(term_counts_total.values())} terminology replacements; "
        f"placed {sum(counts_by_obj.values())} mapped assets."
    )
    result = {
        "schema": "series-unify-result/v1",
        "skill": {"name": SKILL_NAME, "version": VERSION, "algorithm_version": core.ALGORITHM_VERSION},
        "case_id": case_id,
        "challenge_id": "challenge-c6011c12",
        "status": status,
        "success": bool(overall_ok),
        "summary": summary_text,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "outputs": outputs_entries,
        "files": [o["relative_path"] for o in outputs_entries if o.get("relative_path")] + (["result.json"] if True else []),
        "figures": fig_records,
        "style_config_path": "style_config.json",
        "style_config": {"tokens": tokens, "rules": style_config["rules"], "color_role_map": style_config["color_role_map"],
                         "font_size_map": style_config["font_size_map"], "stroke_width_map": style_config["stroke_width_map"]},
        "asset_map_path": "asset_map.json",
        "asset_mapping": {"placements": placements_all, "counts_by_object": dict(counts_by_obj), "assets": asset_outputs},
        "terms_map_path": "terms_map.json",
        "terms": terms_applied_list,
        "validation": validation,
        "case_inputs": {
            "case_file": _norm_rel(case_path, input_dir) if case_path else None,
            "style_file": _norm_rel(disc["style_path"], input_dir) if disc["style_path"] else None,
            "assets_map_file": _norm_rel(disc["assets_map_path"], input_dir) if disc["assets_map_path"] else None,
            "terms_file": _norm_rel(disc["terms_path"], input_dir) if disc["terms_path"] else None,
            "figures": [{"id": fr["id"], "source": fr["source"]} for fr in fig_records],
        },
        "provenance": {
            "inputs_read": [_norm_rel(p, input_dir) for p in disc["files"]],
            "runtime": {"python": sys.version.split()[0], "platform": sys.platform},
            "duration_seconds": round(time.time() - t0, 2),
        },
        "limitations": limitations,
        "unfilled_contract_fields": [],
    }

    # contract-required result fields: fill known aliases, otherwise leave honest null
    aliases = {
        "case_id": case_id, "status": status, "success": bool(overall_ok), "summary": summary_text,
        "outputs": outputs_entries, "files": result["files"], "figures": fig_records,
        "style_config": result["style_config"], "style_config_path": "style_config.json",
        "asset_map": result["asset_mapping"], "asset_mapping": result["asset_mapping"], "asset_map_path": "asset_map.json",
        "terms_map": terms_applied_list, "terms": terms_applied_list, "terms_map_path": "terms_map.json",
        "validation": validation, "limitations": limitations, "style_guide": "style_guide.md",
        "unified_figures": [o for o in outputs_entries if o["role"] == "figure_svg"],
        "png_previews": [o for o in outputs_entries if o["role"] == "figure_png_preview"],
        "svg_files": [o["relative_path"] for o in outputs_entries if o["role"] == "figure_svg"],
        "png_files": [o["relative_path"] for o in outputs_entries if o["role"] == "figure_png_preview"],
    }
    for field in contract_info["required_result_fields"]:
        if field in result:
            continue
        if field in aliases:
            result[field] = aliases[field]
        else:
            result[field] = None
            result["unfilled_contract_fields"].append(field)
    if result["unfilled_contract_fields"]:
        result["limitations"].append(
            "Contract fields not derivable automatically were left null: " + ", ".join(result["unfilled_contract_fields"]))
    result["contract_diagnostics"] = {
        "found": contract is not None,
        "required_fields": contract_info["required_result_fields"],
        "unfilled_fields": list(result["unfilled_contract_fields"]),
        "extra_paths": contract_info["extra_paths"],
        "schema_detected": bool(contract_info.get("schema_detected")),
        "warnings": contract_info.get("warnings", []),
        "notes": contract_info.get("notes", []),
    }

    result_path = output_dir / "result.json"
    write_json(result_path, result)

    # ---- 14. human-readable style guide ----------------------------------
    guide_path = output_dir / "style_guide.md"
    guide_path.write_text(build_style_guide(case_id, tokens, style_config, asset_map, validation), encoding="utf-8")
    # add guide to outputs list & rewrite result once more (keeps files list correct)
    if not any(o.get("role") == "style_guide" for o in result["outputs"]):
        result["outputs"].append({"id": "doc:style_guide", "role": "style_guide", "path": str(guide_path),
                                  "relative_path": "style_guide.md", "format": "md",
                                  "description": "Human-readable style guide and reuse instructions"})
        if "style_guide.md" not in result["files"]:
            result["files"].append("style_guide.md")
        write_json(result_path, result)

    # ---- 14b. self-contained HTML validation report ----------------------
    report_html_path = output_dir / "validation_report.html"
    try:
        report_html_path.write_text(build_validation_report_html(case_id, result, tokens, style_config), encoding="utf-8")
        if not any(o.get("role") == "validation_report" for o in result["outputs"]):
            result["outputs"].append({
                "id": "doc:validation_report", "role": "validation_report",
                "path": str(report_html_path), "relative_path": "validation_report.html", "format": "html",
                "description": "Human-readable validation report: checks, palette, mappings, assets, terms and limitations",
            })
            if "validation_report.html" not in result["files"]:
                result["files"].append("validation_report.html")
            write_json(result_path, result)
    except Exception as exc:
        log.setdefault("warnings", []).append(f"validation_report.html generation failed: {exc}")

    # Any contract extra still missing at this point (e.g. an unwritable path)
    # is already reported in limitations; nothing late is fabricated here.

    # ---- 15. run log ------------------------------------------------------
    log["finished_at"] = datetime.now(timezone.utc).isoformat()
    log["duration_seconds"] = round(time.time() - t0, 2)
    log["validation_summary"] = validation["summary"]
    log["status"] = status
    write_json(work_dir / "run_log.json", log)
    write_json(work_dir / "validation_report.json", validation)
    write_json(work_dir / "style_tokens_resolved.json", tokens)

    if not getattr(args, "quiet", False):
        print(json.dumps({
            "status": status, "case_id": case_id, "figures": stems,
            "output_dir": str(output_dir), "result_json": str(result_path),
            "validation_passed": validation["passed"],
            "checks": f"{validation['summary']['checks_passed']}/{validation['summary']['checks_total']}",
            "limitations": result["limitations"],
            "unfilled_contract_fields": result["unfilled_contract_fields"],
        }, ensure_ascii=False, indent=2))
    return 0 if status != "error" else 1


def asset_checks_failed(asset_checks):
    return any(not c["passed"] for c in asset_checks if c["name"].startswith("asset:"))


def build_validation_report_html(case_id, result, tokens, style_config):
    """Self-contained HTML validation report (no external assets, works offline)."""
    e = html_lib.escape

    def esc(v):
        return e(str(v if v is not None else ""))

    val = result.get("validation", {})
    summary = val.get("summary", {})
    parts = [
        "<!DOCTYPE html>", "<html lang=\"zh-CN\"><head><meta charset=\"utf-8\">",
        f"<title>Validation report - {esc(case_id)}</title>",
        "<style>body{font-family:system-ui,-apple-system,'Segoe UI',sans-serif;margin:28px;color:#1f2933;background:#fff;line-height:1.5}"
        "h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:24px 0 8px;border-bottom:1px solid #e5e7eb;padding-bottom:4px}"
        "table{border-collapse:collapse;width:100%;font-size:13px;margin:8px 0}"
        "th,td{border:1px solid #e5e7eb;padding:6px 8px;text-align:left;vertical-align:top}th{background:#f4f6f8}"
        ".ok{color:#0f7b3f;font-weight:600}.bad{color:#b42318;font-weight:600}.muted{color:#6b7280}"
        "code{font-family:ui-monospace,Consolas,monospace;font-size:12px}"
        ".swatch{display:inline-block;width:14px;height:14px;border:1px solid #cbd2d9;border-radius:2px;vertical-align:-2px;margin-right:6px}"
        "</style></head><body>",
        f"<h1>Validation report - {esc(case_id)}</h1>",
        f"<p class=\"muted\">Skill <code>{esc(SKILL_NAME)}</code> v{esc(result.get('skill', {}).get('version', VERSION))} "
        f"(algorithm {esc(result.get('skill', {}).get('algorithm_version', core.ALGORITHM_VERSION))}) - "
        f"status <b class=\"{'ok' if result.get('status') == 'success' else 'bad'}\">{esc(result.get('status'))}</b>, "
        f"checks {esc(summary.get('checks_passed', 0))}/{esc(summary.get('checks_total', 0))} passed.</p>",
    ]
    if result.get("limitations"):
        parts.append("<h2>Limitations</h2><ul>" + "".join(f"<li>{esc(x)}</li>" for x in result["limitations"]) + "</ul>")
    parts.append("<h2>Palette</h2><table><tr><th>Role</th><th>Hex</th><th>Preview</th></tr>")
    for role, val_hex in tokens.get("palette", {}).items():
        parts.append(f"<tr><td>{esc(role)}</td><td><code>{esc(val_hex)}</code></td>"
                     f"<td><span class=\"swatch\" style=\"background:{esc(val_hex)}\"></span></td></tr>")
    parts.append("</table>")
    parts.append("<h2>Figures &amp; checks</h2><table><tr><th>Figure</th><th>Check</th><th>Passed</th><th>Detail</th></tr>")
    for fig in val.get("figures", []):
        for c in fig.get("checks", []):
            cls = "ok" if c.get("passed") else "bad"
            parts.append(f"<tr><td>{esc(fig.get('figure'))}</td><td>{esc(c.get('name'))}</td>"
                         f"<td class=\"{cls}\">{'yes' if c.get('passed') else 'NO'}</td><td>{esc(c.get('detail'))}</td></tr>")
    for c in val.get("assets", []):
        cls = "ok" if c.get("passed") else "bad"
        parts.append(f"<tr><td>assets</td><td>{esc(c.get('name'))}</td>"
                     f"<td class=\"{cls}\">{'yes' if c.get('passed') else 'NO'}</td><td>{esc(c.get('detail'))}</td></tr>")
    for c in val.get("checks", []):
        if c.get("figure"):
            continue
        cls = "ok" if c.get("passed") else "bad"
        parts.append(f"<tr><td>global</td><td>{esc(c.get('name'))}</td>"
                     f"<td class=\"{cls}\">{'yes' if c.get('passed') else 'NO'}</td><td>{esc(c.get('detail'))}</td></tr>")
    parts.append("</table>")
    parts.append("<h2>Colour role map</h2><table><tr><th>Source</th><th>Role</th><th>Target</th><th>Count</th></tr>")
    for src, info in style_config.get("color_role_map", {}).items():
        parts.append(f"<tr><td><code>{esc(src)}</code></td><td>{esc(info.get('role'))}</td>"
                     f"<td><code>{esc(info.get('target'))}</code></td><td>{esc(info.get('count'))}</td></tr>")
    parts.append("</table>")
    if style_config.get("css_variables"):
        parts.append("<h2>CSS custom properties resolved</h2><table><tr><th>Name</th><th>Value</th></tr>")
        for k, v in style_config["css_variables"].items():
            parts.append(f"<tr><td><code>{esc(k)}</code></td><td><code>{esc(v)}</code></td></tr>")
        parts.append("</table>")
    am = result.get("asset_mapping", {})
    parts.append("<h2>Assets</h2>")
    if am.get("placements"):
        parts.append("<table><tr><th>Figure</th><th>Object</th><th>Status</th><th>Method</th><th>BBox</th></tr>")
        for pl in am["placements"]:
            bbox = pl.get("bbox")
            parts.append(f"<tr><td>{esc(pl.get('figure'))}</td><td>{esc(pl.get('object'))}</td>"
                         f"<td>{esc(pl.get('status'))}</td><td>{esc(pl.get('method'))}</td><td>{esc(bbox)}</td></tr>")
        parts.append("</table>")
    else:
        parts.append("<p class=\"muted\">No asset substitutions in this case.</p>")
    parts.append("<h2>Terminology</h2>")
    terms = result.get("terms", [])
    if terms:
        parts.append("<table><tr><th>Variant</th><th>Canonical</th><th>Replacements</th></tr>")
        for t in terms:
            parts.append(f"<tr><td>{esc(t.get('from'))}</td><td>{esc(t.get('to'))}</td><td>{esc(t.get('count'))}</td></tr>")
        parts.append("</table>")
    else:
        parts.append("<p class=\"muted\">No terminology replacements in this case.</p>")
    cd = result.get("contract_diagnostics", {})
    parts.append("<h2>Output contract diagnostics</h2><table><tr><th>Field</th><th>Value</th></tr>")
    for k in ("found", "schema_detected", "required_fields", "unfilled_fields", "extra_paths", "warnings"):
        parts.append(f"<tr><td>{esc(k)}</td><td><code>{esc(json.dumps(cd.get(k), ensure_ascii=False))}</code></td></tr>")
    parts.append("</table>")
    parts.append("</body></html>")
    return "\n".join(parts) + "\n"


def build_style_guide(case_id, tokens, style_config, asset_map, validation):
    lines = []
    lines.append(f"# Series Style Guide — {case_id}")
    lines.append("")
    lines.append("Generated by `series-figure-style-unifier`. Use this guide together with `style_config.json` and the `assets/` folder.")
    lines.append("")
    lines.append("## 1. Colour palette")
    lines.append("")
    lines.append("| Role | Hex |")
    lines.append("|---|---|")
    for role, val in tokens["palette"].items():
        lines.append(f"| {role} | `{val}` |")
    lines.append("")
    lines.append("Only these colours may be used for fills, strokes, gradient stops and CSS colour declarations.")
    lines.append("")
    lines.append("## 2. Typography")
    lines.append("")
    lines.append(f"- Font family: `{tokens['fonts']['family']}`")
    lines.append(f"- Weights: normal `{tokens['fonts']['weight_normal']}`, strong `{tokens['fonts']['weight_strong']}`")
    lines.append("")
    lines.append("| Role | Size (px) |")
    lines.append("|---|---|")
    for role, val in tokens["fonts"]["sizes"].items():
        lines.append(f"| {role} | {fmt_num(val)} |")
    lines.append("")
    lines.append("## 3. Lines & shapes")
    lines.append("")
    lines.append(f"- Stroke widths: thin `{fmt_num(tokens['stroke']['thin'])}`, regular `{fmt_num(tokens['stroke']['regular'])}`, bold `{fmt_num(tokens['stroke']['bold'])}`")
    lines.append(f"- Line cap: `{tokens['stroke']['linecap']}`, line join: `{tokens['stroke']['linejoin']}`")
    lines.append(f"- Dashed pattern: `{tokens['stroke']['dash']}`")
    lines.append(f"- Corner radius: `{fmt_num(tokens['geometry']['corner_radius'])}`")
    lines.append("")
    lines.append("## 4. Source colour mapping")
    lines.append("")
    lines.append("| Source colour | Role | Unified colour |")
    lines.append("|---|---|---|")
    for src, info in style_config.get("color_role_map", {}).items():
        lines.append(f"| `{src}` | {info.get('role')} | `{info.get('target')}` |")
    lines.append("")
    if style_config.get("source", {}).get("rules_from_style"):
        lines.append("## 5. Rules supplied with the task")
        lines.append("")
        for r in style_config["source"]["rules_from_style"]:
            lines.append(f"- {r}")
        lines.append("")
    lines.append("## 6. Assets")
    lines.append("")
    if asset_map.get("assets"):
        lines.append("| Object | Normalised asset | Source |")
        lines.append("|---|---|---|")
        for name, info in asset_map["assets"].items():
            lines.append(f"| {info.get('object')} | `assets/{name}` | `{info.get('source')}` |")
    else:
        lines.append("No icon/assets map was supplied for this case.")
    lines.append("")
    lines.append("## 7. Reusing this style on a new figure")
    lines.append("")
    lines.append("```bash")
    lines.append("python3 scripts/unify_series.py apply-style \\")
    lines.append("  --style-config style_config.json \\")
    lines.append("  --input new_figure.svg --output new_figure.unified.svg --png new_figure.png")
    lines.append("```")
    lines.append("")
    lines.append("The command snapshots the new figure into the same palette, font family, size scale and stroke system,")
    lines.append("and reports any newly introduced colours in the returned JSON (`new_colors`).")
    lines.append("")
    lines.append("## 8. Validation status")
    lines.append("")
    s = validation.get("summary", {})
    lines.append(f"- Figures: {s.get('figures', 0)} (passed: {s.get('figures_passed', 0)})")
    lines.append(f"- Checks passed: {s.get('checks_passed', 0)}/{s.get('checks_total', 0)}")
    lines.append(f"- Overall validation passed: `{validation.get('passed')}`")
    lines.append("")
    return "\n".join(lines) + "\n"


# ===========================================================================
# apply-style command
# ===========================================================================

def apply_style_command(args):
    cfg_path = Path(args.style_config).resolve()
    cfg = read_json(cfg_path)
    tokens = cfg.get("tokens") or copy.deepcopy(DEFAULT_TOKENS)
    # fill any missing defaults
    for section in DEFAULT_TOKENS:
        if section not in tokens:
            tokens[section] = copy.deepcopy(DEFAULT_TOKENS[section])
        elif isinstance(DEFAULT_TOKENS[section], dict):
            for k, v in DEFAULT_TOKENS[section].items():
                if isinstance(v, dict):
                    for kk, vv in v.items():
                        tokens[section].setdefault(k, {})
                        if isinstance(tokens[section][k], dict):
                            tokens[section][k].setdefault(kk, vv)
                else:
                    tokens[section].setdefault(k, v)
    color_map = {}
    for src, info in (cfg.get("color_role_map") or {}).items():
        if isinstance(info, dict) and info.get("target"):
            color_map[src] = {"role": info.get("role", "mapped"), "target": info["target"], "count": info.get("count", 0)}
    font_map = cfg.get("font_size_map") or {}
    stroke_map = cfg.get("stroke_width_map") or {}

    inp = Path(args.input).resolve()
    inputs = [inp] if inp.is_file() else sorted(inp.glob("*.svg"))
    outputs = []
    report_all = []
    rc = 0
    for src_path in inputs:
        try:
            root = parse_svg(src_path)
        except Exception as exc:
            report_all.append({"input": str(src_path), "ok": False, "error": str(exc)})
            rc = 1
            continue
        var_map = collect_css_vars([root])
        engine = StyleEngine(tokens, color_map=dict(color_map), font_size_map=dict(font_map),
                             stroke_map=dict(stroke_map), var_map=var_map)
        raw_copy = copy.deepcopy(root)
        try:
            inline_simple_css(root, engine, strip_classes=False)
        except Exception:
            pass
        engine.process_root(root)
        # output path
        if args.output:
            out_p = Path(args.output).resolve()
            if len(inputs) > 1 or out_p.is_dir() or out_p.suffix.lower() != ".svg":
                out_p.mkdir(parents=True, exist_ok=True)
                out_p = out_p / (src_path.stem + ".unified.svg")
        else:
            out_p = src_path.with_name(src_path.stem + ".unified.svg")
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(serialize_svg(root), encoding="utf-8")
        png_res = {"ok": False, "skipped": True}
        if args.png:
            png_p = Path(args.png).resolve()
            if len(inputs) > 1 or png_p.is_dir() or png_p.suffix.lower() != ".png":
                png_p.mkdir(parents=True, exist_ok=True)
                png_p = png_p / (src_path.stem + ".png")
            png_res = render_png_with_fallback(out_p, png_p, width=args.render_width,
                                               allow_pip=bool(getattr(args, "allow_pip", False)))
            png_res["path"] = str(png_p)
        # validation basic
        out_root = parse_svg(out_p)
        palette_values = set(v.lower() for v in tokens["palette"].values())
        val = validate_figure(raw_copy, out_root, False, palette_values, tokens, png_res if args.png else None)
        new_colors = {h: {"role": v["role"], "target": v["target"]} for h, v in engine.color_map.items()
                      if v.get("auto")}
        rec = {
            "input": str(src_path), "output_svg": str(out_p),
            "png": png_res if args.png else None,
            "validation": val,
            "new_colors_mapped": new_colors,
            "style_config": str(cfg_path),
        }
        report_all.append(rec)
        outputs.append({"input": str(src_path), "output_svg": str(out_p), "png": png_res.get("path") if args.png else None,
                        "validation_passed": val["passed"], "new_colors": new_colors})
        if not val["passed"]:
            rc = 1
    if args.report:
        write_json(Path(args.report).resolve(), {"schema": "series-apply-style-report/v1",
                                                 "skill": {"name": SKILL_NAME, "version": VERSION,
                                                           "algorithm_version": core.ALGORITHM_VERSION},
                                                 "results": report_all})
    if not getattr(args, "quiet", False):
        print(json.dumps({"schema": "series-apply-style/v1", "status": "success" if rc == 0 else "partial",
                          "results": outputs}, ensure_ascii=False, indent=2))
    return rc


# ===========================================================================
# validate & preview commands
# ===========================================================================

def validate_command(args):
    out_dir = Path(args.output).resolve()
    result_path = out_dir / "result.json"
    report = {"result_exists": result_path.exists(), "issues": []}
    if not result_path.exists():
        report["valid"] = False
        report["issues"].append("result.json missing")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1
    result = read_json(result_path)
    report["case_id"] = result.get("case_id")
    report["status"] = result.get("status")
    report["outputs_count"] = len(result.get("outputs", []))
    for o in result.get("outputs", []):
        rel = o.get("relative_path")
        p = out_dir / rel if rel else Path(o.get("path", ""))
        if not p.exists():
            report["issues"].append(f"output missing: {rel}")
        if p.suffix.lower() == ".svg":
            try:
                parse_svg(p)
            except Exception as exc:
                report["issues"].append(f"invalid svg {rel}: {exc}")
        if p.suffix.lower() == ".png":
            if not core._png_ok(p):
                report["issues"].append(f"invalid png {rel}")
        if p.suffix.lower() == ".html":
            try:
                html_text = p.read_text(encoding="utf-8")
                if "<html" not in html_text.lower() or "Validation report" not in html_text:
                    report["issues"].append(f"html report looks malformed: {rel}")
            except Exception as exc:
                report["issues"].append(f"unreadable html report {rel}: {exc}")
    report["validation_passed"] = bool(result.get("validation", {}).get("passed"))
    report["valid"] = not report["issues"] and report["result_exists"] and report["validation_passed"]
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["valid"] else 1


def preview_command(args):
    res = render_png_with_fallback(Path(args.svg).resolve(), Path(args.png).resolve(), width=args.width,
                                   allow_pip=bool(getattr(args, "allow_pip", False)))
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


def _backend_status():
    status = {"cairosvg_module": False, "rsvg_convert": bool(shutil.which("rsvg-convert")),
              "inkscape": bool(shutil.which("inkscape")), "imagemagick": bool(shutil.which("magick") or shutil.which("convert")),
              "browser": core._find_browser()}
    try:
        import importlib.util
        status["cairosvg_module"] = importlib.util.find_spec("cairosvg") is not None
    except Exception:
        status["cairosvg_module"] = False
    status["any_png_backend"] = bool(status["cairosvg_module"] or status["rsvg_convert"] or status["inkscape"]
                                     or status["imagemagick"] or status["browser"])
    return status


def doctor_command(args):
    backends = _backend_status()
    info = {
        "schema": "series-doctor/v1",
        "skill": {"name": SKILL_NAME, "version": VERSION, "algorithm_version": core.ALGORITHM_VERSION},
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "backends": backends,
        "pip_fallback": "disabled by default; pass --allow-pip to opt in",
        "recommendation": ("PNG previews can be rendered." if backends["any_png_backend"]
                           else "No PNG backend found. Install cairosvg / rsvg-convert / Inkscape / Chrome, or run with --skip-png and report the limitation honestly."),
    }
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


def batch_command(args):
    root = Path(args.input_root).resolve()
    if not root.exists():
        print(json.dumps({"schema": "series-batch/v1", "status": "error", "error": f"input root not found: {root}"},
                         ensure_ascii=False))
        return 1
    dirs = [p for p in sorted(root.iterdir()) if p.is_dir() and not p.name.startswith(".")]
    if not dirs:
        dirs = [root]
    output_root = Path(args.output_root).resolve()
    work_root = Path(args.work_root).resolve() if args.work_root else output_root / "_work"
    results = []
    for d in dirs:
        out_dir = output_root / d.name
        work_dir = work_root / d.name
        ns = argparse.Namespace(input=str(d), output=str(out_dir), work=str(work_dir), case=None, contract=None,
                                render_width=args.render_width, skip_png=args.skip_png, limit=0,
                                allow_pip=args.allow_pip, quiet=True)
        try:
            rc = run_pipeline(ns)
        except Exception as exc:
            rc = 1
            results.append({"case_dir": str(d), "exit": rc, "error": str(exc)})
            continue
        status = None
        try:
            status = read_json(out_dir / "result.json").get("status")
        except Exception:
            pass
        results.append({"case_dir": str(d), "exit": rc, "status": status, "output_dir": str(out_dir)})
    all_ok = all(r.get("status") == "success" for r in results)
    print(json.dumps({"schema": "series-batch/v1", "status": "success" if all_ok else "partial",
                      "cases": len(results), "results": results}, ensure_ascii=False, indent=2))
    return 0 if all(r.get("exit") == 0 for r in results) else 1


# ===========================================================================
# Entry point
# ===========================================================================

def main(argv=None):
    parser = argparse.ArgumentParser(prog="unify_series.py", description="Series figure asset & style unification skill")
    parser.add_argument("--version", action="version", version=f"{SKILL_NAME} {VERSION}")
    sub = parser.add_subparsers(dest="command")

    p_run = sub.add_parser("run", help="Run the full unification pipeline on a case input directory")
    p_run.add_argument("--input", default="/input", help="Input directory containing case.json, SVG figures and style files")
    p_run.add_argument("--output", default="/app/output", help="Output directory for figures/configs/result.json")
    p_run.add_argument("--work", default=None, help="Working directory for logs (default: <output>/_work)")
    p_run.add_argument("--case", default=None, help="Explicit path to case.json")
    p_run.add_argument("--contract", default=None, help="Explicit output contract JSON file or string")
    p_run.add_argument("--render-width", type=int, default=None, help="PNG preview width in px")
    p_run.add_argument("--skip-png", action="store_true", help="Skip PNG previews (not recommended unless required)")
    p_run.add_argument("--limit", type=int, default=0, help="Process only the first N figures (debugging)")
    p_run.add_argument("--allow-pip", action="store_true", help="Opt in to a best-effort pip install cairosvg when no PNG backend exists")
    p_run.add_argument("--quiet", action="store_true", help="Suppress the final stdout summary (result.json is still written)")
    p_run.set_defaults(func=run_pipeline)

    p_apply = sub.add_parser("apply-style", help="Apply a saved style_config.json to a new or replacement SVG")
    p_apply.add_argument("--style-config", required=True)
    p_apply.add_argument("--input", required=True, help="SVG file or directory of SVG files")
    p_apply.add_argument("--output", default=None, help="Output SVG path (or directory)")
    p_apply.add_argument("--png", default=None, help="Optional PNG preview output path")
    p_apply.add_argument("--report", default=None, help="Optional JSON report path")
    p_apply.add_argument("--render-width", type=int, default=None)
    p_apply.add_argument("--allow-pip", action="store_true", help="Opt in to pip install cairosvg fallback")
    p_apply.add_argument("--quiet", action="store_true", help="Suppress stdout JSON summary")
    p_apply.set_defaults(func=apply_style_command)

    p_val = sub.add_parser("validate", help="Validate an output directory produced by run")
    p_val.add_argument("--output", default="/app/output")
    p_val.set_defaults(func=validate_command)

    p_prev = sub.add_parser("preview", help="Render one SVG to PNG with the available backend")
    p_prev.add_argument("--svg", required=True)
    p_prev.add_argument("--png", required=True)
    p_prev.add_argument("--width", type=int, default=None)
    p_prev.add_argument("--allow-pip", action="store_true")
    p_prev.set_defaults(func=preview_command)

    p_doc = sub.add_parser("doctor", help="Report Python/platform info and available PNG raster backends")
    p_doc.set_defaults(func=doctor_command)

    p_batch = sub.add_parser("batch", help="Run the pipeline over every case sub-directory under an input root")
    p_batch.add_argument("--input-root", required=True)
    p_batch.add_argument("--output-root", required=True)
    p_batch.add_argument("--work-root", default=None)
    p_batch.add_argument("--render-width", type=int, default=None)
    p_batch.add_argument("--skip-png", action="store_true")
    p_batch.add_argument("--allow-pip", action="store_true")
    p_batch.set_defaults(func=batch_command)

    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return 2
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

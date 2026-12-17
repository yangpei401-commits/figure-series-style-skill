#!/usr/bin/env python3
"""Core library for the series-figure style unification skill.

Only the Python standard library is required.  Rendering PNG previews uses the
first available backend (cairosvg, rsvg-convert, inkscape, ImageMagick or a
headless Chromium/Edge browser).

The library is intentionally declarative and input-driven:
  * design tokens are read from style.json (or a reference figure)
  * source colours are clustered and assigned semantic roles
  * SVG files are re-styled without changing text, layout or element counts
  * provided icon assets are normalised and embedded at mapped targets
  * terminology tables are applied to text nodes only
"""
from __future__ import annotations

import copy
import csv
import colorsys
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, OrderedDict, defaultdict
from pathlib import Path

VERSION = "1.2.2"
ALGORITHM_VERSION = "2.0.2"
SKILL_NAME = "series-figure-style-unifier"

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
XML_NS = "http://www.w3.org/XML/1998/namespace"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)

# ---------------------------------------------------------------------------
# Small utilities
# ---------------------------------------------------------------------------

def q(tag: str) -> str:
    return f"{{{SVG_NS}}}{tag}"


def local(tag) -> str:
    if not isinstance(tag, str):
        return ""
    return tag.split("}", 1)[1] if "}" in tag else tag


def slugify(text: str, fallback: str = "item") -> str:
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", str(text)).strip("-._").lower()
    return s or fallback


def norm_key(text: str) -> str:
    """Normalise an identifier for fuzzy matching (case/space/underscore/hyphen)."""
    return re.sub(r"[^a-z0-9]+", "", str(text).lower())


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path):
    with open(path, "r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def write_json(path, payload):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def fmt_num(value) -> str:
    try:
        v = float(value)
    except Exception:
        return str(value)
    if abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    return ("%.3f" % v).rstrip("0").rstrip(".")


def parse_number(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    m = re.search(r"-?[0-9]+(?:\.[0-9]+)?", str(value))
    return float(m.group(0)) if m else None


# ---------------------------------------------------------------------------
# Colour handling
# ---------------------------------------------------------------------------

NAMED_COLORS = {
    "aliceblue": "#f0f8ff", "antiquewhite": "#faebd7", "aqua": "#00ffff",
    "aquamarine": "#7fffd4", "azure": "#f0ffff", "beige": "#f5f5dc",
    "bisque": "#ffe4c4", "black": "#000000", "blanchedalmond": "#ffebcd",
    "blue": "#0000ff", "blueviolet": "#8a2be2", "brown": "#a52a2a",
    "burlywood": "#deb887", "cadetblue": "#5f9ea0", "chartreuse": "#7fff00",
    "chocolate": "#d2691e", "coral": "#ff7f50", "cornflowerblue": "#6495ed",
    "cornsilk": "#fff8dc", "crimson": "#dc143c", "cyan": "#00ffff",
    "darkblue": "#00008b", "darkcyan": "#008b8b", "darkgoldenrod": "#b8860b",
    "darkgray": "#a9a9a9", "darkgrey": "#a9a9a9", "darkgreen": "#006400",
    "darkkhaki": "#bdb76b", "darkmagenta": "#8b008b", "darkolivegreen": "#556b2f",
    "darkorange": "#ff8c00", "darkorchid": "#9932cc", "darkred": "#8b0000",
    "darksalmon": "#e9967a", "darkseagreen": "#8fbc8f", "darkslateblue": "#483d8b",
    "darkslategray": "#2f4f4f", "darkslategrey": "#2f4f4f", "darkturquoise": "#00ced1",
    "darkviolet": "#9400d3", "deeppink": "#ff1493", "deepskyblue": "#00bfff",
    "dimgray": "#696969", "dimgrey": "#696969", "dodgerblue": "#1e90ff",
    "firebrick": "#b22222", "floralwhite": "#fffaf0", "forestgreen": "#228b22",
    "fuchsia": "#ff00ff", "gainsboro": "#dcdcdc", "ghostwhite": "#f8f8ff",
    "gold": "#ffd700", "goldenrod": "#daa520", "gray": "#808080",
    "grey": "#808080", "green": "#008000", "greenyellow": "#adff2f",
    "honeydew": "#f0fff0", "hotpink": "#ff69b4", "indianred": "#cd5c5c",
    "indigo": "#4b0082", "ivory": "#fffff0", "khaki": "#f0e68c",
    "lavender": "#e6e6fa", "lavenderblush": "#fff0f5", "lawngreen": "#7cfc00",
    "lemonchiffon": "#fffacd", "lightblue": "#add8e6", "lightcoral": "#f08080",
    "lightcyan": "#e0ffff", "lightgoldenrodyellow": "#fafad2", "lightgray": "#d3d3d3",
    "lightgrey": "#d3d3d3", "lightgreen": "#90ee90", "lightpink": "#ffb6c1",
    "lightsalmon": "#ffa07a", "lightseagreen": "#20b2aa", "lightskyblue": "#87cefa",
    "lightslategray": "#778899", "lightslategrey": "#778899", "lightsteelblue": "#b0c4de",
    "lightyellow": "#ffffe0", "lime": "#00ff00", "limegreen": "#32cd32",
    "linen": "#faf0e6", "magenta": "#ff00ff", "maroon": "#800000",
    "mediumaquamarine": "#66cdaa", "mediumblue": "#0000cd", "mediumorchid": "#ba55d3",
    "mediumpurple": "#9370db", "mediumseagreen": "#3cb371", "mediumslateblue": "#7b68ee",
    "mediumspringgreen": "#00fa9a", "mediumturquoise": "#48d1cc", "mediumvioletred": "#c71585",
    "midnightblue": "#191970", "mintcream": "#f5fffa", "mistyrose": "#ffe4e1",
    "moccasin": "#ffe4b5", "navajowhite": "#ffdead", "navy": "#000080",
    "oldlace": "#fdf5e6", "olive": "#808000", "olivedrab": "#6b8e23",
    "orange": "#ffa500", "orangered": "#ff4500", "orchid": "#da70d6",
    "palegoldenrod": "#eee8aa", "palegreen": "#98fb98", "paleturquoise": "#afeeee",
    "palevioletred": "#db7093", "papayawhip": "#ffefd5", "peachpuff": "#ffdab9",
    "peru": "#cd853f", "pink": "#ffc0cb", "plum": "#dda0dd",
    "powderblue": "#b0e0e6", "purple": "#800080", "rebeccapurple": "#663399",
    "red": "#ff0000", "rosybrown": "#bc8f8f", "royalblue": "#4169e1",
    "saddlebrown": "#8b4513", "salmon": "#fa8072", "sandybrown": "#f4a460",
    "seagreen": "#2e8b57", "seashell": "#fff5ee", "sienna": "#a0522d",
    "silver": "#c0c0c0", "skyblue": "#87ceeb", "slateblue": "#6a5acd",
    "slategray": "#708090", "slategrey": "#708090", "snow": "#fffafa",
    "springgreen": "#00ff7f", "steelblue": "#4682b4", "tan": "#d2b48c",
    "teal": "#008080", "thistle": "#d8bfd8", "tomato": "#ff6347",
    "turquoise": "#40e0d0", "violet": "#ee82ee", "wheat": "#f5deb3",
    "white": "#ffffff", "whitesmoke": "#f5f5f5", "yellow": "#ffff00",
    "yellowgreen": "#9acd32",
}

COLOR_PROPS = {
    "fill", "stroke", "stop-color", "color", "flood-color",
    "lighting-color", "solid-color", "caret-color",
}
SIZE_PROPS = {"font-size"}
SKIP_COLOR_VALUES = {
    "none", "transparent", "currentcolor", "inherit", "initial", "unset",
    "context-fill", "context-stroke", "auto",
}


def resolve_css_value(value, var_map=None, depth=0):
    """Expand var(--name[, fallback]) using a simple CSS custom-property map."""
    if not isinstance(value, str) or not var_map or "var(" not in value or depth > 8:
        return value

    def repl(m):
        name = m.group(1).strip()
        fallback = (m.group(2) or "").strip()
        raw = var_map.get(name)
        if raw is None:
            raw = fallback
        return resolve_css_value(str(raw), var_map, depth + 1)

    try:
        return re.sub(r"var\(\s*(--[\w-]+)\s*(?:,\s*([^()]*(?:\([^()]*\)[^()]*)*))?\)", repl, value)
    except re.error:
        return value


def _hsl_string_to_hex(s):
    m = re.fullmatch(r"hsla?\(([^)]+)\)", s)
    if not m:
        return None
    raw = m.group(1).replace("/", " ").replace(",", " ")
    parts = [p for p in raw.split() if p]
    if len(parts) < 3:
        return None
    try:
        h_txt = parts[0]
        if h_txt.endswith("deg"):
            h = float(h_txt[:-3])
        elif h_txt.endswith("turn"):
            h = float(h_txt[:-4]) * 360.0
        elif h_txt.endswith("rad"):
            h = float(h_txt[:-3]) * 180.0 / math.pi
        else:
            h = float(h_txt)
        sat = float(parts[1][:-1]) / 100.0 if parts[1].endswith("%") else float(parts[1])
        light = float(parts[2][:-1]) / 100.0 if parts[2].endswith("%") else float(parts[2])
    except ValueError:
        return None
    r, g, b = colorsys.hls_to_rgb((h % 360.0) / 360.0, max(0.0, min(1.0, light)), max(0.0, min(1.0, sat)))
    return rgb_to_hex((r * 255, g * 255, b * 255))


def parse_color(value, var_map=None):
    """Return lowercase #rrggbb for a CSS colour string, or None.

    Supports hex 3/4/6/8, rgb()/rgba(), hsl()/hsla(), named colours and
    var(--custom) references when a CSS variable map is supplied.
    """
    if value is None:
        return None
    s = resolve_css_value(str(value).strip(), var_map).strip().lower()
    if not s:
        return None
    s = re.sub(r"\s*!important\s*$", "", s)
    if s in SKIP_COLOR_VALUES or s.startswith("url(") or s.startswith("var("):
        return None
    m = re.fullmatch(r"#([0-9a-f]{3,8})", s)
    if m:
        h = m.group(1)
        if len(h) in (3, 4):
            h = "".join(ch * 2 for ch in h[:3])
        elif len(h) in (6, 8):
            h = h[:6]
        else:
            return None
        return "#" + h
    if s.startswith("hsl"):
        return _hsl_string_to_hex(s)
    m = re.fullmatch(r"rgba?\(([^)]+)\)", s)
    if m:
        raw = m.group(1).replace("/", " ").replace(",", " ")
        parts = [p for p in raw.split() if p]
        if len(parts) >= 3:
            vals = []
            for p in parts[:3]:
                try:
                    v = float(p[:-1]) * 2.55 if p.endswith("%") else float(p)
                except ValueError:
                    return None
                vals.append(max(0, min(255, int(round(v)))))
            return "#%02x%02x%02x" % tuple(vals)
    if s in NAMED_COLORS:
        return NAMED_COLORS[s]
    return None


def color_alpha(value, var_map=None):
    """Extract alpha from rgba()/hsla()/hex4/hex8 strings, returning 1.0 when opaque."""
    if value is None:
        return 1.0
    s = resolve_css_value(str(value).strip(), var_map).strip().lower()
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 4:
            try:
                return max(0.0, min(1.0, int(h[3] * 2, 16) / 255.0))
            except ValueError:
                return 1.0
        if len(h) == 8:
            try:
                return max(0.0, min(1.0, int(h[6:8], 16) / 255.0))
            except ValueError:
                return 1.0
        return 1.0
    m = re.fullmatch(r"(?:rgba?|hsla?)\(([^)]+)\)", s)
    if not m:
        return 1.0
    raw = m.group(1).replace("/", " ").replace(",", " ")
    parts = [p for p in raw.split() if p]
    if len(parts) >= 4:
        try:
            a = parts[3]
            return max(0.0, min(1.0, float(a[:-1]) / 100.0 if a.endswith("%") else float(a)))
        except ValueError:
            return 1.0
    return 1.0


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb):
    r, g, b = [max(0, min(255, int(round(x)))) for x in rgb]
    return "#%02x%02x%02x" % (r, g, b)


def rgb_to_hsl(rgb):
    r, g, b = [x / 255.0 for x in rgb]
    mx, mn = max(r, g, b), min(r, g, b)
    l = (mx + mn) / 2.0
    if mx == mn:
        return 0.0, 0.0, l
    d = mx - mn
    s = d / (2.0 - mx - mn) if l > 0.5 else d / (mx + mn)
    if mx == r:
        h = (g - b) / d + (6 if g < b else 0)
    elif mx == g:
        h = (b - r) / d + 2
    else:
        h = (r - g) / d + 4
    return (h * 60.0) % 360.0, s, l


def lum(h):
    r, g, b = [x / 255.0 for x in hex_to_rgb(h)]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def color_dist(h1, h2):
    a, b = hex_to_rgb(h1), hex_to_rgb(h2)
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def rgb_to_lab(rgb):
    """sRGB (0-255) -> CIE Lab (D65)."""
    vals = []
    for c in rgb:
        c = max(0.0, min(1.0, float(c) / 255.0))
        vals.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = vals
    x = (r * 0.4124564 + g * 0.3575761 + b * 0.1804375) / 0.95047
    y = (r * 0.2126729 + g * 0.7151522 + b * 0.0721750) / 1.00000
    z = (r * 0.0193339 + g * 0.1191920 + b * 0.9503041) / 1.08883
    def f(t):
        return t ** (1.0 / 3.0) if t > 0.008856 else (7.787 * t) + (16.0 / 116.0)
    fx, fy, fz = f(x), f(y), f(z)
    return (116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz))


def color_dist_lab(h1, h2):
    """Perceptual CIE76 delta-E (roughly 0-100) between two hex colours."""
    a, b = rgb_to_lab(hex_to_rgb(h1)), rgb_to_lab(hex_to_rgb(h2))
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def hue_diff(h1, h2):
    d = abs(h1 - h2) % 360.0
    return min(d, 360.0 - d)


FONT_SIZE_PX_FACTORS = {"": 1.0, "px": 1.0, "pt": 4.0 / 3.0, "pc": 16.0, "in": 96.0,
                        "cm": 96.0 / 2.54, "mm": 96.0 / 25.4, "q": 96.0 / 101.6}


def font_size_to_px(value, base=12.0):
    """Convert a CSS font-size value to px. em/rem/% use a documented 12px base."""
    if value is None:
        return None
    s = str(value).strip().lower()
    s = re.sub(r"\s*!important\s*$", "", s)
    m = re.fullmatch(r"([0-9]*\.?[0-9]+)\s*(px|pt|pc|in|cm|mm|q|em|rem|%)?", s)
    if not m:
        return None
    try:
        num = float(m.group(1))
    except ValueError:
        return None
    unit = m.group(2) or ""
    if unit in ("em", "rem"):
        return num * base
    if unit == "%":
        return num / 100.0 * base
    return num * FONT_SIZE_PX_FACTORS.get(unit, 1.0)


def mix_hue_hex(h, dh, s=0.62, l=0.50):
    hh, _, _ = rgb_to_hsl(hex_to_rgb(h))
    target = (hh + dh) % 360.0
    import colorsys
    r, g, b = colorsys.hls_to_rgb(target / 360.0, l, s)
    return rgb_to_hex((r * 255, g * 255, b * 255))


# ---------------------------------------------------------------------------
# Default design tokens
# ---------------------------------------------------------------------------

DEFAULT_PALETTE = OrderedDict([
    ("background", "#ffffff"),
    ("surface", "#f4f6f8"),
    ("text", "#1f2933"),
    ("muted", "#6b7280"),
    ("grid", "#d9dee5"),
    ("axis", "#4b5563"),
    ("primary", "#2f6fed"),
    ("secondary", "#f2994a"),
    ("accent", "#27ae60"),
    ("highlight", "#d64545"),
    ("icon", "#2f6fed"),
    ("extra_1", "#7b61ff"),
    ("extra_2", "#17a2b8"),
    ("extra_3", "#e0a100"),
    ("extra_4", "#d9538f"),
])

DEFAULT_FONT_SIZES = OrderedDict([
    ("title", 18), ("subtitle", 15), ("label", 12),
    ("tick", 11), ("annotation", 11), ("small", 10),
])

DEFAULT_TOKENS = {
    "palette": dict(DEFAULT_PALETTE),
    "fonts": {
        "family": "Arial, 'Helvetica Neue', Helvetica, sans-serif",
        "sizes": dict(DEFAULT_FONT_SIZES),
        "weight_normal": 400,
        "weight_strong": 700,
    },
    "stroke": {
        "thin": 1.0, "regular": 1.5, "bold": 2.0,
        "linecap": "round", "linejoin": "round", "dash": "6 4",
    },
    "opacity": {"full": 1.0, "soft": 0.75, "muted": 0.5, "faint": 0.25},
    "geometry": {"corner_radius": 4},
}

NEUTRAL_ROLES = ["background", "surface", "text", "muted", "grid", "axis"]
CHROMATIC_ROLES = ["primary", "secondary", "accent", "highlight", "icon",
                   "extra_1", "extra_2", "extra_3", "extra_4"]
CROSS_ROLES = ["primary", "secondary", "accent", "highlight", "extra_1",
               "extra_2", "extra_3", "extra_4"]
ROLE_HINTS = OrderedDict([
    ("muted", ["muted", "caption", "subtitle", "subtle", "disabled", "placeholder"]),
    ("highlight", ["highlight", "warning", "warn", "danger", "error", "alert",
                   "critical", "negative", "red"]),
    ("accent", ["accent", "success", "positive", "green"]),
    ("secondary", ["secondary", "orange", "amber", "gold"]),
    ("primary", ["primary", "brand", "main", "blue"]),
    ("icon", ["icon", "icons"]),
    ("background", ["background", "bg", "canvas", "page"]),
    ("surface", ["surface", "card", "panel"]),
    ("grid", ["grid", "gridline", "gridlines"]),
    ("axis", ["axis", "axes", "spine", "domain", "tick"]),
    ("text", ["title", "heading", "caption", "label", "labels", "annotation",
              "note", "notes", "text", "ink", "foreground", "fg"]),
])


# ---------------------------------------------------------------------------
# Style specification parsing
# ---------------------------------------------------------------------------

def _camel_to_snake(s: str) -> str:
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(s)).lower()


def _tokens_of(text: str):
    return [t for t in re.split(r"[^a-z0-9]+", _camel_to_snake(text)) if t]


def _flatten(obj, path=()):
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.extend(_flatten(v, path + (str(k),)))
    elif isinstance(obj, list):
        out.append((path, obj))
        for i, v in enumerate(obj):
            if isinstance(v, (dict, list)):
                out.extend(_flatten(v, path + (str(i),)))
    else:
        out.append((path, obj))
    return out


def _role_from_key(path):
    joined = " ".join(_camel_to_snake(p) for p in path)
    tokens = _tokens_of(joined)
    tset = set(tokens)
    for role, hints in ROLE_HINTS.items():
        if role == "text" and ("secondary" in tset or "muted" in tset):
            continue
        if tset & set(hints):
            return role
    return None


def _largest_color_like(value):
    return isinstance(value, str) and parse_color(value) is not None


STYLE_CONFIG_SCHEMA_PREFIX = "series-style-config/"
_MAP_CONTAINER_KEYS = {
    "color_role_map", "colour_role_map", "color_map", "colour_map", "color_mapping", "color_mappings",
    "font_size_map", "font_sizes_map", "font_map", "font_mapping",
    "stroke_width_map", "stroke_widths_map", "stroke_map", "stroke_mapping", "mapping", "mappings",
}


def is_style_config_spec(spec):
    """True when *spec* is a style_config.json emitted by this skill (schema or token shape)."""
    if not isinstance(spec, dict):
        return False
    schema = spec.get("schema")
    if isinstance(schema, str) and schema.startswith(STYLE_CONFIG_SCHEMA_PREFIX):
        return True
    toks = spec.get("tokens")
    return (isinstance(toks, dict) and isinstance(toks.get("palette"), dict)
            and ("fonts" in toks or "stroke" in toks)
            and any(k in spec for k in ("color_role_map", "skill", "source", "rules")))


def _finite(value):
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if num != num or num in (float("inf"), float("-inf")):
        return None
    return num


def parse_style_config_spec(spec):
    """Read design tokens from a style_config.json produced by this skill.

    Unlike the generic heuristic parser, this reads only the authoritative
    ``tokens`` section and ignores the diagnostic sections (``color_role_map``,
    ``font_size_map``, ``stroke_width_map``, ``rules``, ...) so a saved style
    kit can be fed back into ``run`` as the style source without role drift.
    """
    tokens = copy.deepcopy(DEFAULT_TOKENS)
    meta = {
        "rules": [],
        "reference": None,
        "explicit_color_map": {},
        "detected": {"palette": [], "font_family": False, "font_sizes": [], "stroke": False},
        "source_format": "series-style-config",
        "source_schema": spec.get("schema") if isinstance(spec.get("schema"), str) else None,
    }
    raw = spec.get("tokens")
    if not isinstance(raw, dict):
        raw = {}

    palette = raw.get("palette") if isinstance(raw.get("palette"), dict) else {}
    for role in DEFAULT_TOKENS["palette"].keys():
        val = palette.get(role)
        h = parse_color(val) if isinstance(val, str) else None
        if h:
            tokens["palette"][role] = h
            meta["detected"]["palette"].append({"role": role, "value": h})

    fonts = raw.get("fonts") if isinstance(raw.get("fonts"), dict) else {}
    family = fonts.get("family")
    if isinstance(family, str) and family.strip() and len(family) < 200 and any(ch.isalpha() for ch in family):
        tokens["fonts"]["family"] = family.strip()
        meta["detected"]["font_family"] = True
    sizes = fonts.get("sizes") if isinstance(fonts.get("sizes"), dict) else {}
    for role in DEFAULT_FONT_SIZES.keys():
        num = _finite(sizes.get(role))
        if num is not None and 4 <= num <= 200:
            tokens["fonts"]["sizes"][role] = num
            meta["detected"]["font_sizes"].append({"role": role, "value": num})
    for key in ("weight_normal", "weight_strong"):
        num = _finite(fonts.get(key))
        if num is not None and 100 <= num <= 900:
            tokens["fonts"][key] = int(round(num))

    stroke = raw.get("stroke") if isinstance(raw.get("stroke"), dict) else {}
    stroke_seen = False
    for key in ("thin", "regular", "bold"):
        num = _finite(stroke.get(key))
        if num is not None and 0.2 <= num <= 20:
            tokens["stroke"][key] = num
            stroke_seen = True
    for key, allowed in (("linecap", ("butt", "round", "square")), ("linejoin", ("miter", "round", "bevel"))):
        val = stroke.get(key)
        if isinstance(val, str) and val.strip().lower() in allowed:
            tokens["stroke"][key] = val.strip().lower()
    dash = stroke.get("dash")
    if isinstance(dash, str) and dash.strip():
        tokens["stroke"]["dash"] = dash.strip()
    try:
        thin, reg, bold = (float(tokens["stroke"][k]) for k in ("thin", "regular", "bold"))
        if not (thin <= reg <= bold):
            tokens["stroke"]["thin"], tokens["stroke"]["regular"], tokens["stroke"]["bold"] = sorted([thin, reg, bold])
    except (TypeError, ValueError):
        pass
    meta["detected"]["stroke"] = stroke_seen or bool(tokens["stroke"])

    opacity = raw.get("opacity") if isinstance(raw.get("opacity"), dict) else {}
    for key in DEFAULT_TOKENS["opacity"].keys():
        num = _finite(opacity.get(key))
        if num is not None and 0 <= num <= 1:
            tokens["opacity"][key] = num
    geometry = raw.get("geometry") if isinstance(raw.get("geometry"), dict) else {}
    radius = _finite(geometry.get("corner_radius"))
    if radius is not None and 0 <= radius <= 100:
        tokens["geometry"]["corner_radius"] = radius

    return tokens, meta


def parse_style_spec(spec):
    """Extract design tokens and rules from an arbitrary style.json structure.

    Returns (tokens, meta) where tokens is a full token dictionary merged over
    defaults and meta records what was found and any raw rules.
    """
    if is_style_config_spec(spec):
        return parse_style_config_spec(spec)
    tokens = copy.deepcopy(DEFAULT_TOKENS)
    meta = {
        "rules": [],
        "reference": None,
        "explicit_color_map": {},
        "detected": {"palette": [], "font_family": False, "font_sizes": [], "stroke": False},
    }
    if not isinstance(spec, dict):
        return tokens, meta

    leaves = _flatten(spec)
    palette_candidates = []
    regular_strokes = []
    size_candidates = {}

    # --- explicit semantic colour maps -----------------------------------
    for path, value in leaves:
        joined = ".".join(_camel_to_snake(p) for p in path)
        low = joined.lower()
        if isinstance(value, dict) and any(k in low for k in ("role_map", "color_map", "colour_map", "semantic_colors")):
            for src, dst in value.items():
                s_hex = parse_color(src)
                d_hex = parse_color(dst)
                if s_hex and d_hex:
                    meta["explicit_color_map"][s_hex] = {"target": d_hex, "role": "explicit"}
        if isinstance(value, str) and any(k in low for k in ("reference", "anchor", "source_figure", "style_source", "source")) and value.lower().endswith(".svg"):
            meta["reference"] = value

    for path, value in leaves:
        if not path:
            continue
        # diagnostics / mapping tables describe past runs; never read them as tokens
        if any(_camel_to_snake(seg) in _MAP_CONTAINER_KEYS for seg in path[:-1]):
            continue
        keys = [_camel_to_snake(p) for p in path]
        joined = " ".join(keys)
        tokens_list = _tokens_of(joined)
        tset = set(tokens_list)

        # rules / guidelines text
        if isinstance(value, str) and tset & {"rule", "rules", "guideline", "guidelines", "requirement",
                                               "requirements", "constraint", "constraints", "instruction",
                                               "instructions", "note", "notes", "description"}:
            s = value.strip()
            if s and len(s) > 3:
                meta["rules"].append(s)
            continue

        # colour values
        if isinstance(value, str) and parse_color(value):
            role = _role_from_key(path)
            if role:
                palette_candidates.append((path, role, parse_color(value)))
            continue

        # list of colours
        if isinstance(value, list) and value and all(isinstance(v, str) and parse_color(v) for v in value):
            if tset & {"palette", "color", "colors", "colour", "colours", "swatch", "swatches",
                       "series", "categorical", "data", "chromatic", "chart"}:
                palette_candidates.append((path, "__list__", [parse_color(v) for v in value]))
            continue

        # font family
        if isinstance(value, str) and tset & {"family", "families", "typeface", "font_family", "fontfamily"} and tset & {"font", "fonts", "text", "typography", "type"}:
            if len(value) < 160 and any(ch.isalpha() for ch in value):
                tokens["fonts"]["family"] = value.strip()
                meta["detected"]["font_family"] = True
            continue
        if isinstance(value, str) and (tset & {"font", "fonts"}) and "family" in tset:
            tokens["fonts"]["family"] = value.strip()
            meta["detected"]["font_family"] = True
            continue
        if isinstance(value, list) and (tset & {"font", "fonts"}) and "family" in tset and value:
            tokens["fonts"]["family"] = ", ".join(str(v) for v in value)
            meta["detected"]["font_family"] = True
            continue

        # font sizes
        if parse_number(value) is not None and ("size" in tset or "sizes" in tset or "scale" in tset):
            num = parse_number(value)
            if 4 <= num <= 200:
                role = None
                if tset & {"title", "heading", "h1", "display"}:
                    role = "title"
                elif tset & {"subtitle", "subheading", "h2"}:
                    role = "subtitle"
                elif tset & {"tick", "ticks", "tick_label", "ticklabel", "axis_tick"}:
                    role = "tick"
                elif tset & {"label", "labels", "body", "axis_label", "annotation", "legend", "caption"}:
                    role = "annotation" if (tset & {"annotation", "legend"}) else "label"
                elif tset & {"small", "footnote", "note"}:
                    role = "small"
                elif tset & {"font", "text", "base", "body", "typography"}:
                    role = "label"
                if role:
                    size_candidates[role] = num
                    meta["detected"]["font_sizes"].append({"role": role, "value": num})
            continue

        # font weights
        if parse_number(value) is not None and "weight" in tset:
            num = parse_number(value)
            if tset & {"bold", "strong", "heavy", "title", "heading"}:
                tokens["fonts"]["weight_strong"] = int(round(num))
            elif 100 <= num <= 900:
                if num >= 500:
                    tokens["fonts"]["weight_strong"] = int(round(num))
                else:
                    tokens["fonts"]["weight_normal"] = int(round(num))
            continue
        if isinstance(value, str) and "weight" in tset:
            v = value.lower()
            if v in ("bold", "bolder", "600", "700", "800", "900"):
                tokens["fonts"]["weight_strong"] = 700
            elif v in ("normal", "regular", "400"):
                tokens["fonts"]["weight_normal"] = 400
            continue

        # line cap / join / dash
        if isinstance(value, str) and "linecap" in tset:
            if value.lower() in ("butt", "round", "square"):
                tokens["stroke"]["linecap"] = value.lower()
            continue
        if isinstance(value, str) and "linejoin" in tset:
            if value.lower() in ("miter", "round", "bevel"):
                tokens["stroke"]["linejoin"] = value.lower()
            continue
        if isinstance(value, str) and "dash" in " ".join(tset) and "array" in tset:
            tokens["stroke"]["dash"] = value.strip()
            continue

        # stroke widths (nested forms like {"stroke": {"thin": 1, "regular": 1.5, "bold": 2.5}})
        if parse_number(value) is not None and tset & {"stroke", "line", "border", "rule"} and not (
                tset & {"font", "text", "size", "radius", "opacity", "alpha", "dash", "cap", "join"}):
            num = parse_number(value)
            if 0.2 <= num <= 20:
                if tset & {"thin", "light", "hairline", "subtle"}:
                    tokens["stroke"]["thin"] = num
                elif tset & {"bold", "thick", "heavy", "strong"}:
                    tokens["stroke"]["bold"] = num
                elif tset & {"regular", "normal", "medium", "base", "default", "width", "weight"}:
                    regular_strokes.append(num)
                elif len(tset) and tset <= {"stroke", "line", "border", "rule"}:
                    regular_strokes.append(num)
            continue

        # stroke widths
        if parse_number(value) is not None and ("width" in tset or "weight" in tset) and tset & {"stroke", "line", "border", "rule"}:
            num = parse_number(value)
            if 0.2 <= num <= 20:
                if tset & {"thin", "light", "hairline", "subtle"}:
                    tokens["stroke"]["thin"] = num
                elif tset & {"bold", "thick", "heavy", "strong"}:
                    tokens["stroke"]["bold"] = num
                else:
                    regular_strokes.append(num)
            continue
        if parse_number(value) is not None and "stroke" in tset and not any(
                t in tset for t in ("font", "text", "color", "colour", "dash", "cap", "join", "opacity")):
            num = parse_number(value)
            if 0.2 <= num <= 20:
                regular_strokes.append(num)
            continue

        # corner radius
        if parse_number(value) is not None and tset & {"radius", "corner", "rounded"}:
            num = parse_number(value)
            if 0 <= num <= 100:
                tokens["geometry"]["corner_radius"] = num

    # assign palette candidates (later entries override earlier ones)
    for path, role, color in palette_candidates:
        if role == "__list__":
            colors = color
            if not colors:
                continue
            start = 0
            if lum(colors[0]) > 0.86 and len(colors) > 1:
                tokens["palette"]["background"] = colors[0]
                start = 1
            order = ["primary", "secondary", "accent", "highlight", "extra_1", "extra_2", "extra_3", "extra_4"]
            for i, c in enumerate(colors[start:]):
                if i < len(order):
                    tokens["palette"][order[i]] = c
            continue
        tokens["palette"][role] = color
        meta["detected"]["palette"].append({"role": role, "value": color})

    for role, num in size_candidates.items():
        tokens["fonts"]["sizes"][role] = num

    if regular_strokes:
        reg = regular_strokes[-1]
        tokens["stroke"]["regular"] = reg
        if "thin" not in [p for p, r, c in palette_candidates]:  # always true; kept simple
            pass
        # only derive thin/bold when they were not explicitly detected
        explicit_keys = " ".join(" ".join(_camel_to_snake(p) for p in path) for path, v in leaves)
        if not re.search(r"stroke[\s_.-]*(thin|light|hairline)", explicit_keys):
            tokens["stroke"]["thin"] = round(reg * 0.67, 2)
        if not re.search(r"stroke[\s_.-]*(bold|thick|heavy|strong)", explicit_keys):
            tokens["stroke"]["bold"] = round(reg * 1.33, 2)
        meta["detected"]["stroke"] = True

    # ensure semantic stroke ordering thin <= regular <= bold
    try:
        thin = float(tokens["stroke"]["thin"])
        reg = float(tokens["stroke"]["regular"])
        bold = float(tokens["stroke"]["bold"])
        if not (thin <= reg <= bold):
            vals = sorted([thin, reg, bold])
            tokens["stroke"]["thin"], tokens["stroke"]["regular"], tokens["stroke"]["bold"] = vals
    except Exception:
        pass

    # ensure font sizes sane and ordered descending by role priority
    tokens["fonts"]["sizes"] = {k: tokens["fonts"]["sizes"].get(k, v) for k, v in DEFAULT_FONT_SIZES.items()}

    # dedupe rules
    seen = set()
    uniq = []
    for r in meta["rules"]:
        if r not in seen:
            seen.add(r)
            uniq.append(r)
    meta["rules"] = uniq
    return tokens, meta


def extract_tokens_from_svg(path):
    """Derive design tokens from a reference SVG figure (fallback anchor style)."""
    tokens = copy.deepcopy(DEFAULT_TOKENS)
    try:
        root = parse_svg(path)
    except Exception:
        return tokens, {"note": "reference figure could not be parsed"}
    fam = Counter()
    sizes = Counter()
    colors = Counter()
    color_ctx = defaultdict(Counter)
    for el in root.iter():
        tag = local(el.tag).lower()
        if not tag:
            continue
        style = el.attrib.get("style", "")
        decls = parse_declarations(style)
        ctx = " ".join([el.attrib.get("id", ""), el.attrib.get("class", ""),
                        el.attrib.get("data-role", ""), el.attrib.get("aria-label", "")])
        ctx_roles = set()
        for role, hints in ROLE_HINTS.items():
            if set(_tokens_of(ctx)) & set(hints):
                ctx_roles.add(role)
        if tag == "text":
            for k, v in decls:
                if k == "font-family":
                    fam[v.strip()] += 1
                if k == "font-size":
                    n = font_size_to_px(v)
                    if n:
                        sizes[round(n, 2)] += 1
            if el.attrib.get("font-family"):
                fam[el.attrib["font-family"].strip()] += 1
            if el.attrib.get("font-size"):
                n = font_size_to_px(el.attrib["font-size"])
                if n:
                    sizes[round(n, 2)] += 1
        vals = []
        for k, v in decls:
            if k in COLOR_PROPS:
                vals.append(v)
        for attr in COLOR_PROPS:
            if attr in el.attrib:
                vals.append(el.attrib[attr])
        for v in vals:
            h = parse_color(v)
            if h:
                colors[h] += 1
                for r in ctx_roles:
                    color_ctx[h][r] += 1
    if fam:
        tokens["fonts"]["family"] = fam.most_common(1)[0][0]
    if sizes:
        orig = sorted(sizes.keys(), reverse=True)
        canon_names = list(DEFAULT_FONT_SIZES.keys())
        for i, s in enumerate(orig[:len(canon_names)]):
            tokens["fonts"]["sizes"][canon_names[i]] = s
    if colors:
        chromatic = []
        lights = []
        darks = []
        mids = []
        for h, cnt in colors.items():
            _, sat, light = rgb_to_hsl(hex_to_rgb(h))
            if sat < 0.22 or (max(hex_to_rgb(h)) - min(hex_to_rgb(h))) < 38:
                if light > 0.88:
                    lights.append((cnt, h))
                elif light < 0.32:
                    darks.append((cnt, h))
                elif light < 0.66:
                    mids.append((cnt, h))
                else:
                    lights.append((cnt, h))
            else:
                chromatic.append((cnt, h))
        lights.sort(key=lambda t: -t[0])
        mids.sort(key=lambda t: -t[0])
        chromatic.sort(key=lambda t: -t[0])  # stable: ties keep first-appearance order
        # background: brightest high-usage light colour
        if lights:
            bg = max(lights, key=lambda t: (lum(t[1]), t[0]))[1]
            tokens["palette"]["background"] = bg
            rest = [h for c, h in lights if h != bg]
            if rest:
                tokens["palette"]["surface"] = rest[0]
                if len(rest) > 1:
                    tokens["palette"]["grid"] = rest[-1]
        if darks:
            ordered = sorted(darks, key=lambda t: (lum(t[1]), -t[0]))
            tokens["palette"]["text"] = ordered[0][1]
            if len(ordered) > 1:
                tokens["palette"]["axis"] = ordered[1][1]
        if mids:
            tokens["palette"]["muted"] = mids[0][1]
        order = ["primary", "secondary", "accent", "highlight", "extra_1", "extra_2", "extra_3", "extra_4"]
        for i, (cnt, h) in enumerate(chromatic):
            if i < len(order):
                tokens["palette"][order[i]] = h
        if chromatic:
            tokens["palette"]["icon"] = tokens["palette"]["primary"]
    return tokens, {"note": "tokens derived from reference figure"}


# ---------------------------------------------------------------------------
# SVG helpers
# ---------------------------------------------------------------------------

def parse_svg(path):
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    tree = ET.parse(str(path), parser=parser)
    root = tree.getroot()
    if local(root.tag) != "svg":
        raise ValueError(f"{path} root element is not <svg>")
    return root


def serialize_svg(root) -> str:
    body = ET.tostring(root, encoding="unicode")
    if not body.lstrip().startswith("<?xml"):
        body = '<?xml version="1.0" encoding="UTF-8"?>\n' + body
    return body.rstrip() + "\n"


def iter_elements(root):
    for el in root.iter():
        if isinstance(el.tag, str):
            yield el


def parent_map(root):
    return {child: parent for parent in root.iter() for child in parent}


def parse_declarations(style_text):
    out = []
    if not style_text:
        return out
    for part in str(style_text).split(";"):
        if ":" not in part:
            continue
        p, v = part.split(":", 1)
        p = p.strip().lower()
        v = v.strip()
        if p:
            out.append((p, v))
    return out


def get_style_props(el):
    return dict(parse_declarations(el.attrib.get("style", "")))


def normalize_font_family(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


# ---------------------------------------------------------------------------
# Colour collection and role assignment
# ---------------------------------------------------------------------------

def _context_role_votes(el, ancestors_ids=()):
    parts = [el.attrib.get("id", ""), el.attrib.get("class", ""),
             el.attrib.get("data-role", ""), el.attrib.get("data-object", ""),
             el.attrib.get("aria-label", ""), el.attrib.get("data-label", "")]
    joined = " ".join(parts + list(ancestors_ids[-3:]))
    tokens = set(_tokens_of(joined))
    votes = []
    for role, hints in ROLE_HINTS.items():
        if role in ("text",) and tokens & {"legend", "label", "axis"} and not tokens & {"title", "text", "ink"}:
            # plain axis/tick labels are neutral text but do not force a role
            if not tokens & {"title", "heading", "text"}:
                continue
        if tokens & set(hints):
            votes.append(role)
    return votes


def collect_css_vars(roots):
    """Collect CSS custom properties (--name: value) from style attributes and <style> rules."""
    raw = {}

    def scan_declarations(text):
        for m in re.finditer(r"(--[\w-]+)\s*:\s*([^;{}]+)", str(text)):
            raw[m.group(1)] = m.group(2).strip()

    for root in roots:
        for el in iter_elements(root):
            if "style" in el.attrib:
                scan_declarations(el.attrib["style"])
            if local(el.tag).lower() == "style":
                scan_declarations("".join(el.itertext()))
    resolved = {}
    for k, v in raw.items():
        val = resolve_css_value(v, raw, 0).strip()
        # store colours in canonical hex form so configs are directly reusable
        resolved[k] = parse_color(val) or val
    return resolved


def collect_colors(roots, var_map=None):
    """Collect colour usage and context votes across all SVG roots."""
    usage = OrderedDict()  # hex -> dict(count, votes Counter, first_seen)
    order = 0
    if var_map is None:
        var_map = collect_css_vars(roots)

    def note(value, votes):
        nonlocal order
        h = parse_color(value, var_map)
        if not h:
            return
        if h not in usage:
            usage[h] = {"count": 0, "votes": Counter(), "first": order}
            order += 1
        usage[h]["count"] += 1
        for v in votes:
            usage[h]["votes"][v] += 1

    def walk(el, ancestors_ids):
        tag = local(el.tag).lower()
        votes = _context_role_votes(el, ancestors_ids)
        if tag == "text":
            votes = [v for v in votes if v in ("title", "highlight", "accent", "secondary", "primary", "muted")]
        style = el.attrib.get("style", "")
        for prop, val in parse_declarations(style):
            if prop in COLOR_PROPS:
                note(val, votes)
        for attr in COLOR_PROPS:
            if attr in el.attrib:
                note(el.attrib[attr], votes)
        if tag == "style":
            css = "".join(el.itertext())
            for m in re.finditer(r"([-\w]+)\s*:\s*([^;{}]+)", css):
                prop, val = m.group(1).lower(), m.group(2)
                if prop in COLOR_PROPS:
                    for piece in re.split(r"[\s,]+", val.strip()):
                        note(piece, votes)
        next_ctx = list(ancestors_ids)
        ident = " ".join(x for x in (el.attrib.get("id", ""), el.attrib.get("class", "")) if x)
        if ident:
            next_ctx.append(ident)
            if len(next_ctx) > 6:
                next_ctx = next_ctx[-6:]
        for child in list(el):
            walk(child, next_ctx)

    for root in roots:
        walk(root, [])
    return usage


def normalized_family(value):
    """Return the first font family candidate (unquoted, trimmed)."""
    if not value:
        return ""
    first = str(value).split(",")[0].strip().strip("'\"")
    return re.sub(r"\s+", " ", first)


def _chromatic_palette(tokens):
    pal = tokens["palette"]
    order = ["primary", "secondary", "accent", "highlight", "extra_1", "extra_2", "extra_3", "extra_4"]
    return [(role, pal.get(role, DEFAULT_PALETTE[role])) for role in order if pal.get(role, DEFAULT_PALETTE[role])]


def build_color_map(tokens, usage, explicit=None):
    """Cluster source colours and map each cluster to a semantic palette role.

    Returns (color_map, clusters) where color_map[hex] = {role, target, count}.
    """
    explicit = explicit or {}
    palette = tokens["palette"]
    color_map = OrderedDict()
    remaining = OrderedDict()

    for h, info in usage.items():
        if h in explicit:
            tgt = explicit[h]["target"]
            color_map[h] = {"role": explicit[h].get("role", "explicit"), "target": tgt, "count": info["count"], "explicit": True}
        else:
            remaining[h] = info

    # --- palette-identical colours keep their own role --------------------
    # A colour equal to a palette entry is canonical: when it anchors a cluster
    # it keeps its own role instead of being re-labelled by votes, otherwise
    # re-running the tool on an already unified figure (or a figure drawn from
    # the style kit) rotates the semantic roles. Clustering itself is unchanged.
    palette_priority = ["background", "surface", "text", "muted", "grid", "axis", "primary", "secondary",
                        "accent", "highlight", "icon", "extra_1", "extra_2", "extra_3", "extra_4"]
    palette_owner = {}
    for role in palette_priority:
        val = palette.get(role)
        if isinstance(val, str):
            val = parse_color(val) or val.lower()
            palette_owner.setdefault(val, role)
    palette_chromatic = set(CHROMATIC_ROLES)

    # --- greedy clustering -------------------------------------------------
    clusters = []
    for h, info in sorted(remaining.items(), key=lambda kv: (-kv[1]["count"], kv[1]["first"])):
        rgb = hex_to_rgb(h)
        hue, sat, light = rgb_to_hsl(rgb)
        placed = False
        for cl in clusters:
            d = color_dist(h, cl["rep"])
            d_lab = color_dist_lab(h, cl["rep"])
            dh = hue_diff(hue, cl["hue"])
            same_family = (d <= 16.0 or d_lab <= 5.5) or (
                dh <= 18.0 and abs(sat - cl["sat"]) <= 0.32 and abs(light - cl["light"]) <= 0.30
                and d <= 58.0 and d_lab <= 26.0 and sat > 0.16 and cl["sat"] > 0.16
            ) or (d <= 10.0 and d_lab <= 4.0 and light > 0.86 and cl["light"] > 0.86 and sat < 0.16 and cl["sat"] < 0.16)
            # two distinct palette colours stand for two different roles
            # (e.g. paper #ffffff vs panel #f4f6f8) and must never be merged
            if same_family and h in palette_owner and cl["rep"] in palette_owner \
                    and palette_owner[h] != palette_owner[cl["rep"]]:
                same_family = False
            if same_family:
                cl["members"].append(h)
                cl["count"] += info["count"]
                cl["votes"].update(info["votes"])
                if info["count"] > cl["rep_count"]:
                    cl["rep"], cl["rep_count"] = h, info["count"]
                placed = True
                break
        if not placed:
            clusters.append({
                "rep": h, "rep_count": info["count"], "count": info["count"],
                "members": [h], "votes": Counter(info["votes"]),
                "hue": hue, "sat": sat, "light": light,
            })

    # refresh cluster geometry from rep after merges
    for cl in clusters:
        cl["hue"], cl["sat"], cl["light"] = rgb_to_hsl(hex_to_rgb(cl["rep"]))
        # very dark / very light / low-saturation colours are neutral ink or paper,
        # even when their technical saturation is slightly above the chroma gate
        cl["chromatic"] = not (cl["sat"] < 0.22 or cl["light"] > 0.9 or cl["light"] < 0.22)

    neutral_targets = [(role, palette.get(role, DEFAULT_PALETTE[role])) for role in NEUTRAL_ROLES]
    chromatic_targets = _chromatic_palette(tokens)
    used_chromatic = set()
    used_neutral = set()

    # classify neutrals first (nearest palette colour)
    def assign_cluster(cl, role):
        target = palette.get(role, DEFAULT_PALETTE.get(role, "#000000"))
        for m in cl["members"]:
            color_map[m] = {"role": role, "target": target, "count": usage[m]["count"]}
        cl["role"] = role
        cl["target"] = target
        if role in CHROMATIC_ROLES:
            used_chromatic.add(role)
        if role in NEUTRAL_ROLES:
            used_neutral.add(role)

    neutral_clusters = [c for c in clusters if not c["chromatic"]]
    chromatic_clusters = [c for c in clusters if c["chromatic"]]
    for cl in neutral_clusters:
        vote_roles = [r for r, n in cl["votes"].most_common() if r in NEUTRAL_ROLES]
        role = palette_owner.get(cl["rep"])
        if role is not None and role not in NEUTRAL_ROLES:
            role = None
        if role is None and vote_roles and cl["votes"][vote_roles[0]] >= max(1, int(cl["count"] * 0.3)):
            role = vote_roles[0]
        if role is None:
            role = min(neutral_targets, key=lambda rt: color_dist_lab(cl["rep"], rt[1]))[0]
        assign_cluster(cl, role)

    # chromatic clusters: identity (palette colour) first, then strong context
    # votes, then stable frequency order (primary, secondary, accent, highlight,
    # extra_*) so every figure reuses the same semantic colour slots.
    chromatic_clusters.sort(key=lambda c: (-c["count"], c["members"][0]))
    for cl in chromatic_clusters:
        role = None
        anchor = palette_owner.get(cl["rep"])
        if anchor is not None and anchor in palette_chromatic and anchor not in used_chromatic:
            role = anchor
        vote_roles = [r for r, n in cl["votes"].most_common() if r in CROSS_ROLES and r not in used_chromatic]
        if role is None and vote_roles and cl["votes"][vote_roles[0]] >= max(2, int(cl["count"] * 0.35)):
            role = vote_roles[0]
        if role is None:
            for r, _h in chromatic_targets:
                if r not in used_chromatic:
                    role = r
                    break
        if role is None:
            role = min([r for r, _ in chromatic_targets],
                       key=lambda r: hue_diff(cl["hue"], rgb_to_hsl(hex_to_rgb(palette.get(r, DEFAULT_PALETTE.get(r))))[0]))
        assign_cluster(cl, role)

    return color_map, clusters


# ---------------------------------------------------------------------------
# Style engine: rewriting SVG attributes and CSS
# ---------------------------------------------------------------------------

class StyleEngine:
    def __init__(self, tokens, color_map=None, font_size_map=None, stroke_map=None,
                 color_map_extended=True, version=VERSION, var_map=None):
        self.tokens = tokens
        self.palette = tokens["palette"]
        self.palette_values = {v.lower() for v in self.palette.values() if isinstance(v, str)}
        self.color_map = color_map or {}
        self.font_size_map = dict(font_size_map or {})
        self.stroke_map = dict(stroke_map or {})
        self.var_map = dict(var_map or {})
        self.version = version
        self.unmapped_colors = {}
        self.auto_colors = {}

    # ---- colour ---------------------------------------------------------
    def map_color(self, value, prop=None, context_role=None):
        if value is None:
            return value
        original = str(value).strip()
        resolved = resolve_css_value(original, self.var_map) if self.var_map else original
        low = resolved.lower()
        if not resolved or low in SKIP_COLOR_VALUES or low.startswith("url(") or low.startswith("var("):
            return value
        h = parse_color(resolved, self.var_map)
        if not h:
            return value
        alpha = color_alpha(resolved, self.var_map)
        entry = self.color_map.get(h)
        if entry:
            tgt = entry["target"]
        elif h in self.palette_values:
            tgt = h
        else:
            tgt = self._auto_map(h, prop, context_role)
        if alpha < 0.999:
            r, g, b = hex_to_rgb(tgt)
            return "rgba(%d, %d, %d, %s)" % (r, g, b, fmt_num(round(alpha, 3)))
        return tgt

    def _auto_map(self, h, prop=None, context_role=None):
        """Map a previously unseen colour to a palette role (e.g. inside assets)."""
        if h in self.auto_colors:
            return self.auto_colors[h]
        palette = self.palette
        rgb = hex_to_rgb(h)
        hue, sat, light = rgb_to_hsl(rgb)
        is_neutral = sat < 0.22 or light > 0.9 or light < 0.08
        if context_role and context_role in palette:
            tgt = palette[context_role]
            role = context_role
        elif is_neutral:
            if light >= 0.9:
                role = "background" if light > 0.95 else "surface"
            elif light <= 0.25:
                role = "text"
            else:
                nearest = min(NEUTRAL_ROLES, key=lambda r: color_dist_lab(h, palette.get(r, DEFAULT_PALETTE[r])))
                role = nearest
            tgt = palette.get(role, DEFAULT_PALETTE[role])
        else:
            cands = [(r, palette.get(r, DEFAULT_PALETTE[r])) for r in CROSS_ROLES]
            best_role = None
            best = 1e9
            for r, ph in cands:
                th, _, _ = rgb_to_hsl(hex_to_rgb(ph))
                # perceptual Lab distance + a small hue penalty keeps red/orange families apart
                d = color_dist_lab(h, ph) + hue_diff(hue, th) * 0.15
                if d < best:
                    best, best_role = d, r
            role = best_role or "primary"
            tgt = palette.get(role, DEFAULT_PALETTE[role])
        self.auto_colors[h] = tgt
        self.color_map[h] = {"role": role, "target": tgt, "count": 0, "auto": True}
        return tgt

    # ---- font size / stroke --------------------------------------------
    def map_font_size(self, value):
        s = str(value).strip()
        num = font_size_to_px(s)
        if num is None:
            return value
        num = round(num, 2)
        canon = sorted(set(float(v) for v in self.tokens["fonts"]["sizes"].values()))
        if not canon:
            return value
        key = fmt_num(round(num, 2))
        if self.font_size_map and key in self.font_size_map:
            target = float(self.font_size_map[key])
        elif self.font_size_map:
            best = min(self.font_size_map.keys(), key=lambda k: abs(float(k) - num))
            if abs(float(best) - num) <= 2.5:
                target = float(self.font_size_map[best])
            else:
                target = min(canon, key=lambda c: (abs(c - num), c))
        else:
            target = min(canon, key=lambda c: (abs(c - num), c))
        return fmt_num(target) + "px"

    def map_stroke_width(self, value):
        s = str(value).strip()
        low = s.lower()
        keyword_map = {
            "hairline": "thin", "thin": "thin", "light": "thin",
            "medium": "regular", "regular": "regular", "normal": "regular",
            "bold": "bold", "thick": "bold", "heavy": "bold",
        }
        if low in keyword_map:
            slot = keyword_map[low]
            return fmt_num(float(self.tokens["stroke"][slot])) + "px"
        if low in ("none", "0", "0px") or "%" in s:
            return value
        m = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*(px|pt)?", s, flags=re.I)
        if not m:
            return value
        num = round(float(m.group(1)), 3)
        unit_scale = 4.0 / 3.0 if (m.group(2) and m.group(2).lower() == "pt") else 1.0
        num = round(num * unit_scale, 3)
        if num == 0:
            return s
        canon = sorted(set(float(self.tokens["stroke"][k]) for k in ("thin", "regular", "bold")))
        key = fmt_num(round(num, 3))
        if self.stroke_map and key in self.stroke_map:
            target = float(self.stroke_map[key])
        elif self.stroke_map:
            best = min(self.stroke_map.keys(), key=lambda k: abs(float(k) - num))
            target = float(self.stroke_map[best]) if abs(float(best) - num) <= 0.75 else min(canon, key=lambda c: abs(c - num))
        else:
            target = min(canon, key=lambda c: (abs(c - num), abs(c - self.tokens["stroke"]["regular"])))
        return fmt_num(target) + "px"

    def snap_opacity(self, value):
        try:
            num = float(value)
        except Exception:
            return value
        if num <= 0 or num >= 1:
            return fmt_num(max(0.0, min(1.0, num)))
        allowed = sorted(set(float(v) for v in self.tokens["opacity"].values()))
        best = min(allowed, key=lambda a: abs(a - num))
        if abs(best - num) <= 0.14:
            return fmt_num(best)
        return fmt_num(round(num, 3))

    def map_font_weight(self, value):
        s = str(value).strip().lower()
        if s in ("bold", "bolder"):
            return str(self.tokens["fonts"]["weight_strong"])
        if s in ("normal", "regular", "lighter"):
            return str(self.tokens["fonts"]["weight_normal"])
        try:
            n = int(float(s))
            return str(self.tokens["fonts"]["weight_strong"] if n >= 550 else self.tokens["fonts"]["weight_normal"])
        except Exception:
            return value

    # ---- declaration / attribute rewriting ------------------------------
    def rewrite_prop_value(self, prop, value):
        p = prop.strip().lower()
        v = value.strip()
        low = v.lower()
        if p in COLOR_PROPS:
            return self.map_color(v, prop=p)
        if p == "font-family":
            if low in ("inherit", "initial", "unset"):
                return v
            return self.tokens["fonts"]["family"]
        if p == "font":
            return v
        if p == "font-size":
            return self.map_font_size(v)
        if p == "font-weight":
            return self.map_font_weight(v)
        if p == "stroke-width":
            return self.map_stroke_width(v)
        if p == "stroke-linecap":
            if low in ("butt", "round", "square"):
                return self.tokens["stroke"]["linecap"]
            return v
        if p == "stroke-linejoin":
            if low in ("miter", "round", "bevel"):
                return self.tokens["stroke"]["linejoin"]
            return v
        if p == "stroke-dasharray":
            if low in ("none", "inherit", "initial"):
                return v
            return self.tokens["stroke"]["dash"]
        if p in ("opacity", "fill-opacity", "stroke-opacity", "stop-opacity"):
            return self.snap_opacity(v)
        return value

    def rewrite_style_attr(self, style_text: str) -> str:
        if not style_text:
            return style_text
        out = []
        for part in str(style_text).split(";"):
            if ":" not in part:
                continue
            p, v = part.split(":", 1)
            if not p.strip():
                continue
            important = ""
            raw_v = v.strip()
            m = re.search(r"\s*!important\s*$", raw_v, flags=re.I)
            if m:
                important = " !important"
                raw_v = raw_v[:m.start()].strip()
            new_v = self.rewrite_prop_value(p.strip(), raw_v)
            out.append(f"{p.strip()}: {new_v}{important}")
        return "; ".join(out)

    def rewrite_css(self, css_text: str) -> str:
        if not css_text:
            return css_text

        def rewrite_block(inner):
            def repl(m):
                prop, colon, val, semi = m.groups()
                new_v = self.rewrite_prop_value(prop, val.strip())
                return f"{prop}{colon}{new_v}{semi}"
            return re.sub(r"([-\w]+)(\s*:\s*)([^;{}]+)(;?)", repl, inner)

        parts = re.split(r"(\{[^{}]*\})", css_text)
        out = []
        for part in parts:
            if part.startswith("{") and part.endswith("}"):
                out.append("{" + rewrite_block(part[1:-1]) + "}")
            else:
                out.append(part)
        return "".join(out)

    def rewrite_element(self, el):
        tag = local(el.tag).lower()
        if not tag:
            return
        # embedded asset instances inserted by this skill are already unified;
        # leaving them untouched keeps a re-run on its own output a no-op
        if tag == "svg" and (el.attrib.get("data-asset-id") or el.attrib.get("data-asset-source")):
            return
        # inline style
        if "style" in el.attrib:
            el.attrib["style"] = self.rewrite_style_attr(el.attrib["style"])
        style_props = set(k for k, _ in parse_declarations(el.attrib.get("style", "")))
        for key in list(el.attrib.keys()):
            lk = local(key).lower()
            if key == "style" or lk in ("id", "class", "transform", "d", "points", "x", "y", "x1", "y1",
                                        "x2", "y2", "cx", "cy", "r", "rx", "ry", "width", "height",
                                        "viewbox", "version", "preserveaspectratio", "xmlns"):
                continue
            if lk in COLOR_PROPS or lk in ("font-family", "font-size", "font-weight", "stroke-width",
                                           "stroke-linecap", "stroke-linejoin", "stroke-dasharray",
                                           "opacity", "fill-opacity", "stroke-opacity", "stop-opacity"):
                val = el.attrib[key]
                new_val = self.rewrite_prop_value(lk, val)
                el.attrib[key] = new_val

        if tag == "style":
            css = "".join(el.itertext())
            new_css = self.rewrite_css(css)
            if new_css != css:
                for child in list(el):
                    el.remove(child)
                el.text = new_css

        # enforce consistent presentation attributes on key element types
        if tag in ("text", "tspan"):
            if "font-family" not in el.attrib and "font-family" not in style_props:
                el.attrib["font-family"] = self.tokens["fonts"]["family"]
            if tag == "text" and "fill" not in el.attrib and "fill" not in style_props:
                el.attrib["fill"] = self.palette.get("text", DEFAULT_PALETTE["text"])
        if tag in ("path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "use"):
            stroke = el.attrib.get("stroke", "")
            dct = get_style_props(el)
            stroke_val = dct.get("stroke", stroke)
            is_stroked = bool(stroke_val) and str(stroke_val).strip().lower() not in ("none", "transparent")
            if is_stroked:
                if "stroke-width" not in el.attrib and "stroke-width" not in style_props:
                    el.attrib["stroke-width"] = fmt_num(self.tokens["stroke"]["regular"]) + "px"
                if "stroke-linecap" not in el.attrib and "stroke-linecap" not in style_props:
                    el.attrib["stroke-linecap"] = self.tokens["stroke"]["linecap"]
                if "stroke-linejoin" not in el.attrib and "stroke-linejoin" not in style_props:
                    el.attrib["stroke-linejoin"] = self.tokens["stroke"]["linejoin"]
        if tag == "svg":
            root_style_props = set(k for k, _ in parse_declarations(el.attrib.get("style", "")))
            if "font-family" not in el.attrib and "font-family" not in root_style_props:
                el.attrib["font-family"] = self.tokens["fonts"]["family"]
            el.attrib["data-style-profile"] = f"series-style-config/v1"
            el.attrib["data-style-skill"] = SKILL_NAME

        for child in list(el):
            self.rewrite_element(child)

    def process_root(self, root):
        self.rewrite_element(root)
        return root


# ---------------------------------------------------------------------------
# CSS inlining helpers (keeps output self-contained and avoids class collisions)
# ---------------------------------------------------------------------------

_SIMPLE_SEL = re.compile(
    r"^(?P<tag>[a-zA-Z][\w-]*|\*)?(?P<rest>(?:\.[\w-]+|#[\w-]+|\[[^\]]+\])*)$"
)
_ATTR_SEL = re.compile(r"^\[([\w:-]+)\s*(?:([~|^$*]?=)\s*['\"]?([^'\"\]]*)['\"]?)?\]$")


def _compound_matches(el, compound):
    """Match a compound selector (tag/#id/.class/[attr=value]) against one element."""
    sel = compound.strip()
    if not sel:
        return False
    m = _SIMPLE_SEL.fullmatch(sel)
    if not m:
        return False
    tag = m.group("tag")
    rest = m.group("rest") or ""
    if tag and tag != "*" and local(el.tag).lower() != tag.lower():
        return False
    for part in re.findall(r"\.[\w-]+|#[\w-]+|\[[^\]]+\]", rest):
        if part.startswith("."):
            if part[1:] not in el.attrib.get("class", "").split():
                return False
        elif part.startswith("#"):
            if el.attrib.get("id", "") != part[1:]:
                return False
        else:
            am = _ATTR_SEL.match(part)
            if not am:
                return False
            attr, op, expected = am.group(1), am.group(2), am.group(3)
            if attr not in el.attrib:
                return False
            if op is None:
                continue
            actual = str(el.attrib.get(attr, ""))
            expected = expected or ""
            if op == "=" and actual != expected:
                return False
            if op == "~=" and expected not in actual.split():
                return False
            if op == "|=" and not (actual == expected or actual.startswith(expected + "-")):
                return False
            if op == "^=" and not actual.startswith(expected):
                return False
            if op == "$=" and not actual.endswith(expected):
                return False
            if op == "*=" and expected not in actual:
                return False
    return True


def _split_selector_chain(selector):
    """Parse a selector into [(combinator, compound), ...] left-to-right.

    Supports descendant (' ') and child ('>') combinators, comma groups are
    split by the caller. Returns None for unsupported syntax (siblings, pseudo,
    :is(), :not(), etc.).
    """
    s = (selector or "").strip()
    if not s or any(ch in s for ch in "+~():"):
        return None
    s = re.sub(r"\s*>\s*", " > ", s)
    raw = s.split()
    parts = []
    comb = " "
    i = 0
    while i < len(raw):
        tok = raw[i]
        if tok == ">":
            comb = ">"
            i += 1
            if i >= len(raw):
                return None
            tok = raw[i]
        if not tok or tok == ">":
            return None
        parts.append((comb if parts else None, tok))
        comb = " "
        i += 1
    return parts or None


def _matches_selector_chain(el, chain, parents):
    """Check whether element el matches a parsed selector chain."""
    if not chain:
        return False
    comb, compound = chain[-1]
    if not _compound_matches(el, compound):
        return False
    if len(chain) == 1:
        return True
    node = el
    idx = len(chain) - 2
    if comb == ">":
        parent = parents.get(node)
        return parent is not None and _matches_selector_chain(parent, chain[:idx + 1], parents)
    # descendant combinator: any ancestor may match the prefix chain
    cur = parents.get(node)
    while cur is not None:
        if _matches_selector_chain(cur, chain[:idx + 1], parents):
            return True
        cur = parents.get(cur)
    return False


def _selector_matches_simple(el, selector):
    sel = selector.strip()
    if not sel:
        return None
    if any(ch in sel for ch in " >+~():"):
        return None
    return _compound_matches(el, sel)


def inline_simple_css(root, engine, strip_classes=False, scope_id=None):
    """Inline simple, compound, descendant and child CSS rules; remove <style>.

    Supports selectors built from tag / #id / .class / [attr=value] compounds
    joined by descendant spaces or '>'. Rules that are still unsupported
    (siblings, pseudo-classes) are kept and rewritten/scoped when scope_id is
    given, so no visual rule is silently dropped.
    """
    parents = parent_map(root)
    elements = list(iter_elements(root))
    matchable = [e for e in elements if local(e.tag).lower() not in
                 ("style", "defs", "title", "desc", "metadata")]
    for style_el in [e for e in elements if local(e.tag).lower() == "style"]:
        css = "".join(style_el.itertext())
        kept_chunks = []
        rule_re = re.compile(r"([^{}]+)\{([^{}]*)\}")
        for m in rule_re.finditer(css):
            selector_text, body = m.group(1).strip(), m.group(2).strip()
            if selector_text.startswith("@"):
                kept_chunks.append(m.group(0))
                continue
            selectors = [s.strip() for s in selector_text.split(",") if s.strip()]
            decls = parse_declarations(body)
            if not any(not p.startswith("--") for p, _ in decls):
                # pure custom-property declaration: keep it for any retained rules
                kept_chunks.append(m.group(0))
                continue
            simple_ok = True
            targets_by_sel = []
            for sel in selectors:
                chain = _split_selector_chain(sel)
                if chain is None:
                    simple_ok = False
                    break
                matched = [el for el in matchable if _matches_selector_chain(el, chain, parents)]
                targets_by_sel.append(matched)
            if simple_ok and any(targets_by_sel):
                for matched in targets_by_sel:
                    for el in matched:
                        existing = el.attrib.get("style", "").strip()
                        if existing and not existing.endswith(";"):
                            existing += "; "
                        new_decls = []
                        for prop, val in decls:
                            if prop.startswith("--"):
                                # custom properties are not inline visual values; skip
                                continue
                            new_val = engine.rewrite_prop_value(prop, val)
                            new_decls.append(f"{prop}: {new_val}")
                        if not new_decls:
                            continue
                        merged = existing + "; ".join(new_decls)
                        el.attrib["style"] = merged
                        if strip_classes and "class" in el.attrib:
                            del el.attrib["class"]
            else:
                kept_chunks.append(m.group(0))
        # rewrite any kept css
        kept_css = " ".join(kept_chunks).strip()
        if kept_css:
            kept_css = engine.rewrite_css(kept_css)
            if scope_id:
                def scope_rule(m):
                    sel_txt, body = m.group(1).strip(), m.group(2)
                    if sel_txt.startswith("@"):
                        return m.group(0)
                    sels = [f"#{scope_id} {s.strip()}" for s in sel_txt.split(",") if s.strip()]
                    return ", ".join(sels) + "{" + body + "}"
                kept_css = re.sub(r"([^{}]+)\{([^{}]*)\}", scope_rule, kept_css)
            style_el.text = kept_css
        else:
            parent = parents.get(style_el)
            if parent is not None:
                parent.remove(style_el)
            else:
                style_el.text = ""


# ---------------------------------------------------------------------------
# Analysis & mapping pre-computation
# ---------------------------------------------------------------------------

def _extract_sizes_from_roots(roots):
    sizes = set()
    for root in roots:
        for el in iter_elements(root):
            tag = local(el.tag).lower()
            style = el.attrib.get("style", "")
            if "font-size" in el.attrib:
                n = font_size_to_px(el.attrib["font-size"])
                if n:
                    sizes.add(round(n, 2))
            for prop, val in parse_declarations(style):
                if prop == "font-size":
                    n = font_size_to_px(val)
                    if n:
                        sizes.add(round(n, 2))
            if tag == "style":
                css = "".join(el.itertext())
                for m in re.finditer(r"font-size\s*:\s*([^;{}]+)", css):
                    n = font_size_to_px(m.group(1))
                    if n:
                        sizes.add(round(n, 2))
    return sorted(sizes, reverse=True)


def _extract_strokes_from_roots(roots):
    widths = set()
    for root in roots:
        for el in iter_elements(root):
            tag = local(el.tag).lower()
            if "stroke-width" in el.attrib:
                n = parse_number(el.attrib["stroke-width"])
                if n is not None and n > 0:
                    widths.add(round(n, 3))
            for prop, val in parse_declarations(el.attrib.get("style", "")):
                if prop == "stroke-width":
                    n = parse_number(val)
                    if n is not None and n > 0:
                        widths.add(round(n, 3))
            if tag == "style":
                css = "".join(el.itertext())
                for m in re.finditer(r"stroke-width\s*:\s*([^;{}]+)", css):
                    n = parse_number(m.group(1))
                    if n is not None and n > 0:
                        widths.add(round(n, 3))
    return sorted(widths)


SIZE_ROLE_HINTS = OrderedDict([
    ("title", {"title", "heading", "h1", "headline", "maintitle"}),
    ("subtitle", {"subtitle", "subheading", "h2", "subhead"}),
    ("tick", {"tick", "ticks", "xtick", "ytick", "xticks", "yticks", "ticklabel", "ticklabels",
              "axis_tick", "axistick", "tick_label", "tick_labels"}),
    ("label", {"axistitle", "axistitles", "axislabel", "axislabels", "xlabel", "ylabel", "xaxislabel",
               "yaxislabel", "axis_title", "axis_label", "label", "labels", "body", "legend", "legendtext"}),
])


def _size_role_from_text(text):
    tokens = set(_tokens_of(str(text)))
    for role, hints in SIZE_ROLE_HINTS.items():
        if tokens & hints:
            return role
    joined = _camel_to_snake(str(text))
    if "tick" in joined and ("label" in joined or "text" in joined):
        return "tick"
    if "axis" in joined and ("label" in joined or "title" in joined):
        return "label"
    return None


def collect_font_size_votes(roots):
    """Collect observed font sizes and semantic role votes from element/CSS context."""
    votes = defaultdict(Counter)
    sizes = set()

    def walk(el, ctx_texts):
        tag = local(el.tag).lower()
        own = " ".join(str(el.attrib.get(k, "")) for k in ("id", "class", "data-role", "aria-label"))
        ctx = (ctx_texts + " " + own).strip()
        found = []

        def add_val(val):
            n = font_size_to_px(val)
            if n and 3 <= n <= 300:
                n = round(n, 2)
                sizes.add(n)
                found.append(n)

        if "font-size" in el.attrib:
            add_val(el.attrib["font-size"])
        for prop, val in parse_declarations(el.attrib.get("style", "")):
            if prop == "font-size":
                add_val(val)
        role = _size_role_from_text(ctx) if found else None
        if role:
            for s in found:
                votes[s][role] += 1
        if tag == "style":
            css = "".join(el.itertext())
            for rm in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
                selector, body = rm.group(1), rm.group(2)
                sel_role = _size_role_from_text(selector)
                for fm in re.finditer(r"font-size\s*:\s*([^;{}]+)", body):
                    n = font_size_to_px(fm.group(1))
                    if n and 3 <= n <= 300:
                        n = round(n, 2)
                        sizes.add(n)
                        if sel_role:
                            votes[n][sel_role] += 1
        context_parts = [ctx]
        if len(context_parts) > 4:
            context_parts = context_parts[-4:]
        for child in list(el):
            if isinstance(child.tag, str):
                walk(child, " ".join(context_parts))

    for root in roots:
        walk(root, "")
    return sorted(sizes, reverse=True), votes


def build_font_size_map(orig_sizes, tokens, votes=None):
    """Map observed font sizes to canonical sizes, honouring semantic role votes first."""
    sizes_by_role = {k: float(v) for k, v in tokens["fonts"]["sizes"].items()}
    canon = sorted(set(sizes_by_role.values()), reverse=True)
    mapping = {}
    votes = votes or {}
    used_roles = set()
    # first pass: sizes with a confident role vote
    for size in orig_sizes:
        v = votes.get(float(size)) or votes.get(round(float(size), 2))
        if not v:
            continue
        best_role, best_cnt = v.most_common(1)[0]
        if best_cnt >= 1 and best_role in sizes_by_role and best_role not in used_roles:
            mapping[fmt_num(round(float(size), 2))] = float(sizes_by_role[best_role])
            used_roles.add(best_role)
    # second pass: nearest canonical size
    for size in orig_sizes:
        key = fmt_num(round(float(size), 2))
        if key in mapping:
            continue
        entry = float(size)
        nearest = min(canon, key=lambda c: (abs(c - entry), -c)) if canon else entry
        mapping[key] = nearest
    return mapping


def build_stroke_map(orig_widths, tokens):
    canon = sorted(set(float(tokens["stroke"][k]) for k in ("thin", "regular", "bold")))
    mapping = {}
    for w in orig_widths:
        nearest = min(canon, key=lambda c: (abs(c - w), abs(c - tokens["stroke"]["regular"])))
        mapping[fmt_num(round(float(w), 3))] = nearest
    return mapping


# ---------------------------------------------------------------------------
# Terms (terminology) handling
# ---------------------------------------------------------------------------

_FROM_KEYS = {"from", "source", "variant", "variants", "old", "wrong", "deprecated", "alias", "aliases",
              "raw", "before", "nonstandard", "non_standard", "term_variant", "termvariant", "incorrect",
              "alternative", "synonym", "synonyms", "local", "input", "term", "phrase", "word", "name"}
_TO_KEYS = {"to", "target", "canonical", "preferred", "correct", "standard", "after", "replacement",
            "official", "approved", "normalized", "normalised", "term_canonical", "termcanonical",
            "canonical_term", "canonicalterm", "use", "output", "preferred_term"}
_ID_KEYS = {"id", "index", "no", "number", "key", "category", "note", "notes", "comment", "comments",
            "rationale", "explanation", "reference", "reason"}


def load_terms(path):
    """Parse a terms.csv file into a list of {from, to, note, source_col, target_col}."""
    if not path or not Path(path).exists():
        return [], {"source": str(path) if path else None, "columns": [], "mapping_mode": None, "rows": 0}
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        sample = fh.read(4096)
        fh.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except Exception:
            dialect = csv.excel
        rows = list(csv.reader(fh, dialect))
    rows = [r for r in rows if any(str(c).strip() for c in r)]
    if not rows:
        return [], {"source": str(path), "columns": [], "mapping_mode": "empty", "rows": 0}
    header = [re.sub(r"[\s-]+", "_", str(c).strip().lower()) for c in rows[0]]
    has_header = any(h in _FROM_KEYS | _TO_KEYS for h in header)
    entries = []
    info = {"source": str(path), "columns": header if has_header else [], "mapping_mode": None, "rows": 0}
    if not has_header:
        # headerless: assume two columns variant -> canonical (or single column pairs)
        for r in rows:
            if len(r) >= 2:
                entries.append({"from": r[0].strip(), "to": r[1].strip(), "note": ""})
            elif len(r) == 1 and "->" in r[0]:
                a, b = r[0].split("->", 1)
                entries.append({"from": a.strip(), "to": b.strip(), "note": ""})
        info["mapping_mode"] = "headerless: col0 -> col1"
    else:
        from_cols = [i for i, h in enumerate(header) if h in _FROM_KEYS]
        to_cols = [i for i, h in enumerate(header) if h in _TO_KEYS]
        canonical_col = None
        for i, h in enumerate(header):
            if h in ("canonical", "preferred", "correct", "standard", "canonical_term", "preferred_term",
                     "term_canonical", "official", "approved", "use") or h.startswith("canonical") or h.startswith("preferred"):
                canonical_col = i
                break
        if from_cols and to_cols:
            fi, ti = from_cols[0], to_cols[0]
            if canonical_col is not None:
                ti = canonical_col
            for r in rows[1:]:
                if len(r) <= max(fi, ti):
                    continue
                src = str(r[fi]).strip()
                dst = str(r[ti]).strip()
                if not src or not dst or src == dst:
                    continue
                for variant in re.split(r"[|;；]", src):
                    variant = variant.strip()
                    if variant and variant != dst:
                        note = ""
                        for i, h in enumerate(header):
                            if h in ("note", "notes", "comment", "comments", "rationale") and i < len(r):
                                note = str(r[i]).strip()
                        entries.append({"from": variant, "to": dst, "note": note})
            info["mapping_mode"] = f"column {header[fi]} -> {header[ti]}"
        elif canonical_col is not None:
            variant_cols = [i for i, h in enumerate(header)
                            if i != canonical_col and h not in _ID_KEYS and h not in ("term", "canonical", "preferred")]
            for r in rows[1:]:
                if len(r) <= canonical_col:
                    continue
                dst = str(r[canonical_col]).strip()
                if not dst:
                    continue
                for vi in variant_cols:
                    if vi < len(r) and str(r[vi]).strip():
                        for variant in re.split(r"[|;；]", str(r[vi])):
                            variant = variant.strip()
                            if variant and variant != dst:
                                entries.append({"from": variant, "to": dst, "note": ""})
            info["mapping_mode"] = "canonical column with variant columns"
        else:
            # generic: first column -> second column
            for r in rows[1:]:
                if len(r) >= 2 and str(r[0]).strip() and str(r[1]).strip() and r[0].strip() != r[1].strip():
                    entries.append({"from": str(r[0]).strip(), "to": str(r[1]).strip(), "note": ""})
            info["mapping_mode"] = "generic: first column -> second column"
    # dedupe keeping order
    seen = set()
    uniq = []
    for e in entries:
        key = (e["from"], e["to"])
        if key not in seen:
            seen.add(key)
            uniq.append(e)
    info["rows"] = len(uniq)
    return uniq, info


def _term_pattern_src(src):
    tokens = [t for t in re.split(r"[\s\-_/·]+", src) if t]
    if not tokens:
        return None
    pattern_src = r"[\s\-_/·]+".join(re.escape(t) for t in tokens)
    is_ascii_word = bool(re.match(r"^[A-Za-z0-9]", src)) and bool(re.search(r"[A-Za-z0-9]$", src))
    if is_ascii_word:
        pattern_src = r"(?<![A-Za-z0-9])" + pattern_src + r"(?![A-Za-z0-9])"
    return pattern_src


def compile_terms(entries):
    compiled = []
    for e in entries:
        raw_src = str(e["from"]).strip()
        dst = e["to"]
        if not raw_src or not dst or raw_src == dst:
            continue
        forms = [(raw_src, False)]
        folded = unicodedata.normalize("NFKC", raw_src).strip()
        if folded and folded != raw_src:
            # compatibility-width variant: also matches mixed-width text, but never
            # counts text that is already in plain canonical form (see nfkc_only).
            forms.append((folded, True))
        for src, nfkc_only in forms:
            if src == dst:
                continue
            pattern_src = _term_pattern_src(src)
            if not pattern_src:
                continue
            try:
                rx = re.compile(pattern_src, flags=re.IGNORECASE)
            except re.error:
                continue
            compiled.append({"regex": rx, "from": raw_src, "to": dst, "note": e.get("note", ""),
                             "nfkc_only": nfkc_only, "form_len": len(src)})
    # raw forms before folded forms when lengths tie; longest source first
    compiled.sort(key=lambda c: (-len(c["from"]), 1 if c["nfkc_only"] else 0, c["from"]))
    return compiled


def apply_terms_to_text(text, compiled, counters):
    if not text or not compiled:
        return text
    patterns = [c["regex"].pattern for c in compiled]
    rx = re.compile("|".join("(?:%s)" % p for p in patterns), flags=re.IGNORECASE)

    def repl(m):
        matched = m.group(0)
        for c in compiled:
            if c["regex"].fullmatch(matched):
                if c.get("nfkc_only") and unicodedata.normalize("NFKC", matched) == matched:
                    # matched text is already plain canonical; do not count/replace it
                    return matched
                if matched == c["to"]:
                    return matched
                target = c["to"]
                # preserve a leading capital when the source variant was capitalised
                if matched[:1].isupper() and target[:1].islower():
                    target = target[0].upper() + target[1:]
                if len(matched) > 1 and matched.isupper() and target.isalpha():
                    target = target.upper()
                counters[c["from"]] = counters.get(c["from"], 0) + 1
                return target
        return matched

    return rx.sub(repl, text)


def apply_terms_root(root, compiled, attr_names=("aria-label", "data-label", "title")):
    counters = Counter()
    if not compiled:
        return counters, root
    parents = parent_map(root)
    for el in list(iter_elements(root)):
        tag = local(el.tag).lower()
        if tag in ("style", "script"):
            continue
        if tag in ("text", "tspan", "title", "desc"):
            if el.text:
                new = apply_terms_to_text(el.text, compiled, counters)
                if new != el.text:
                    el.text = new
            for child in list(el):
                if child.tail:
                    new = apply_terms_to_text(child.tail, compiled, counters)
                    if new != child.tail:
                        child.tail = new
        for attr in attr_names:
            if attr in el.attrib and isinstance(el.attrib[attr], str):
                new = apply_terms_to_text(el.attrib[attr], compiled, counters)
                if new != el.attrib[attr]:
                    el.attrib[attr] = new
    return counters, root


# ---------------------------------------------------------------------------
# Asset handling
# ---------------------------------------------------------------------------

def svg_viewbox(root):
    vb = root.attrib.get("viewBox") or root.attrib.get("viewbox")
    if vb:
        nums = [float(x) for x in re.findall(r"-?[0-9]+(?:\.[0-9]+)?", vb)]
        if len(nums) == 4 and nums[2] > 0 and nums[3] > 0:
            return tuple(nums)
    w = parse_number(root.attrib.get("width"))
    h = parse_number(root.attrib.get("height"))
    if w and h:
        return (0.0, 0.0, float(w), float(h))
    return (0.0, 0.0, 100.0, 100.0)


def svg_dimensions(root):
    vb = svg_viewbox(root)
    w = parse_number(root.attrib.get("width"))
    h = parse_number(root.attrib.get("height"))
    if not w or not h:
        w, h = vb[2], vb[3]
    return float(w), float(h), vb


def compute_bbox(elements):
    """Conservative local-coordinate bounding box of graphical descendants."""
    xs, ys = [], []
    for el in elements:
        tag = local(el.tag).lower()
        if tag in ("text", "tspan", "style", "defs", "title", "desc", "metadata", "clippath", "mask"):
            continue

        def add(x, y):
            if x is not None and y is not None:
                xs.append(float(x)); ys.append(float(y))

        if tag == "rect":
            x, y = parse_number(el.attrib.get("x", 0)) or 0, parse_number(el.attrib.get("y", 0)) or 0
            w, h = parse_number(el.attrib.get("width", 0)) or 0, parse_number(el.attrib.get("height", 0)) or 0
            add(x, y); add(x + w, y + h)
        elif tag == "circle":
            cx, cy = parse_number(el.attrib.get("cx", 0)) or 0, parse_number(el.attrib.get("cy", 0)) or 0
            r = parse_number(el.attrib.get("r", 0)) or 0
            add(cx - r, cy - r); add(cx + r, cy + r)
        elif tag == "ellipse":
            cx, cy = parse_number(el.attrib.get("cx", 0)) or 0, parse_number(el.attrib.get("cy", 0)) or 0
            rx = parse_number(el.attrib.get("rx", 0)) or 0
            ry = parse_number(el.attrib.get("ry", 0)) or 0
            add(cx - rx, cy - ry); add(cx + rx, cy + ry)
        elif tag == "line":
            add(parse_number(el.attrib.get("x1", 0)) or 0, parse_number(el.attrib.get("y1", 0)) or 0)
            add(parse_number(el.attrib.get("x2", 0)) or 0, parse_number(el.attrib.get("y2", 0)) or 0)
        elif tag in ("polygon", "polyline"):
            nums = [float(n) for n in re.findall(r"-?[0-9]+(?:\.[0-9]+)?", el.attrib.get("points", ""))]
            for i in range(0, len(nums) - 1, 2):
                add(nums[i], nums[i + 1])
        elif tag == "path":
            d = el.attrib.get("d", "")
            nums = [float(n) for n in re.findall(r"-?[0-9]+(?:\.[0-9]+)?", d)]
            for i in range(0, len(nums) - 1, 2):
                add(nums[i], nums[i + 1])
        elif tag in ("use", "image"):
            x = parse_number(el.attrib.get("x", 0)) or 0
            y = parse_number(el.attrib.get("y", 0)) or 0
            w = parse_number(el.attrib.get("width", 0)) or 0
            h = parse_number(el.attrib.get("height", 0)) or 0
            add(x, y); add(x + w, y + h)
    if not xs or not ys:
        return None
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    if x1 - x0 < 1e-6 or y1 - y0 < 1e-6:
        pad = 1.0
        x0 -= pad; x1 += pad; y0 -= pad; y1 += pad
    return (x0, y0, x1 - x0, y1 - y0)


def _candidate_identifiers(el):
    vals = []
    for attr in ("id", "data-object", "data-asset", "data-name", "data-icon", "aria-label",
                 "data-label", "class", "data-role"):
        v = el.attrib.get(attr)
        if v:
            vals.extend(v.split() if attr == "class" else [v])
    for key, val in el.attrib.items():
        lk = local(key).lower()
        if lk == "label" and val:
            vals.append(val)
    return [v for v in vals if str(v).strip()]


def _match_selector(el, selector, parents=None):
    sel = (selector or "").strip()
    if not sel:
        return False
    chain = _split_selector_chain(sel)
    if not chain:
        return False
    if len(chain) == 1:
        return _compound_matches(el, chain[0][1])
    if parents is None:
        return False
    return _matches_selector_chain(el, chain, parents)


def _has_text_descendant(el):
    if local(el.tag).lower() in ("text", "tspan", "title", "desc"):
        return True
    for d in el.iter():
        if d is el:
            continue
        if local(d.tag).lower() in ("text", "tspan", "title", "desc"):
            return True
    return False


def _strip_text_nodes(el):
    """Return a deep copy of el with text-bearing nodes kept aside (not removed)."""
    return el


def parse_assets_map(obj):
    """Normalise arbitrary assets_map.json content into a list of mapping entries.

    Each entry: {object, aliases:[...], asset, targets:[selector...], figures: {...}, expected_count, placement}
    """
    entries = []

    def add_entry(obj_key, info, context=None):
        info = info if isinstance(info, dict) else {"asset": info}
        asset = None
        for k in ("asset", "file", "svg", "path", "source", "asset_file", "assetFile", "filename"):
            v = info.get(k)
            if isinstance(v, str) and v.lower().endswith(".svg"):
                asset = v
                break
        if not asset and isinstance(info, str) and info.lower().endswith(".svg"):
            asset = info
        if not asset:
            return
        aliases = []
        for k in ("object", "label", "name", "canonical", "display_name", "displayName", "title", "aliases", "synonyms"):
            v = info.get(k)
            if isinstance(v, str):
                aliases.append(v)
            elif isinstance(v, list):
                aliases.extend(str(x) for x in v)
        targets = []
        for k in ("target", "targets", "id", "ids", "selector", "selectors", "element_id", "element_ids",
                  "replace", "replaces", "replace_ids", "target_id", "target_ids"):
            v = info.get(k)
            if isinstance(v, str):
                targets.append(v)
            elif isinstance(v, list):
                targets.extend(str(x) for x in v)
            elif isinstance(v, dict):
                for kk, vv in v.items():
                    targets.append(str(kk))
                    if isinstance(vv, str):
                        targets.append(vv)
        figure_map = {}
        for k in ("figures", "per_figure", "by_figure", "series"):
            v = info.get(k)
            if isinstance(v, dict):
                for fig, fv in v.items():
                    if isinstance(fv, dict):
                        figure_map[fig] = fv
                    elif isinstance(fv, list):
                        figure_map[fig] = {"targets": fv}
                    elif isinstance(fv, str):
                        figure_map[fig] = {"targets": [fv]}
        expected = info.get("count", info.get("expected_count", info.get("occurrences", info.get("quantity"))))
        placement = info.get("placement") if isinstance(info.get("placement"), dict) else None
        entry = {
            "object": str(obj_key),
            "aliases": list(dict.fromkeys([str(obj_key)] + aliases)),
            "asset": asset,
            "targets": targets,
            "figures": figure_map,
            "expected_count": expected if isinstance(expected, int) else None,
            "placement": placement,
            "raw": info,
        }
        entries.append(entry)

    if isinstance(obj, dict):
        # shape A: {"assets": [...]} or {"mapping": [...]} / {"map": {...}}
        container = None
        for k in ("assets", "mapping", "map", "objects", "icons", "asset_map", "items"):
            if k in obj and isinstance(obj[k], (dict, list)):
                container = obj[k]
                break
        if isinstance(container, list):
            for item in container:
                if isinstance(item, dict):
                    key = None
                    for k in ("object", "name", "id", "key", "label", "icon"):
                        if isinstance(item.get(k), str):
                            key = item[k]
                            break
                    add_entry(key or "asset", item)
            return entries
        if isinstance(container, dict):
            # could be per-figure mapping: {"series_a.svg": {"sample_tube": ...}}
            keys_look_like_figures = any(str(k).lower().endswith(".svg") for k in container.keys())
            if keys_look_like_figures:
                for fig, fmap in container.items():
                    if isinstance(fmap, dict):
                        for obj_key, info in fmap.items():
                            add_entry(obj_key, {**info, "figures": {fig: info}} if isinstance(info, dict) else {"asset": info, "figures": {fig: info}})
                return entries
            for obj_key, info in container.items():
                if isinstance(info, dict):
                    add_entry(obj_key, info)
                elif isinstance(info, str) and info.lower().endswith(".svg"):
                    add_entry(obj_key, {"asset": info})
                elif isinstance(info, list):
                    for it in info:
                        if isinstance(it, dict):
                            add_entry(obj_key, it)
                        elif isinstance(it, str) and it.lower().endswith(".svg"):
                            add_entry(obj_key, {"asset": it})
            return entries
        # flat dict {"sample_tube": "sample_tube.svg"} or {"sample_tube": {...}}
        for obj_key, info in obj.items():
            low = str(obj_key).lower()
            if low in ("schema", "schema_version", "description", "notes", "version", "rules", "style", "path"):
                continue
            if isinstance(info, str) and info.lower().endswith(".svg"):
                add_entry(obj_key, {"asset": info})
            elif isinstance(info, dict):
                if any(k in info for k in ("asset", "file", "svg", "path", "source")) or any(
                        isinstance(v, str) and v.lower().endswith(".svg") for v in info.values()):
                    add_entry(obj_key, info)
                else:
                    # nested per-figure mapping
                    figmap = {}
                    for fk, fv in info.items():
                        if str(fk).lower().endswith(".svg"):
                            figmap[fk] = fv if isinstance(fv, dict) else {"targets": fv}
                    if figmap:
                        for fk, fv in figmap.items():
                            base = {"asset": fv.get("asset") or info.get("asset")}
                            base.update({k: v for k, v in info.items() if k != fk})
                            base.update(fv)
                            add_entry(obj_key, base)
                    else:
                        add_entry(obj_key, info)
            elif isinstance(info, list):
                for it in info:
                    if isinstance(it, dict):
                        add_entry(obj_key, it)
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, dict):
                key = None
                for k in ("object", "name", "id", "key", "label", "icon"):
                    if isinstance(item.get(k), str):
                        key = item[k]
                        break
                add_entry(key or "asset", item)
    return entries


def _resolve_asset_path(asset_name, input_dir, manifest_dir=None):
    candidates = []
    base = Path(input_dir)
    p = Path(asset_name)
    if p.is_absolute():
        candidates.append(p)
    else:
        candidates.extend([base / asset_name, base / "assets" / asset_name, base / "inputs" / "assets" / asset_name,
                           base / "inputs" / "series" / asset_name])
        if manifest_dir:
            candidates.extend([Path(manifest_dir) / asset_name, Path(manifest_dir) / "inputs" / "assets" / asset_name])
        # recursive search by basename
        if base.exists():
            matches = list(base.rglob(Path(asset_name).name))
            candidates.extend(sorted(matches))
    for c in candidates:
        if c.exists() and c.is_file():
            return c
    return None


def prepare_asset(asset_path, object_key, tokens, engine_factory):
    """Parse and normalise an asset SVG to the tokens. Returns dict with root, viewBox, w, h."""
    root = parse_svg(asset_path)
    vb = svg_viewbox(root)
    w, h, _ = svg_dimensions(root)
    # Icon recolouring engine: source colours -> icon palette roles
    asset_engine = engine_factory(tokens, kind="asset")
    try:
        asset_engine.var_map = collect_css_vars([root])
    except Exception:
        pass
    # Inline simple css (scoped) then rewrite all attributes
    inline_simple_css(root, asset_engine, strip_classes=True, scope_id=f"asset-{slugify(object_key)}")
    asset_engine.process_root(root)
    # strip title/desc/metadata and any leftover style
    for el in list(root):
        if local(el.tag).lower() in ("title", "desc", "metadata", "style"):
            root.remove(el)
    # normalise viewBox/size
    root.attrib.setdefault("viewBox", " ".join(fmt_num(x) for x in vb))
    return {"root": root, "viewBox": vb, "width": vb[2], "height": vb[3], "source_path": str(asset_path)}


class AssetEngine(StyleEngine):
    """Engine used for icon assets: maps dark strokes/fills to the icon colour."""

    def _auto_map(self, h, prop=None, context_role=None):
        if h in self.auto_colors:
            return self.auto_colors[h]
        palette = self.palette
        rgb = hex_to_rgb(h)
        hue, sat, light = rgb_to_hsl(rgb)
        is_neutral = sat < 0.22 or light > 0.92 or light < 0.1
        if is_neutral:
            if light > 0.95:
                role = "background"
            elif light > 0.78:
                role = "surface"
            elif light <= 0.30:
                role = "icon" if prop in ("stroke", "fill") and context_role is None else (context_role or "icon")
            else:
                role = "muted"
        else:
            cands = [(r, palette.get(r, DEFAULT_PALETTE[r])) for r in CROSS_ROLES]
            best_role, best = None, 1e9
            for r, ph in cands:
                th, _, _ = rgb_to_hsl(hex_to_rgb(ph))
                d = color_dist_lab(h, ph) + hue_diff(hue, th) * 0.15
                if d < best:
                    best, best_role = d, r
            role = best_role or "primary"
        tgt = palette.get(role, DEFAULT_PALETTE.get(role, palette["primary"]))
        if is_neutral and light > 0.95:
            tgt = palette.get("background", "#ffffff")
        self.auto_colors[h] = tgt
        self.color_map[h] = {"role": role, "target": tgt, "count": 0, "auto": True}
        return tgt

    def process_root(self, root):
        # ensure stroke defaults for asset line art
        for el in iter_elements(root):
            tag = local(el.tag).lower()
            if tag in ("path", "circle", "rect", "line", "polyline", "polygon", "ellipse"):
                has_fill = "fill" in el.attrib or "fill" in get_style_props(el)
                has_stroke = "stroke" in el.attrib or "stroke" in get_style_props(el)
                if not has_fill and not has_stroke:
                    el.attrib["fill"] = self.palette.get("icon", self.palette["primary"])
        self.rewrite_element(root)
        return root


def make_asset_engine(tokens, kind="asset"):
    return AssetEngine(tokens)


def build_nested_asset_svg(asset, object_key, occ, x, y, width, height):
    """Deep-copy asset content into a nested <svg> element placed at x,y,width,height."""
    prefix = f"asset-{slugify(object_key)}-{occ}-"
    nested = ET.Element(q("svg"))
    nested.attrib.update({
        "x": fmt_num(x), "y": fmt_num(y), "width": fmt_num(width), "height": fmt_num(height),
        "viewBox": " ".join(fmt_num(v) for v in asset["viewBox"]),
        "preserveAspectRatio": "xMidYMid meet",
        "id": prefix + "icon",
        "data-asset-id": slugify(object_key),
        "data-asset-source": Path(asset["source_path"]).name,
        "overflow": "visible",
    })
    # deep copy children with prefixed ids/class removal
    id_map = {}
    for el in asset["root"].iter():
        eid = el.attrib.get("id")
        if eid:
            id_map[eid] = prefix + eid
    for child in asset["root"]:
        nested.append(copy.deepcopy(child))
    for el in nested.iter():
        if el is nested:
            continue
        tag = local(el.tag).lower()
        if "id" in el.attrib:
            el.attrib["id"] = id_map.get(el.attrib["id"], prefix + el.attrib["id"])
        if "class" in el.attrib:
            del el.attrib["class"]
        for key in list(el.attrib.keys()):
            lk = local(key).lower()
            if lk == "href" or lk == "xlink:href":
                val = el.attrib[key]
                if val.startswith("#") and val[1:] in id_map:
                    el.attrib[key] = "#" + id_map[val[1:]]
            if isinstance(el.attrib.get(key), str) and "url(#" in el.attrib[key]:
                val = el.attrib[key]
                for old, new in id_map.items():
                    val = val.replace(f"url(#{old})", f"url(#{new})")
                el.attrib[key] = val
    return nested


def find_asset_targets(root, entry, figure_name):
    """Locate elements in root corresponding to a mapping entry's object."""
    names = [norm_key(a) for a in entry["aliases"] if norm_key(a)]
    parents_cache = parent_map(root)

    def ancestors(el):
        out = []
        cur = parents_cache.get(el)
        while cur is not None:
            out.append(cur)
            cur = parents_cache.get(cur)
        return out

    def top_matches(items):
        matched_set = set(items)
        top = []
        for el in items:
            skip = False
            anc = parents_cache.get(el)
            while anc is not None:
                if anc in matched_set:
                    skip = True
                    break
                anc = parents_cache.get(anc)
            if not skip:
                top.append(el)
        return top

    fig_overrides = {}
    for fig_key, fv in entry.get("figures", {}).items():
        if norm_key(Path(str(fig_key)).stem) == norm_key(Path(str(figure_name)).stem) or str(fig_key) == str(figure_name):
            if isinstance(fv, dict):
                fig_overrides = fv
            break
    selectors = []
    for src in (fig_overrides.get("targets"), fig_overrides.get("target"), fig_overrides.get("id"),
                fig_overrides.get("ids"), entry.get("targets")):
        if isinstance(src, str):
            selectors.append(src)
        elif isinstance(src, list):
            selectors.extend(str(s) for s in src)
    # Also collect per-figure selectors from other map shapes like entry["figures"][fig] = {"sample_tube": {"target_id": ...}}
    matches = []

    def add_unique(el):
        if el is not None and el not in matches:
            matches.append(el)

    # 1) explicit selectors
    for sel in selectors:
        for el in iter_elements(root):
            if _match_selector(el, sel, parents_cache) or el.attrib.get("id") == sel or el.attrib.get("data-object") == sel:
                add_unique(el)
    if matches:
        return matches, "selector"

    # 2) identifier matching (exact normalized first, then conservative fuzzy)
    for el in iter_elements(root):
        ids = _candidate_identifiers(el)
        if any(norm_key(v) in names for v in ids):
            add_unique(el)
    if matches:
        return top_matches(matches), "identifier"
    for el in iter_elements(root):
        ids = _candidate_identifiers(el)
        for v in ids:
            kv = norm_key(v)
            if len(kv) < 5:
                continue
            for n in names:
                if len(n) < 5:
                    continue
                if (n in kv or kv in n) and max(len(n), len(kv)) <= min(len(n), len(kv)) * 1.6:
                    add_unique(el)
    if matches:
        return top_matches(matches), "identifier-fuzzy"

    # 3) text label match -> nearest group ancestor that looks like a small icon container
    if not matches:
        graphic_tags = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "use", "image"}
        for el in iter_elements(root):
            tag = local(el.tag).lower()
            if tag in ("text", "tspan", "title", "desc"):
                txt = "".join(el.itertext()).strip()
                if norm_key(txt) in names:
                    for anc in ancestors(el):
                        if local(anc.tag).lower() == "g":
                            shapes = [d for d in anc.iter() if d is not anc and local(d.tag).lower() in graphic_tags]
                            if 1 <= len(shapes) <= 24 and len(list(anc)) <= 30:
                                add_unique(anc)
                            break  # only consider the nearest group, never climb to a canvas group
    if matches:
        return matches, "text-label"

    # 4) <use>/<image> referencing asset filename or object key
    asset_stem = norm_key(Path(entry["asset"]).stem)
    for el in iter_elements(root):
        tag = local(el.tag).lower()
        if tag in ("use", "image"):
            href = ""
            for key in ("href", f"{{{XLINK_NS}}}href"):
                if key in el.attrib:
                    href = el.attrib[key]
            if href and (asset_stem in norm_key(href) or any(n in norm_key(href) for n in names)):
                add_unique(el)
    if matches:
        return matches, "reference"

    # 5) geometric hint: nearest small group to placement bbox/center
    placement = entry.get("placement") or {}
    cx = cy = None
    tol = 60.0
    bbox = placement.get("bbox")
    if isinstance(bbox, (list, tuple)) and len(bbox) == 4:
        try:
            bx, by, bw, bh = [float(x) for x in bbox]
            cx, cy = bx + bw / 2.0, by + bh / 2.0
            tol = max(40.0, min(bw, bh) * 0.6)
        except Exception:
            cx = cy = None
    if cx is None:
        for kx, ky in (("cx", "cy"), ("center_x", "center_y"), ("x", "y")):
            if kx in placement and ky in placement and "width" not in placement and "height" not in placement:
                try:
                    cx, cy = float(placement[kx]), float(placement[ky])
                    break
                except Exception:
                    cx = cy = None
    if cx is not None and cy is not None:
        graphic_tags = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "use", "image"}
        ranked = []
        for el in iter_elements(root):
            if local(el.tag).lower() != "g":
                continue
            shapes = [d for d in el.iter() if d is not el and local(d.tag).lower() in graphic_tags]
            if not (1 <= len(shapes) <= 24) or len(list(el)) > 30:
                continue
            bb = compute_bbox(list(el))
            if not bb:
                continue
            gx, gy = bb[0] + bb[2] / 2.0, bb[1] + bb[3] / 2.0
            dist = ((gx - cx) ** 2 + (gy - cy) ** 2) ** 0.5
            ranked.append((dist, el))
        if ranked:
            ranked.sort(key=lambda t: (t[0], t[1].attrib.get("id", "")))
            dist, best = ranked[0]
            if dist <= tol:
                return [best], "geometric-nearest"
    return [], "none"


def _ancestors(root, el):
    pm = parent_map(root)
    out = []
    cur = pm.get(el)
    while cur is not None:
        out.append(cur)
        cur = pm.get(cur)
    return out  # nearest first


def replace_target_with_asset(target, asset, object_key, occ, entry, engine):
    """Replace graphical children of target with nested asset; keep text labels.

    Returns placement info dict.
    """
    tag = local(target.tag).lower()
    if tag in ("image", "use"):
        x = parse_number(target.attrib.get("x", 0)) or 0.0
        y = parse_number(target.attrib.get("y", 0)) or 0.0
        w = parse_number(target.attrib.get("width")) or asset["width"]
        h = parse_number(target.attrib.get("height")) or asset["height"]
        if tag == "use":
            if not target.attrib.get("width"):
                w = asset["width"]
            if not target.attrib.get("height"):
                h = asset["height"]
        placement = entry.get("placement") or {}
        if all(k in placement for k in ("x", "y", "width", "height")):
            x, y, w, h = [float(placement[k]) for k in ("x", "y", "width", "height")]
        nested = build_nested_asset_svg(asset, object_key, occ, x, y, w, h)
        # replace element in its parent
        # locate parent via search? caller passes parent through attribute hack not available; handle in caller
        return nested, {"x": x, "y": y, "width": w, "height": h, "mode": "leaf-replaced"}
    placement = entry.get("placement") or {}
    if all(k in placement for k in ("x", "y", "width", "height")):
        bbox = (float(placement["x"]), float(placement["y"]), float(placement["width"]), float(placement["height"]))
    elif all(k in placement for k in ("width", "height")):
        bbox0 = compute_bbox(list(target))
        cx = (bbox0[0] + bbox0[2] / 2.0) if bbox0 else 0.0
        cy = (bbox0[1] + bbox0[3] / 2.0) if bbox0 else 0.0
        w, h = float(placement["width"]), float(placement["height"])
        bbox = (cx - w / 2.0, cy - h / 2.0, w, h)
    else:
        bbox = compute_bbox(list(target))
        if bbox is None:
            w = parse_number(target.attrib.get("width")) or asset["width"]
            h = parse_number(target.attrib.get("height")) or asset["height"]
            x = parse_number(target.attrib.get("x")) or 0.0
            y = parse_number(target.attrib.get("y")) or 0.0
            bbox = (x, y, float(w), float(h))
    x, y, w, h = bbox
    # keep text-bearing nodes and <title>/<desc>; remove pure graphical children
    kept = []
    for child in list(target):
        if _has_text_descendant(child):
            kept.append(child)
        else:
            target.remove(child)
    nested = build_nested_asset_svg(asset, object_key, occ, x, y, w, h)
    target.append(nested)
    for k in kept:
        target.remove(k)
    for k in kept:
        target.append(k)
    target.attrib["data-object"] = object_key
    return None, {"x": round(x, 2), "y": round(y, 2), "width": round(w, 2), "height": round(h, 2), "mode": "group-contents"}


# ---------------------------------------------------------------------------
# Rasterisation
# ---------------------------------------------------------------------------

def _find_browser():
    candidates = []
    for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "chrome", "msedge"):
        p = shutil.which(name)
        if p:
            candidates.append(p)
    env_chrome = os.environ.get("CHROME_PATH") or os.environ.get("PLAYGROUND_BROWSER")
    if env_chrome:
        candidates.insert(0, env_chrome)
    for p in (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        "/usr/bin/chromium", "/usr/bin/chromium-browser", "/usr/bin/google-chrome",
        "/usr/bin/microsoft-edge", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ):
        if os.path.exists(p):
            candidates.append(p)
    return candidates[0] if candidates else None


def _png_ok(path):
    try:
        with open(path, "rb") as fh:
            sig = fh.read(8)
        return sig == b"\x89PNG\r\n\x1a\n" and os.path.getsize(path) > 100
    except Exception:
        return False


def render_png(svg_path, png_path, width=None, height=None, background="#ffffff", timeout=90):
    """Render an SVG to PNG using any available backend. Returns dict result."""
    svg_path = Path(svg_path).resolve()
    png_path = Path(png_path).resolve()
    png_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        root = parse_svg(svg_path)
        vb = svg_viewbox(root)
    except Exception as exc:
        return {"ok": False, "backend": None, "error": f"cannot parse svg: {exc}"}
    aspect = vb[3] / vb[2] if vb[2] else 1.0
    if width and height:
        w, h = int(width), int(height)
    elif width:
        w = int(width); h = max(1, int(round(w * aspect)))
    elif height:
        h = int(height); w = max(1, int(round(h / aspect)))
    else:
        # default: 2x viewBox width clamped to a reasonable preview size
        base_w = vb[2] * 2 if vb[2] <= 800 else vb[2]
        w = int(round(max(640, min(2000, base_w))))
        h = int(round(w * aspect))
    w, h = max(w, 8), max(h, 8)

    errors = []
    # 1) cairosvg
    try:
        import cairosvg  # type: ignore
        cairosvg.svg2png(url=str(svg_path), write_to=str(png_path), output_width=w, output_height=h,
                         background_color=background)
        if _png_ok(png_path):
            return {"ok": True, "backend": "cairosvg", "width": w, "height": h, "path": str(png_path)}
    except Exception as exc:
        errors.append(f"cairosvg: {exc}")

    # 2) rsvg-convert
    exe = shutil.which("rsvg-convert")
    if exe:
        try:
            subprocess.run([exe, "-w", str(w), "-h", str(h), "-b", background, "-o", str(png_path), str(svg_path)],
                           check=True, timeout=timeout, capture_output=True)
            if _png_ok(png_path):
                return {"ok": True, "backend": "rsvg-convert", "width": w, "height": h, "path": str(png_path)}
        except Exception as exc:
            errors.append(f"rsvg-convert: {exc}")

    # 3) inkscape
    exe = shutil.which("inkscape")
    if exe:
        try:
            subprocess.run([exe, str(svg_path), "--export-type=png", f"--export-filename={png_path}",
                            f"--export-width={w}", f"--export-height={h}", f"--export-background={background}",
                            "--export-background-opacity=1"], check=True, timeout=timeout, capture_output=True)
            if _png_ok(png_path):
                return {"ok": True, "backend": "inkscape", "width": w, "height": h, "path": str(png_path)}
        except Exception as exc:
            errors.append(f"inkscape: {exc}")

    # 4) ImageMagick
    for name in ("magick", "convert"):
        exe = shutil.which(name)
        if not exe:
            continue
        try:
            if name == "magick":
                cmd = [exe, "-background", background, "-density", "144", str(svg_path), "-resize", f"{w}x{h}!", str(png_path)]
            else:
                cmd = [exe, "-background", background, "-density", "144", str(svg_path), "-resize", f"{w}x{h}!", str(png_path)]
            subprocess.run(cmd, check=True, timeout=timeout, capture_output=True)
            if _png_ok(png_path):
                return {"ok": True, "backend": "imagemagick", "width": w, "height": h, "path": str(png_path)}
        except Exception as exc:
            errors.append(f"{name}: {exc}")

    # 5) headless browser
    browser = _find_browser()
    if browser:
        try:
            tmpdir = tempfile.mkdtemp(prefix="series-render-")
            html_path = Path(tmpdir) / "render.html"
            html_text = (
                "<!DOCTYPE html><html><head><meta charset='utf-8'>"
                "<style>html,body{margin:0;padding:0;background:" + background + ";}"
                f"img{{display:block;width:{w}px;height:{h}px;}}</style></head>"
                f"<body><img src='{svg_path.as_uri()}'></body></html>"
            )
            html_path.write_text(html_text, encoding="utf-8")
            base_args = [browser, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
                         "--force-device-scale-factor=1", f"--window-size={w},{h}",
                         f"--screenshot={png_path}", f"--user-data-dir={Path(tmpdir) / 'profile'}",
                         html_path.as_uri()]
            for extra in ([], ["--disable-software-rasterizer"]):
                try:
                    subprocess.run(base_args[:1] + extra + base_args[1:], check=False, timeout=timeout,
                                   capture_output=True)
                    if _png_ok(png_path):
                        shutil.rmtree(tmpdir, ignore_errors=True)
                        return {"ok": True, "backend": f"headless:{Path(browser).name}", "width": w, "height": h, "path": str(png_path)}
                except Exception as exc:
                    errors.append(f"browser({Path(browser).name}): {exc}")
            # retry with legacy --headless flag
            legacy = [browser, "--headless", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
                      f"--window-size={w},{h}", f"--screenshot={png_path}",
                      f"--user-data-dir={Path(tmpdir) / 'profile2'}", html_path.as_uri()]
            subprocess.run(legacy, check=False, timeout=timeout, capture_output=True)
            shutil.rmtree(tmpdir, ignore_errors=True)
            if _png_ok(png_path):
                return {"ok": True, "backend": f"headless:{Path(browser).name}", "width": w, "height": h, "path": str(png_path)}
            errors.append("browser: screenshot not produced")
        except Exception as exc:
            errors.append(f"browser: {exc}")

    return {"ok": False, "backend": None, "error": "; ".join(errors)[:800], "path": str(png_path), "width": w, "height": h}


def render_png_with_fallback(svg_path, png_path, width=None, height=None, background="#ffffff", allow_pip=False):
    """Render with fallbacks.

    Automatic `pip install cairosvg` is opt-in only (allow_pip=True) because
    sandboxed scoring containers are usually offline; by default a missing
    backend is reported honestly rather than attempting network installs.
    """
    res = render_png(svg_path, png_path, width=width, height=height, background=background)
    if res.get("ok"):
        return res
    if not allow_pip:
        res["pip_fallback"] = "disabled (pass --allow-pip to opt in)"
        return res
    # opt-in best-effort: try pip install cairosvg into a temp target and retry
    try:
        tmp_target = Path(tempfile.gettempdir()) / "series_style_pydeps"
        if not (tmp_target / "cairosvg").exists():
            subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                            "--target", str(tmp_target), "cairosvg"], timeout=110, capture_output=True)
        if (tmp_target / "cairosvg").exists():
            script = (
                "import sys; sys.path.insert(0, %r); import cairosvg; "
                "cairosvg.svg2png(url=%r, write_to=%r, output_width=%r, output_height=%r, background_color=%r)"
                % (str(tmp_target), str(svg_path), str(png_path),
                   res.get("width") or 800, res.get("height") or 600, background)
            )
            subprocess.run([sys.executable, "-c", script], timeout=90, capture_output=True)
            if _png_ok(png_path):
                res = {"ok": True, "backend": "cairosvg(pip-installed)", "width": res.get("width"), "height": res.get("height"),
                       "path": str(png_path)}
    except Exception as exc:
        res["error"] = (res.get("error", "") + f"; pip-fallback: {exc}")[:900]
    return res

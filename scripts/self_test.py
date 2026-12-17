#!/usr/bin/env python3
"""End-to-end regression tests for the series-figure style unification skill.

Runs the real CLI in subprocesses on the bundled demo plus generated fixtures:
  * demo input: assets + terms + PNG + apply-style reuse
  * advanced fixture: HSL / CSS custom properties / descendant CSS / pt-em sizes
    / nested multi-panel SVG / NFKC + CJK terminology / JSON-Schema contract
  * asset fixture: gradient + clipPath asset embedding (prefixed ids) and
    geometric-nearest target placement via placement.bbox
  * failure fixtures: missing asset (partial) and malformed SVG (error)
  * CLI: doctor, batch, deterministic SVG outputs
  * unit checks for colour parsing, alpha, font-size units, stroke keywords
Exit code 0 means every assertion passed.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parent
RUN = HERE / "unify_series.py"
DEMO = SKILL_DIR / "examples" / "demo_input"
sys.path.insert(0, str(HERE))
import series_core as core  # noqa: E402


def run_cli(args, timeout=300):
    return subprocess.run([sys.executable, str(RUN)] + [str(a) for a in args],
                          capture_output=True, text=True, timeout=timeout)


def write_text(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

STYLE_ADV = {
    "palette": {
        "background": "#ffffff", "surface": "#f4f6f8", "text": "#1f2328",
        "primary": "#1f77b4", "secondary": "#e07a1f", "accent": "#2ca02c",
        "highlight": "#d62728", "grid": "#d9dee5", "muted": "#6b7280",
    },
    "font_family": "Arial, sans-serif",
    "font_sizes": {"title": 18, "label": 12, "tick": 10},
    "stroke": {"thin": 1, "regular": 1.5, "bold": 2.5},
}

TERMS_ADV = (
    "variant,canonical,note\n"
    "incubater,incubator,spelling\n"
    "ｉｎｃｕｂａｔｏｒ,incubator,fullwidth NFKC\n"
    "孵育器,培养箱,CJK term\n"
    "colour,color,en-US/UK\n"
)

SERIES_A_ADV = """<svg xmlns="http://www.w3.org/2000/svg" width="600" height="380" viewBox="0 0 600 380">
  <style>
    svg { --brand: hsl(210 80% 50%); --ink: rgb(17, 17, 17); }
    .panel .series { fill: var(--brand); }
    .panel .gridline { stroke: hsl(210, 15%, 85%); stroke-width: thin; }
    .title { font-family: 'Times New Roman'; font-size: 13.5pt; fill: hsl(220, 10%, 12%); }
    .axis-label { font-size: 1.2em; fill: var(--ink); }
    .tick-label { font-size: 8.25pt; }
  </style>
  <defs>
    <linearGradient id="g1" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="hsl(210 80% 50%)"/>
      <stop offset="1" stop-color="var(--brand)"/>
    </linearGradient>
  </defs>
  <rect width="600" height="380" fill="hsl(0 0% 100%)"/>
  <g class="panel" id="p1">
    <rect class="surface" x="20" y="20" width="560" height="300" fill="#f4f6f8"/>
    <line class="gridline" x1="60" y1="260" x2="540" y2="260"/>
    <rect class="series" x="90" y="160" width="60" height="100"/>
    <rect class="series" x="180" y="150" width="60" height="110"/>
    <text class="title" x="40" y="42">A. Incubater growth curve (colour test)</text>
    <text class="axis-label" x="300" y="350">Time (h) 孵育器</text>
    <text class="tick-label" x="60" y="280">0.0</text>
    <text class="tick-label" x="540" y="280">24.5</text>
  </g>
  <rect x="470" y="240" width="60" height="20" fill="url(#g1)"/>
  <svg x="480" y="40" width="80" height="60" viewBox="0 0 80 60">
    <rect x="0" y="0" width="80" height="60" fill="#f4f6f8"/>
    <text class="tick-label" x="4" y="14">n=3</text>
  </svg>
</svg>
"""

SERIES_B_ADV = """<svg xmlns="http://www.w3.org/2000/svg" width="600" height="380" viewBox="0 0 600 380">
  <style>
    .chart .bar { fill: #2f7fc4; }
    .chart .baseline { stroke: #d0d5dd; stroke-width: 0.8; }
    .chart-title { font-family: Arial; font-size: 20px; fill: #111111; }
    .x-label { font-family: Arial; font-size: 15px; fill: #202020; }
    .tick-label { font-family: Arial; font-size: 11px; fill: #222222; }
  </style>
  <rect width="600" height="380" fill="#ffffff"/>
  <g class="chart">
    <rect x="20" y="20" width="560" height="300" fill="#f5f6f8"/>
    <line class="baseline" x1="60" y1="262" x2="540" y2="262"/>
    <rect class="bar" x="110" y="170" width="55" height="90"/>
    <rect class="bar" x="200" y="140" width="55" height="120"/>
    <text class="chart-title" x="40" y="42">B. ｉｎｃｕｂａｔｏｒ response (Colour)</text>
    <text class="x-label" x="300" y="350">Time (h) 孵育器</text>
    <text class="tick-label" x="60" y="282">0</text>
    <text class="tick-label" x="540" y="282">25</text>
  </g>
</svg>
"""

ADV_CASE = {
    "case_id": "selftest-advanced",
    "output_contract": {
        "required_outputs": ["figures/{figure}.svg", "style_config.json", "style_guide.md"],
        "result_schema": {
            "type": "object",
            "properties": {
                "case_id": {"type": "string"},
                "status": {"type": "string"},
                "summary": {"type": "string"},
                "custom_metric": {"type": "string"},
            },
            "required": ["case_id", "status", "summary"],
        },
    },
}


def make_advanced(base: Path):
    s = base / "inputs" / "series"
    write_text(s / "series_a.svg", SERIES_A_ADV)
    write_text(s / "series_b.svg", SERIES_B_ADV)
    write_text(s / "style.json", json.dumps(STYLE_ADV, ensure_ascii=False, indent=2))
    write_text(s / "terms.csv", TERMS_ADV)
    write_text(base / "case.json", json.dumps(ADV_CASE, ensure_ascii=False, indent=2))
    return base


ASSET_TUBE = """<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" viewBox="0 0 100 100">
  <defs>
    <linearGradient id="body" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#e8f2fb"/>
      <stop offset="1" stop-color="#1f77b4"/>
    </linearGradient>
    <clipPath id="clip"><rect x="5" y="5" width="90" height="90" rx="8"/></clipPath>
  </defs>
  <g clip-path="url(#clip)">
    <circle cx="50" cy="50" r="40" fill="url(#body)" stroke="#222222" stroke-width="3"/>
  </g>
</svg>
"""

ASSET_INC = """<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" viewBox="0 0 100 100">
  <rect x="15" y="20" width="70" height="60" rx="6" fill="#dfe8f0" stroke="#222222" stroke-width="2"/>
  <line x1="30" y1="40" x2="70" y2="40" stroke="#222222" stroke-width="2"/>
</svg>
"""

SERIES_ASSET = """<svg xmlns="http://www.w3.org/2000/svg" width="600" height="300" viewBox="0 0 600 300">
  <rect width="600" height="300" fill="#ffffff"/>
  <rect x="10" y="10" width="580" height="280" fill="#f4f6f8"/>
  <text x="30" y="34" font-family="Arial" font-size="20" fill="#111111">A. Drawings with labelled and unlabelled icons</text>
  <g>
    <circle cx="80" cy="120" r="34" fill="none" stroke="#333333" stroke-width="2"/>
    <text x="80" y="190" font-family="Arial" font-size="12" fill="#222222" text-anchor="middle">sample tube</text>
  </g>
  <g>
    <rect x="420" y="60" width="56" height="56" fill="#dddddd" stroke="#222222" stroke-width="1"/>
  </g>
  <text x="30" y="270" font-family="Arial" font-size="12" fill="#222222">Values 1.5 and 2.0</text>
</svg>
"""


def make_asset_fixture(base: Path):
    s = base / "inputs" / "series"
    write_text(s / "series_a.svg", SERIES_ASSET)
    write_text(s / "sample_tube.svg", ASSET_TUBE)
    write_text(s / "incubator.svg", ASSET_INC)
    write_text(s / "style.json", json.dumps(STYLE_ADV, ensure_ascii=False, indent=2))
    write_text(s / "assets_map.json", json.dumps({
        "assets": [
            {"object": "sample_tube", "asset": "sample_tube.svg"},
            {"object": "incubator", "asset": "incubator.svg", "placement": {"bbox": [400, 40, 96, 96]}},
        ]
    }, ensure_ascii=False, indent=2))
    write_text(base / "case.json", json.dumps({"case_id": "selftest-assets-geom"}))
    return base


def make_mini(base: Path):
    s = base / "inputs" / "series"
    write_text(s / "series_a.svg", """<svg xmlns="http://www.w3.org/2000/svg" width="260" height="160" viewBox="0 0 260 160">
  <rect width="260" height="160" fill="#ffffff"/>
  <rect x="40" y="60" width="30" height="60" fill="#2f7fc4"/>
  <text x="20" y="30" font-family="Times New Roman" font-size="16" fill="#111111">Mini figure 1.5</text>
</svg>
""")
    write_text(s / "style.json", json.dumps(STYLE_ADV, ensure_ascii=False, indent=2))
    write_text(base / "case.json", json.dumps({"case_id": "selftest-mini"}))
    return base


# ---------------------------------------------------------------------------
# Test sections
# ---------------------------------------------------------------------------

def check_rerun_roundtrip(out_dir: Path, tmp: Path, label: str, failures, extra_args=()):
    """Feed a run's own figures + style_config.json back as input: must be a no-op.

    Guards two failure modes: (a) the skill's own style_config.json is parsed
    as a generic style file and rotates palette roles, (b) figures already in
    the target style drift when processed a second time.
    """
    replay_in = tmp / f"{label}_replay_in"
    replay_out = tmp / f"{label}_replay_out"
    replay_in.mkdir(parents=True, exist_ok=True)
    figs = sorted((out_dir / "figures").glob("*.svg"))
    if not figs:
        failures.append(f"{label}: roundtrip found no output figures")
        return False
    for f in figs:
        shutil.copy(f, replay_in / f.name)
    shutil.copy(out_dir / "style_config.json", replay_in / "style_config.json")
    proc = run_cli(["run", "--input", replay_in, "--output", replay_out,
                    "--work", tmp / f"{label}_replay_work"] + list(extra_args))
    if proc.returncode != 0:
        failures.append(f"{label}: roundtrip run exited {proc.returncode}: {proc.stderr[:300]}")
        return False
    rp = replay_out / "result.json"
    if not rp.exists():
        failures.append(f"{label}: roundtrip result.json missing")
        return False
    result = read_json(rp)
    if result.get("status") != "success" or not result.get("validation", {}).get("passed"):
        failures.append(f"{label}: roundtrip status={result.get('status')} "
                        f"passed={result.get('validation', {}).get('passed')} limitations={result.get('limitations')}")
    ok = True
    for f in figs:
        again = replay_out / "figures" / f.name
        if not again.exists() or core.sha256_file(again) != core.sha256_file(f):
            failures.append(f"{label}: re-running on own output changed {f.name} (not idempotent)")
            ok = False
    return ok


def test_demo(tmp: Path, failures):
    out_dir = tmp / "demo_out"
    work_dir = tmp / "demo_work"
    proc = run_cli(["run", "--input", DEMO, "--output", out_dir, "--work", work_dir])
    if proc.returncode != 0:
        failures.append(f"demo: run exited {proc.returncode}: {proc.stderr[:500]}")
    rp = out_dir / "result.json"
    if not rp.exists():
        failures.append("demo: result.json missing")
        return None
    result = read_json(rp)
    if result.get("status") != "success":
        failures.append(f"demo: status={result.get('status')} limitations={result.get('limitations')}")
    if not result.get("validation", {}).get("passed"):
        failures.append("demo: validation.passed is not true")
    if result.get("case_id") != "demo-assets-terms":
        failures.append("demo: case_id mismatch")
    figs = result.get("figures", [])
    if len(figs) != 2:
        failures.append(f"demo: expected 2 figures, got {len(figs)}")
    for fig in figs:
        if not (out_dir / fig["svg"]["relative_path"]).exists():
            failures.append(f"demo: missing svg {fig['svg']['relative_path']}")
        if not fig.get("png") or not (out_dir / fig["png"]["relative_path"]).exists():
            failures.append(f"demo: missing png for {fig['id']}")
    counts = result.get("asset_mapping", {}).get("counts_by_object", {})
    if counts != {"sample_tube": 3, "incubator": 2, "plate_reader": 2}:
        failures.append(f"demo: asset counts unexpected: {counts}")
    for name in ("style_config.json", "asset_map.json", "terms_map.json", "style_guide.md", "validation_report.html"):
        if not (out_dir / name).exists():
            failures.append(f"demo: missing output {name}")
    if result.get("skill", {}).get("algorithm_version") is None:
        failures.append("demo: algorithm_version missing")
    if not result.get("contract_diagnostics"):
        failures.append("demo: contract_diagnostics missing")

    new_svg = tmp / "new_series_c.svg"
    write_text(new_svg, '<svg xmlns="http://www.w3.org/2000/svg" width="420" height="280" viewBox="0 0 420 280">'
               '<rect x="0" y="0" width="420" height="280" fill="#fcfcfc"/>'
               '<text x="24" y="32" font-family="Times New Roman" font-size="21" fill="#111111">C. Replacement figure</text>'
               '<line x1="50" y1="220" x2="390" y2="220" stroke="#333333" stroke-width="1.3"/>'
               '<polyline points="50,200 130,160 210,130 290,100 370,82" fill="none" stroke="#008b8b" stroke-width="3.1"/>'
               '<circle cx="50" cy="200" r="6" fill="#008b8b"/><circle cx="130" cy="160" r="6" fill="#008b8b"/>'
               '<circle cx="210" cy="130" r="6" fill="#008b8b"/><circle cx="290" cy="100" r="6" fill="#008b8b"/>'
               '<circle cx="370" cy="82" r="6" fill="#008b8b"/></svg>')
    reuse_out = tmp / "reuse" / "new_series_c.svg"
    reuse_png = tmp / "reuse" / "new_series_c.png"
    proc2 = run_cli(["apply-style", "--style-config", out_dir / "style_config.json",
                     "--input", new_svg, "--output", reuse_out, "--png", reuse_png])
    if proc2.returncode != 0:
        failures.append(f"demo: apply-style exited {proc2.returncode}: {proc2.stderr[:400]}")
    try:
        rep = json.loads(proc2.stdout)
        if not rep["results"][0]["validation_passed"]:
            failures.append("demo: apply-style validation failed")
    except Exception as exc:
        failures.append(f"demo: apply-style output not parseable: {exc}")
    if not reuse_out.exists() or not reuse_png.exists():
        failures.append("demo: reuse svg/png missing")
    roundtrip_ok = check_rerun_roundtrip(out_dir, tmp, "demo", failures)
    return {"checks": f"{result.get('validation', {}).get('summary', {}).get('checks_passed')}/"
                      f"{result.get('validation', {}).get('summary', {}).get('checks_total')}",
            "asset_counts": counts,
            "roundtrip": "identical" if roundtrip_ok else "failed"}


def test_advanced(tmp: Path, failures):
    base = make_advanced(tmp / "adv_in")
    out_dir = tmp / "adv_out"
    work_dir = tmp / "adv_work"
    proc = run_cli(["run", "--input", base, "--output", out_dir, "--work", work_dir, "--skip-png"])
    if proc.returncode != 0:
        failures.append(f"advanced: run exited {proc.returncode}: stderr={proc.stderr[:500]} stdout={proc.stdout[:500]}")
    rp = out_dir / "result.json"
    if not rp.exists():
        failures.append("advanced: result.json missing")
        return
    result = read_json(rp)
    if result.get("status") != "success" or not result.get("validation", {}).get("passed"):
        failures.append(f"advanced: status={result.get('status')} passed={result.get('validation', {}).get('passed')} "
                        f"limitations={result.get('limitations')}")
        for f in result.get("validation", {}).get("figures", []):
            bad = [c for c in f.get("checks", []) if not c.get("passed")]
            if bad:
                failures.append(f"advanced: failed checks {f.get('figure')}: {bad}")
    # colours/sizes/fonts compliance
    core_mod = core
    allowed = {v.lower() for v in result["style_config"]["tokens"]["palette"].values()}
    for fig in ("series_a", "series_b"):
        svg_path = out_dir / "figures" / f"{fig}.svg"
        if not svg_path.exists():
            failures.append(f"advanced: missing {svg_path.name}")
            continue
        root = core.parse_svg(svg_path)
        cols = set()
        for el in core.iter_elements(root):
            for k in ("fill", "stroke", "stop-color"):
                v = el.attrib.get(k)
                if v and core.parse_color(v):
                    cols.add(core.parse_color(v))
        bad_cols = {c for c in cols if c not in allowed}
        if bad_cols:
            failures.append(f"advanced: {fig} colours outside palette: {bad_cols}")
        css = svg_path.read_text(encoding="utf-8")
        if "Times New Roman" in css:
            failures.append(f"advanced: {fig} retained Times New Roman")
        if "font-size: 13.5pt" in css or "font-size: 8.25pt" in css or "font-size: 1.2em" in css:
            failures.append(f"advanced: {fig} retained non-px font sizes")
        if "var(--brand)" in css or "hsl(" in css:
            # HSL inside the kept custom-property rule is allowed; resolved declarations must not remain
            if "fill: hsl(" in css or "stop-color=\"hsl(" in css:
                failures.append(f"advanced: {fig} retained HSL colour in styled attributes")
    # terminology
    applied = {t["from"]: t["count"] for t in result.get("terms", [])}
    for src in ("incubater", "colour", "孵育器", "ｉｎｃｕｂａｔｏｒ"):
        if applied.get(src, 0) < 1:
            failures.append(f"advanced: term {src!r} not applied: {applied}")
    # css vars + report + contract diagnostics
    sc = read_json(out_dir / "style_config.json")
    if not sc.get("css_variables", {}).get("--brand"):
        failures.append(f"advanced: css_variables not resolved: {sc.get('css_variables')}")
    if not sc.get("css_variables", {}).get("--brand", "").startswith("#"):
        failures.append(f"advanced: --brand not resolved to hex: {sc.get('css_variables')}")
    rep_html = (out_dir / "validation_report.html")
    if not rep_html.exists() or "Validation report" not in rep_html.read_text(encoding="utf-8"):
        failures.append("advanced: validation_report.html missing or malformed")
    cd = result.get("contract_diagnostics", {})
    if "case_id" not in cd.get("required_fields", []) or "custom_metric" not in cd.get("required_fields", []):
        failures.append(f"advanced: schema fields not collected: {cd}")
    if cd.get("unfilled_fields") != ["custom_metric"]:
        failures.append(f"advanced: unfilled_fields unexpected: {cd.get('unfilled_fields')}")
    if "required_fields" in cd.get("required_fields", []):
        failures.append("advanced: contract parser treated 'required_fields' key as a field")
    # determinism: rerun and compare SVG hashes + mapping tables
    out2 = tmp / "adv_out2"
    work2 = tmp / "adv_work2"
    proc2 = run_cli(["run", "--input", base, "--output", out2, "--work", work2, "--skip-png", "--quiet"])
    if proc2.returncode != 0:
        failures.append(f"advanced: second run exited {proc2.returncode}: {proc2.stderr[:300]}")
    elif proc2.stdout.strip():
        failures.append("advanced: --quiet still printed stdout")
    else:
        for fig in ("series_a", "series_b"):
            h1 = core.sha256_file(out_dir / "figures" / f"{fig}.svg")
            h2 = core.sha256_file(out2 / "figures" / f"{fig}.svg")
            if h1 != h2:
                failures.append(f"advanced: non-deterministic SVG for {fig}")
        sc2 = read_json(out2 / "style_config.json")
        for key in ("color_role_map", "font_size_map", "stroke_width_map", "css_variables"):
            if sc.get(key) != sc2.get(key):
                failures.append(f"advanced: non-deterministic style_config.{key}")
        if core.sha256_file(out_dir / "validation_report.html") != core.sha256_file(out2 / "validation_report.html"):
            failures.append("advanced: validation_report.html is not deterministic")


def test_assets(tmp: Path, failures):
    base = make_asset_fixture(tmp / "asset_in")
    out_dir = tmp / "asset_out"
    proc = run_cli(["run", "--input", base, "--output", out_dir, "--work", tmp / "asset_work", "--skip-png"])
    if proc.returncode != 0:
        failures.append(f"assets: run exited {proc.returncode}: {proc.stderr[:500]}")
    rp = out_dir / "result.json"
    if not rp.exists():
        failures.append("assets: result.json missing")
        return
    result = read_json(rp)
    if result.get("status") != "success" or not result.get("validation", {}).get("passed"):
        failures.append(f"assets: status={result.get('status')} passed={result.get('validation', {}).get('passed')} "
                        f"limitations={result.get('limitations')}")
        for f in result.get("validation", {}).get("figures", []):
            bad = [c for c in f.get("checks", []) if not c.get("passed")]
            if bad:
                failures.append(f"assets: failed checks {bad}")
    counts = result.get("asset_mapping", {}).get("counts_by_object", {})
    if counts != {"sample_tube": 1, "incubator": 1}:
        failures.append(f"assets: unexpected counts {counts}")
    methods = {(p.get("object"), p.get("method")) for p in result.get("asset_mapping", {}).get("placements", [])}
    if ("sample_tube", "text-label") not in methods:
        failures.append(f"assets: text-label placement missing: {methods}")
    if not any(m[0] == "incubator" and m[1] == "geometric-nearest" for m in methods):
        failures.append(f"assets: geometric-nearest placement missing: {methods}")
    out_svg = out_dir / "figures" / "series_a.svg"
    if not out_svg.exists():
        failures.append("assets: output svg missing")
        return
    txt = out_svg.read_text(encoding="utf-8")
    if "asset-sample_tube-1-body" not in txt or 'id="body"' in txt:
        failures.append("assets: gradient id was not prefixed inside nested asset")
    if "asset-sample_tube-1-clip" not in txt:
        failures.append("assets: clipPath id/reference was not prefixed")
    if "asset-sample_tube-1-asset-sample_tube-1-icon" in txt:
        failures.append("assets: nested root id was double-prefixed")
    root = core.parse_svg(out_svg)
    for el in core.iter_elements(root):
        if el.attrib.get("id", "").startswith("asset-") is False and el.attrib.get("id") in ("body", "clip"):
            failures.append(f"assets: raw asset id leaked: {el.attrib.get('id')}")
    check_rerun_roundtrip(out_dir, tmp, "assets", failures, extra_args=("--skip-png",))


def test_failures(tmp: Path, failures):
    # missing asset -> partial + limitation
    base = make_mini(tmp / "missing_in")
    write_text(base / "inputs" / "series" / "assets_map.json",
               json.dumps({"broken_icon": "missing_icon.svg"}))
    out = tmp / "missing_out"
    proc = run_cli(["run", "--input", base, "--output", out, "--work", tmp / "missing_work", "--skip-png"])
    rp = out / "result.json"
    if not rp.exists():
        failures.append("missing-asset: result.json missing")
    else:
        r = read_json(rp)
        if r.get("status") != "partial":
            failures.append(f"missing-asset: expected partial, got {r.get('status')} (rc={proc.returncode})")
        if not any("asset" in str(x).lower() for x in r.get("limitations", [])):
            failures.append(f"missing-asset: limitation not reported: {r.get('limitations')}")

    # malformed SVG -> error result, no crash traceback
    broken = tmp / "broken_in"
    write_text(broken / "inputs" / "series" / "broken.svg", '<svg xmlns="http://www.w3.org/2000/svg"><g></svg>')
    out_b = tmp / "broken_out"
    proc_b = run_cli(["run", "--input", broken, "--output", out_b, "--work", tmp / "broken_work", "--skip-png"])
    rp_b = out_b / "result.json"
    if proc_b.returncode == 0:
        failures.append("broken: expected non-zero exit code")
    if not rp_b.exists():
        failures.append("broken: result.json missing")
    else:
        rb = read_json(rp_b)
        if rb.get("status") != "error":
            failures.append(f"broken: expected error status, got {rb.get('status')}")
    if "Traceback" in (proc_b.stderr or ""):
        failures.append("broken: traceback leaked to stderr")

    # empty directory -> error
    empty = tmp / "empty_in"
    (empty / "inputs").mkdir(parents=True, exist_ok=True)
    out_e = tmp / "empty_out"
    proc_e = run_cli(["run", "--input", empty, "--output", out_e, "--work", tmp / "empty_work", "--skip-png"])
    if proc_e.returncode == 0 or not (out_e / "result.json").exists():
        failures.append("empty-dir: expected error result and non-zero exit")


def test_cli(tmp: Path, failures):
    proc = run_cli(["doctor"])
    if proc.returncode != 0:
        failures.append(f"doctor: exit {proc.returncode}")
    try:
        d = json.loads(proc.stdout)
        if d.get("skill", {}).get("version") != core.VERSION:
            failures.append(f"doctor: version mismatch {d.get('skill')}")
        if "any_png_backend" not in d.get("backends", {}):
            failures.append("doctor: backends missing")
    except Exception as exc:
        failures.append(f"doctor: output not JSON: {exc}")

    proc_v = run_cli(["--version"])
    if core.VERSION not in (proc_v.stdout + proc_v.stderr):
        failures.append(f"--version output unexpected: {proc_v.stdout} {proc_v.stderr}")

    # batch over two mini cases
    batch_root = tmp / "batch_in"
    make_mini(batch_root / "case_alpha")
    make_mini(batch_root / "case_beta")
    bout = tmp / "batch_out"
    proc_b = run_cli(["batch", "--input-root", batch_root, "--output-root", bout,
                      "--work-root", tmp / "batch_work", "--skip-png"])
    if proc_b.returncode != 0:
        failures.append(f"batch: exit {proc_b.returncode}: {proc_b.stderr[:400]}")
    try:
        b = json.loads(proc_b.stdout)
        if b.get("status") != "success" or b.get("cases") != 2:
            failures.append(f"batch: unexpected summary {b}")
        for name in ("case_alpha", "case_beta"):
            r = bout / name / "result.json"
            if not r.exists() or read_json(r).get("status") != "success":
                failures.append(f"batch: missing/failed result for {name}")
    except Exception as exc:
        failures.append(f"batch: output not parseable: {exc} {proc_b.stdout[:300]}")


def test_contract_alias(tmp: Path, failures):
    """A contract that names style.json (instead of style_config.json) must be satisfied."""
    base = tmp / "alias_in"
    make_mini(base)
    write_text(base / "case.json", json.dumps({
        "case_id": "selftest-alias",
        "output_contract": {
            "files": ["unified/{figure}.svg", "style.json"],
            "result_json": {"required_fields": ["case_id", "status", "outputs", "validation"]},
        },
    }))
    out = tmp / "alias_out"
    proc = run_cli(["run", "--input", base, "--output", out, "--work", tmp / "alias_work", "--skip-png", "--quiet"])
    if proc.returncode != 0 or not (out / "result.json").exists():
        failures.append(f"contract-alias: exit {proc.returncode}: {proc.stderr[:300]}")
        return
    r = read_json(out / "result.json")
    if not (out / "unified" / "series_a.svg").exists():
        failures.append("contract-alias: custom figure path not written")
    if not (out / "style.json").exists():
        failures.append("contract-alias: style.json alias not materialised")
    if (out / "style.json").exists() and (out / "style_config.json").exists():
        if (out / "style.json").read_bytes() != (out / "style_config.json").read_bytes():
            failures.append("contract-alias: style.json is not a copy of style_config.json")
    if "style.json" not in r.get("files", []):
        failures.append("contract-alias: style.json missing from result.files")
    if r.get("status") != "success" or not r.get("validation", {}).get("passed"):
        failures.append(f"contract-alias: status={r.get('status')} limitations={r.get('limitations')}")


def test_units(failures):
    if core.parse_color("hsl(0, 100%, 50%)") != "#ff0000":
        failures.append(f"unit: hsl parse failed: {core.parse_color('hsl(0, 100%, 50%)')}")
    if core.parse_color("hsl(120 100% 50%)") != "#00ff00":
        failures.append("unit: hsl space syntax failed")
    if core.parse_color("var(--brand)", {"--brand": "hsl(0 100% 50%)"}) != "#ff0000":
        failures.append("unit: css var resolution failed")
    if abs(core.color_alpha("#ff000080") - 128 / 255.0) > 0.01:
        failures.append("unit: hex8 alpha failed")
    if abs(core.color_alpha("rgba(0,0,0,0.25)") - 0.25) > 1e-6:
        failures.append("unit: rgba alpha failed")
    if abs(core.color_alpha("hsla(0, 100%, 50%, 0.4)") - 0.4) > 1e-6:
        failures.append("unit: hsla alpha failed")
    if abs(core.font_size_to_px("13.5pt") - 18.0) > 1e-6:
        failures.append("unit: pt conversion failed")
    if abs(core.font_size_to_px("1.2em") - 14.4) > 1e-6:
        failures.append("unit: em conversion failed")
    if abs(core.font_size_to_px("50%") - 6.0) > 1e-6:
        failures.append("unit: percent conversion failed")
    eng = core.StyleEngine(core.DEFAULT_TOKENS)
    if eng.map_stroke_width("thin") != "1px" and eng.map_stroke_width("thin") != "1.0px":
        # DEFAULT_TOKENS thin is 1.0 -> fmt_num => "1px"
        failures.append(f"unit: stroke keyword failed: {eng.map_stroke_width('thin')}")
    if not str(eng.map_font_size("10pt")).endswith("px"):
        failures.append("unit: font-size unit not converted to px")

    # own style_config.json is read from `tokens` only: diagnostic maps must not leak
    cfg = {
        "schema": "series-style-config/v1",
        "tokens": {
            "palette": {"background": "#ffffff", "text": "#1f2933", "primary": "#2f6fed", "surface": "#f5f7fa"},
            "fonts": {"family": "Arial, Helvetica, sans-serif", "sizes": {"title": 18, "label": 12, "tick": 11}},
            "stroke": {"thin": 1, "regular": 1.5, "bold": 2.5, "linecap": "round", "linejoin": "round", "dash": "6 4"},
        },
        "rules": ["Use only the palette colours for every fill, stroke and CSS colour declaration."],
        "color_role_map": {"#333333": {"role": "axis", "target": "#555555", "count": 4}, "#222222": "primary"},
        "font_size_map": {"13": 18, "14": 11},
        "stroke_width_map": {"1.3": 2.5},
    }
    t_cfg, m_cfg = core.parse_style_spec(cfg)
    if not core.is_style_config_spec(cfg) or m_cfg.get("source_format") != "series-style-config":
        failures.append("unit: own style_config.json not detected")
    if t_cfg["palette"]["primary"] != "#2f6fed" or t_cfg["palette"]["text"] != "#1f2933" \
            or t_cfg["palette"]["axis"] != core.DEFAULT_PALETTE["axis"]:
        failures.append(f"unit: style_config palette drifted: {t_cfg['palette']}")
    if t_cfg["fonts"]["family"] != "Arial, Helvetica, sans-serif" or t_cfg["fonts"]["sizes"]["label"] != 12 \
            or t_cfg["fonts"]["sizes"]["title"] != 18:
        failures.append(f"unit: style_config typography drifted: {t_cfg['fonts']}")
    if t_cfg["stroke"]["bold"] != 2.5 or m_cfg["rules"]:
        failures.append(f"unit: style_config stroke/rules drifted: {t_cfg['stroke']} {m_cfg['rules']}")

    # generic parser: plural `fonts` key works, mapping tables are not read as tokens
    gen = {"fonts": {"family": "Georgia", "sizes": {"title": 20}},
           "color_role_map": {"#111111": {"role": "text", "target": "#ff0000"}},
           "font_size_map": {"13": 8}}
    t_gen, m_gen = core.parse_style_spec(gen)
    if core.is_style_config_spec(gen):
        failures.append("unit: plain style spec misdetected as style_config")
    if t_gen["fonts"]["family"] != "Georgia" or t_gen["fonts"]["sizes"]["title"] != 20:
        failures.append(f"unit: generic plural fonts parsing failed: {t_gen['fonts']}")
    if t_gen["palette"]["text"] == "#ff0000" or t_gen["fonts"]["sizes"]["label"] == 8:
        failures.append("unit: generic parser read diagnostic map as token")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    failures = []
    tmp = Path(tempfile.mkdtemp(prefix="series-skill-selftest-"))
    summary = {}
    sections = [
        ("units", lambda: test_units(failures)),
        ("demo", lambda: summary.__setitem__("demo", test_demo(tmp, failures))),
        ("advanced", lambda: test_advanced(tmp, failures)),
        ("assets", lambda: test_assets(tmp, failures)),
        ("failures", lambda: test_failures(tmp, failures)),
        ("contract_alias", lambda: test_contract_alias(tmp, failures)),
        ("cli", lambda: test_cli(tmp, failures)),
    ]
    for name, fn in sections:
        try:
            fn()
        except Exception as exc:
            failures.append(f"{name}: section raised {type(exc).__name__}: {exc}")
    report = {
        "selftest": "passed" if not failures else "failed",
        "version": core.VERSION,
        "algorithm_version": core.ALGORITHM_VERSION,
        "demo": summary.get("demo"),
        "failures": failures,
        "temp_dir": str(tmp),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not failures:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())

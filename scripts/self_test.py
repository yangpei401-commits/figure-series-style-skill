#!/usr/bin/env python3
"""Self-test for the series-figure style unification skill.

Runs the complete pipeline on examples/demo_input in a temporary directory,
asserts that validation passes, then exercises the apply-style reuse command on
a new figure.  Exit code 0 means every check passed.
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


def run(cmd):
    proc = subprocess.run([sys.executable, str(RUN)] + cmd, capture_output=True, text=True)
    return proc


def main():
    failures = []
    tmp = Path(tempfile.mkdtemp(prefix="series-skill-selftest-"))
    try:
        out_dir = tmp / "output"
        work_dir = tmp / "work"
        proc = run(["run", "--input", str(DEMO), "--output", str(out_dir), "--work", str(work_dir)])
        if proc.returncode != 0:
            failures.append(f"run exited {proc.returncode}: {proc.stderr[:500]}")
        result_path = out_dir / "result.json"
        if not result_path.exists():
            failures.append("result.json was not created")
        result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else {}
        if result.get("status") != "success":
            failures.append(f"status={result.get('status')} limitations={result.get('limitations')}")
        if not result.get("validation", {}).get("passed"):
            failures.append("validation.passed is not true")
        if result.get("case_id") != "demo-assets-terms":
            failures.append("case_id mismatch")
        figs = result.get("figures", [])
        if len(figs) != 2:
            failures.append(f"expected 2 figures, got {len(figs)}")
        for fig in figs:
            if not (out_dir / fig["svg"]["relative_path"]).exists():
                failures.append(f"missing svg {fig['svg']['relative_path']}")
            if not fig.get("png") or not (out_dir / fig["png"]["relative_path"]).exists():
                failures.append(f"missing png for {fig['id']}")
        counts = result.get("asset_mapping", {}).get("counts_by_object", {})
        if counts != {"sample_tube": 3, "incubator": 2, "plate_reader": 2}:
            failures.append(f"asset counts unexpected: {counts}")
        if result.get("terms_map_path") and result.get("terms"):
            applied = sum(t.get("count", 0) for t in result["terms"])
            if applied < 2:
                failures.append(f"terminology replacements too few: {applied}")
        for name in ("style_config.json", "asset_map.json", "terms_map.json", "style_guide.md"):
            if not (out_dir / name).exists():
                failures.append(f"missing config output {name}")

        # reuse test: apply the generated style config to an unseen replacement figure
        new_svg = tmp / "new_series_c.svg"
        new_svg.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="420" height="280" viewBox="0 0 420 280">'
            '<rect x="0" y="0" width="420" height="280" fill="#fcfcfc"/>'
            '<text x="24" y="32" font-family="Times New Roman" font-size="21" fill="#111111">C. Replacement figure</text>'
            '<line x1="50" y1="220" x2="390" y2="220" stroke="#333333" stroke-width="1.3"/>'
            '<polyline points="50,200 130,160 210,130 290,100 370,82" fill="none" stroke="#008b8b" stroke-width="3.1"/>'
            '<circle cx="50" cy="200" r="6" fill="#008b8b"/><circle cx="130" cy="160" r="6" fill="#008b8b"/>'
            '<circle cx="210" cy="130" r="6" fill="#008b8b"/><circle cx="290" cy="100" r="6" fill="#008b8b"/>'
            '<circle cx="370" cy="82" r="6" fill="#008b8b"/>'
            '</svg>', encoding="utf-8")
        reuse_out = tmp / "reuse" / "new_series_c.svg"
        reuse_png = tmp / "reuse" / "new_series_c.png"
        proc2 = run(["apply-style", "--style-config", str(out_dir / "style_config.json"),
                     "--input", str(new_svg), "--output", str(reuse_out), "--png", str(reuse_png)])
        if proc2.returncode != 0:
            failures.append(f"apply-style exited {proc2.returncode}: {proc2.stderr[:400]}")
        try:
            rep = json.loads(proc2.stdout)
            if not rep["results"][0]["validation_passed"]:
                failures.append("apply-style validation failed")
        except Exception as exc:
            failures.append(f"apply-style output not parseable: {exc}")
        if not reuse_out.exists():
            failures.append("reuse output svg missing")
        if not reuse_png.exists():
            failures.append("reuse output png missing")

        summary = {
            "selftest": "passed" if not failures else "failed",
            "figures": [f["id"] for f in figs],
            "png_backend": result.get("validation", {}).get("summary", {}).get("png_backend"),
            "checks": f"{result.get('validation', {}).get('summary', {}).get('checks_passed')}/{result.get('validation', {}).get('summary', {}).get('checks_total')}",
            "asset_counts": counts,
            "terms_applied": sum(t.get("count", 0) for t in result.get("terms", [])),
            "reuse_svg_generated": reuse_out.exists(),
            "reuse_png_generated": reuse_png.exists(),
            "failures": failures,
            "temp_dir": str(tmp),
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0 if not failures else 1
    finally:
        # keep temp dir on failure for inspection, remove on success
        if not failures:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())

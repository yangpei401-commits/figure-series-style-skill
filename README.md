# series-figure-style-unifier

A reusable Skill that turns a set of inconsistently styled scientific SVG figures into one visual system — palette roles, typography, stroke widths, icon assets and terminology — while preserving every scientific label, number and layout. It also produces a reusable style kit (`style_config.json`, `asset_map.json`, `terms_map.json`) for new or replacement figures.

- **Entry point / instructions:** [`SKILL.md`](SKILL.md)
- **CLI:** `scripts/unify_series.py` (`run`, `apply-style`, `validate`, `preview`, `doctor`, `batch`)
- **Core library (stdlib only):** `scripts/series_core.py`
- **Regression suite:** `python3 scripts/self_test.py`
- **Submission write-up:** `SUBMISSION.md`
- **Version / changes:** v1.2.1, see [`CHANGELOG.md`](CHANGELOG.md)

## Quick start

```bash
python3 scripts/unify_series.py doctor
python3 scripts/unify_series.py run --input /input --output /app/output --work /app/work
python3 scripts/unify_series.py validate --output /app/output

# Reuse the confirmed style on a new or replacement figure
python3 scripts/unify_series.py apply-style \
  --style-config /app/output/style_config.json \
  --input new_figure.svg --output new_figure.unified.svg --png new_figure.png
```

Outputs: unified SVG + PNG previews, `style_config.json`, `asset_map.json`, `terms_map.json`, `style_guide.md`, `validation_report.html`, and `result.json` (with contract diagnostics).

## What it handles

- HSL/RGB/hex/named colours, alpha, CSS custom properties `var(--x)`, gradients (`stop-color`), CSS `<style>` inlining including descendant/child selectors.
- `px/pt/em/rem/%` font sizes and `thin/medium/thick` stroke keywords, semantic role voting for sizes/colours, perceptual CIE Lab colour matching.
- Icon asset reuse with selector → id/class → fuzzy id → text-label group → `<use>/<image>` → geometric `placement.bbox` targeting; asset IDs prefixed and `defs`/gradient/clipPath references rewritten.
- Terminology tables with word-boundary, case-preserving English replacement, multi-word separator tolerance, CJK terms and full-width/NFKC variants without double-counting canonical text.
- JSON-Schema-aware `output_contract` parsing (`properties`/`required`), deterministic SVG outputs, and an offline HTML validation report.

## Preview (before / after)

Artifacts are rendered locally during verification; preview images are kept in `docs/preview/` for browsing only and are not part of the text-only submission package.

| Figure | Before | After |
|---|---|---|
| series_a | ![before a](docs/preview/before_series_a.png) | ![after a](docs/preview/after_series_a.png) |
| series_b | ![before b](docs/preview/before_series_b.png) | ![after b](docs/preview/after_series_b.png) |

## Tests

```bash
python3 -m py_compile scripts/series_core.py scripts/unify_series.py scripts/self_test.py
python3 scripts/self_test.py
```

`self_test.py` covers the bundled demo (assets, terms, PNG rendering, `apply-style` reuse), an advanced fixture (HSL/CSS variables/descendant CSS/pt-em/nested SVG/CJK and full-width terms/JSON-Schema contract), gradient + clipPath asset embedding and geometric placement, partial/error inputs, `doctor`, `batch`, deterministic SVG/config/report hashes, and core unit checks.

A GitHub Actions recipe is provided at `ci/github-actions.yml` (installs `librsvg2-bin`, runs syntax checks and `self_test.py` on Python 3.9/3.12). Copy it to `.github/workflows/self-test.yml` with a token that has `workflow` scope to activate it.

## Scope & honesty

- This is a deterministic SVG re-styling tool: it does not invent scientific data, change chart types, coordinates or layout, or redraw figures with generative models.
- Reference-figure token extraction and palette role assignment are heuristics; ambiguous roles can be overridden in `style.json` (`palette.*`, `color_map`).
- PNG rendering uses available local backends; automatic `pip install` is opt-in via `--allow-pip` and disabled by default for offline environments.
- Bitmap inputs are handled only by a documented manual fallback; see `references/troubleshooting.md`.

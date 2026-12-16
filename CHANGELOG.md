# Changelog

## 1.2.0 — optimization pass (algorithm 2.0.0)

### Robust parsing
- Colour parser now supports `hsl()/hsla()`, CSS custom properties `var(--x[, fallback])`, hex4/hex8 alpha; alpha is preserved through `rgba()` output.
- CSS custom properties are collected from `<style>` and `style` attributes, resolved recursively and stored as canonical hex in `style_config.json.css_variables`.
- Font sizes support `px / pt / pc / in / cm / mm / em / rem / %` (em/rem/% use a documented 12px base); stroke widths accept `thin/hairline/light/medium/regular/normal/bold/thick/heavy` keywords and `pt`.
- CSS inliner now handles compound selectors (`tag#id.class[attr=value]`), descendant (space) and child (`>`) combinators, comma groups; unsupported rules (siblings/pseudo/at-rules) stay in `<style>` but declarations are still rewritten. Pure custom-property rules are preserved.
- Terms: word separators tolerate `/` and `·`; full-width/compatibility variants get both raw and NFKC-folded matching with an `nfkc_only` guard so already-canonical text is never double-counted. Longest-match ordering with deterministic tie-break.

### Perceptual mapping & performance
- Added sRGB → CIE Lab conversion and Lab distance; used in colour clustering merge gating, neutral-role selection and nearest-role auto-mapping (with a small hue penalty for chromatic colours).
- `find_asset_targets` caches the parent map, filters matches by top-most ancestor, adds conservative identifier fuzzy matching (≥5 chars, ≤1.6× length), supports compound/descendant explicit selectors, and adds a geometric-nearest fallback using `placement.bbox` or `placement.cx/cy`.
- Asset embedding prefixes all IDs (including root) and rewrites `url(#id)`, `href` and `clip-path` references without double-prefixing the nested root id.

### Validation & reporting
- New per-figure checks: `numeric_text_preserved` (visible numeric tokens) and `layout_bbox_stable` (bbox equality within 0.05 when no asset replacement); asset replacement explicitly records why strict bbox equality is skipped.
- HTML validation report `validation_report.html` (self-contained) with palette swatches, per-figure/asset/global checks, colour role map, resolved CSS variables, asset placements, terminology counts, contract diagnostics and limitations.
- `validate` now also sanity-checks HTML reports.
- Contract parsing handles JSON Schema (`properties` recursively, `required` arrays); `result.json` adds `contract_diagnostics` and `skill.algorithm_version`.

### CLI & control
- New `doctor` command (Python/platform/PNG backend report) and `batch` command (run a root of case directories).
- `run` / `apply-style` / `preview` support `--allow-pip` (opt-in only); automatic `pip install cairosvg` is now disabled by default for offline scoring containers.
- `--quiet` suppresses the stdout summary; logs/result.json still written.
- `run` and `apply-style` inline CSS rules before attribute rewriting so descendant CSS styles become explicit attributes.

### Tests & docs
- `self_test.py` rewritten as a multi-section end-to-end suite: demo (PNG + reuse), advanced fixture (HSL/CSS vars/descendant CSS/pt-em/nested SVG/CJK + full-width terms/JSON-Schema contract), gradient+clipPath asset & geometric placement, missing asset (partial), malformed/empty inputs, `doctor`, `batch`, deterministic SVG/config/report hashes, and core unit checks.
- Updated `SKILL.md`, `references/style_schema.md`, `references/output_contract_and_result.md`, `references/troubleshooting.md`; added `LICENSE`, `CHANGELOG.md`, `README.md`.

## 1.0.0

- Initial Skill: deterministic SVG style unification, palette role mapping, font size/stroke snapping, asset reuse & terminology replacement, `run` / `apply-style` / `validate` / `preview`, reusable configs and `result.json`.

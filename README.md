# CAD Preflight — 0.3.0

A small read-only tool for diagnosing common 2D DXF export issues before a human reviews a drawing. It complements rather than replaces CAD software and engineering review. It reports exact file SHA-256, model-space entity counts, units and localized diagnostics as JSON, with a machine-readable exit code.

## Run (Python 3.10+)

```sh
python -m pip install -r requirements.txt
python examples/make_demo.py
python cad_preflight.py examples/demo_clean.dxf
python cad_preflight.py examples/demo_review.dxf
python -m unittest discover -s tests -v
```

Exit `0`: no findings in the checked scope; `1`: review; `2`: unreadable or unsupported input. Reports always set `production_approved=false`. A clean result never means a drawing is correct or approved for cutting.

## Local Windows interface and threshold profiles
Install Python 3.10+ with Tk and run `python -m pip install -r requirements.txt`.
Then double-click `launch_gui.cmd` on Windows, or run `python gui_preflight.py`
from a terminal. Select individual DXFs or a folder, enter a gap and optional
minimum clearance, choose a report parent folder, and open the generated local
index. All drawing inspection runs in the background without changing inputs.
This is a Python/Tk application, not a standalone EXE installer. The launcher
accepts quoted DXF paths as command-line arguments; the application also has a file picker.

Use the included `example_profile.json` as a local template. Its clearance is
deliberately null: enter your own approved threshold for laser, plasma or other
processes. Profiles accept only name, gap_mm and min_clearance_mm; numerical
CLI flags override values in the profile. No universal process tolerances are
assumed. Examples:
```bash
python cad_preflight.py examples/demo_cutting.dxf --cutting --metrics --profile example_profile.json
python batch_preflight.py demo_input batch_report --profile example_profile.json
```

GitHub Actions configuration runs the unittest suite on Windows and Ubuntu,
Python 3.10 and 3.12. All test inputs are synthetic. CI workflow has read-only
repository permissions. The desktop widget smoke test is optional when Tk has
a display: `python gui_preflight.py --smoke-test`.

## Metrics and batch review (new in 0.3)

```bash
python examples/make_metrics_demo.py demo_input
python cad_preflight.py demo_input/02_narrow_clearance.dxf --cutting --metrics --min-clearance 1.0 --html narrow.html
python batch_preflight.py demo_input batch_report --min-clearance 1.0
```

- `--metrics` measures eligible closed planar contours in millimetres. Separate
  segments with unambiguous degree-two endpoint joins are assembled in memory.
  Reported gross ring areas, hole count, part count and net area use containment
  parity (outer contour minus its direct holes, islands counted separately).
  Open, crossing, overlapping, degenerate, unsupported, non-mm, incomplete or
  otherwise flagged topology results in **HOLD**, not fabricated area estimates.
- Curved geometry and tolerance-joined endpoints are approximate; layer
  semantics, part identity and material properties are not inferred.
- `--min-clearance` is optional and user-specified; the 1.0 mm shown above is an
  example, **not a prescribed manufacturing tolerance**. Compares distinct
  contour boundaries (outer-to-hole, hole-to-hole and separate components), using
  sampled curves. No check of thin necks within a single contour, tool radius,
  kerf, stress, manufacturability, or fabrication approval. Searches below the
  chosen threshold, not a global clearance certificate. Stops at 300,000
  containment or clearance operations, reports incomplete/HOLD explicitly.
- Batch reads up to 250 regular DXF files within one directory (nonrecursive),
  skips symlinks, preserves input bytes, and never overwrites an existing output
  directory. Creates one JSON and, when readable, HTML per input plus summary.csv
  and a local printable index.html. Input errors are recorded and the remaining
  files are reviewed. Exit 0 means no findings within the checked scope, 1
  indicates one or more review/input-error/skipped files, 2 is a batch setup
  failure. Keep reports for actual drawings private.
- The legacy commands and the 0.2 `--cutting` profile remain available without
  metrics. All examples are synthetic.

## Cutting review profile (introduced in 0.2)
The original command and JSON report remain compatible. For a richer, read-only
review of cutting geometry, run:
```bash
python examples/make_cutting_demo.py
python cad_preflight.py examples/demo_cutting.dxf --cutting --gap 0.1 --html review.html
```
Open the HTML locally in a browser. Select a finding to highlight its paths;
toggle markers or zoom. No external service, CAD upload, or modification of the
DXF is required. Existing report files are never overwritten.
- Planar LINE, ARC, CIRCLE, straight/bulged LWPOLYLINE, 2D POLYLINE, ELLIPSE and SPLINE; bounded supported INSERT transformations including arrays. Source paths identify the parent INSERT and virtual child index, **not** persistent handles for expanded children.
- Separate segments joining into closed contours; dangling/branched endpoints, near gaps (0.1 mm default, user-configurable, only when INSUNITS=4), crossing, overlap, touches and self-contact.
- Curves are flattened by ezdxf with distance parameter 0.02 drawing units and are explicitly marked approximate. This is **not a certified geometric error bound**; close curve contacts may be missed or flagged in error. Markers for non-crossing contacts may be approximate.
- No automatic healing, kerf, minimum webs, material, layer semantics, dimensions, structural calculations or approval for production. A normal open annotation or touching contours may require human interpretation. Unsupported geometry, audit repairs and resource limits are reported, not silently projected or ignored. A supported-scope result is never clearance to cut.
- Bounds: 20 MiB ASCII DXF, 500 polyline vertices, 1,000 paths, 4,000 sampled segments, 3,000 visited entities, 8 nested block levels, 100 array inserts, 200,000 segment/gap comparisons, and 2,000 findings; exceeded bounds mark incomplete coverage. Retain the original drawing for review.
- Reports may include confidential geometry and layer names; keep both JSON and HTML private for real customer drawings.

### Legacy profile checks

- Drawing units (INSUNITS=4 expected for mm), empty model space, ezdxf audit findings.
- XY LINE and CIRCLE: exact geometry duplicates (including reversed lines), zero length and invalid radii.
- Straight XY LWPOLYLINE: open contours (context only), zero segments, and non-adjacent segment contacts within the same polyline.
- Explicit findings for unsupported geometry including INSERT, arcs, curved/non-XY polylines, and polylines above 500 vertices.

Handles and layers localize findings. Only the original input is hashed; the CAD audit may make in-memory repairs, never saving them. A report contains layer names, so keep reports for confidential drawings private.

### Legacy profile limits

ASCII DXF only (20 MiB cap; UTF-8 input primarily tested). No native DWG, block expansion, arcs/bulges, 3D, paper space, dimensions, toleranced geometry equivalence, cross-contour interference, structural calculations, or code compliance. Open lines/polylines can be valid annotation. Numeric EPS is not a fabrication tolerance. Non-adjacent contacts do not establish full topology; adjacent backtracking is not evaluated. This tool is not a fabrication, engineering, or safety decision. Never use it to automatically release a drawing or cutting job.

All examples and tests use fabricated geometry. No customer drawings, project-specific dimensions, credentials, internal paths, reports, or code from closed METALLICA modules are distributed in this release.

### License

MIT; see [LICENSE](LICENSE). This is an early independent release; feedback, reproducible bug reports, and code improvements are welcome. Use synthetic or explicitly authorized sample files in public issues.

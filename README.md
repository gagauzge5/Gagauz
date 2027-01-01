# CAD Preflight — 0.1.0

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

### Checks

- Drawing units (INSUNITS=4 expected for mm), empty model space, ezdxf audit findings.
- XY LINE and CIRCLE: exact geometry duplicates (including reversed lines), zero length and invalid radii.
- Straight XY LWPOLYLINE: open contours (context only), zero segments, and non-adjacent segment contacts within the same polyline.
- Explicit findings for unsupported geometry including INSERT, arcs, curved/non-XY polylines, and polylines above 500 vertices.

Handles and layers localize findings. Only the original input is hashed; the CAD audit may make in-memory repairs, never saving them. A report contains layer names, so keep reports for confidential drawings private.

### Limits

ASCII DXF only (20 MiB cap; UTF-8 input primarily tested). No native DWG, block expansion, arcs/bulges, 3D, paper space, dimensions, toleranced geometry equivalence, cross-contour interference, structural calculations, or code compliance. Open lines/polylines can be valid annotation. Numeric EPS is not a fabrication tolerance. Non-adjacent contacts do not establish full topology; adjacent backtracking is not evaluated. This tool is not a fabrication, engineering, or safety decision. Never use it to automatically release a drawing or cutting job.

All examples and tests use fabricated geometry. No customer drawings, project-specific dimensions, credentials, internal paths, reports, or code from closed METALLICA modules are distributed in this candidate.

### License

MIT; see [LICENSE](LICENSE). This is an early independent release; feedback, reproducible bug reports, and code improvements are welcome. Use synthetic or explicitly authorized sample files in public issues.

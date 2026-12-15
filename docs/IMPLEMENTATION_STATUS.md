# NeuroIQ v0.3 implementation status

| Requested capability | Implemented | Validation / boundary |
|---|---|---|
| 10–20 electrode extraction and matching | OCR token positions/confidence, canonical 10–20 and selected 10–10 labels, legacy aliases, schematic standard coordinates, optional head-ROI/orientation residual, scalp-map overlay | Candidate mapping only; human confirmation of montage, laterality and original image required |
| Legend calibration | OCR numeric tick/units assessment; operator-picked RGB/value anchors; scale and ROI attestations; least-squares fit with leave-one-out validation; ROI pixel percentiles | At least five anchors and CV R² >= 0.90; image/palette/unit-specific; not transferable or a clinical metric |
| Multi-map band comparison | Multi-case selection and metadata gate across same subject, device, montage, reference, condition, sampling rate, duration, eye state, artifact protocol, preprocessing and electrode layout | Visual side-by-side review only; no pixel-based physiological change score |
| Before/after intervention | Explicit pre/post timepoints and same named intervention; acquisition fields must match | Confounded or incomplete comparisons are blocked |
| Scientific multi-page report | PDF includes selected images, acquisition metadata, visible observations, electrode candidates, calibration summary, limitations and curated sources | Draft evidence report; reviewer verification required |
| Independent device benchmark | ZIP manifest of real de-identified images; local Vision and OCR are run separately; metrics grouped by device; bootstrap intervals; benchmark/audit record saved | Requires held-out test images, device identity and independent gold labels; not diagnostic validation |
| Audit trail | Local JSONL hash chain for acquisition edits, electrode review, calibration, report and benchmark actions | Tamper-evident, not tamper-proof; no login/RBAC or central log service |

## Verification performed in the development container
- Seven backend unit tests passed.
- Python backend syntax compilation passed.
- FastAPI smoke tests passed for health, manifest template, normative sources, electrode matching and PDF generation using a synthetic test fixture.
- Frontend TSX syntax transpilation passed for the page and advanced workflow component.

Not verified in this container: full Next.js production build (frontend dependencies were not installed), Docker build/run, Ollama model download/inference, benchmark execution on a real vendor dataset, Windows EXE build, formal scientific/clinical validation, security penetration testing or regulatory conformity. GitHub Actions performs the full frontend build and Windows installer build when run in the user's repository.

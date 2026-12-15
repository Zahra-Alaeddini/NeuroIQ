# Changelog

## 0.3.0
- Added OCR token geometry and standard 10–20 / selected 10–10 electrode candidate mapping, legacy aliases and optional ROI/orientation-based spatial residuals.
- Added numeric legend tick candidates, scale readability assessment, operator-verified RGB calibration, leave-one-out validation and calibrated ROI pixel summaries.
- Added acquisition metadata capture and strict metadata gates for within-subject multi-map and pre/post intervention comparisons.
- Added multi-page PDF scientific review reports with images, acquisition records, observations, limitations and source register.
- Added end-to-end benchmark ZIP ingestion: independently runs local Vision and OCR on real images, groups metrics by device and calculates bootstrap confidence intervals.
- Added append-only hash-chained local audit events for key workflow actions.
- Expanded backend unit tests and updated desktop/frontend version metadata.

## 0.2.0
- Added deterministic OCR and visual metadata extraction for qEEG images.
- Added separate display of OCR candidates and local VLM observations.
- Added user-supplied normative CSV validation and exact-match univariate Z-score comparison.
- Added source catalog for MNI qEEGt/CHBMP, HarMNqEEG and ISB-NormDB.
- Added locally retrievable, citation-linked qEEG knowledge summaries.
- Added independent annotation evaluation endpoint and UI benchmark upload.
- Added backend unit tests and frontend production-build validation to GitHub Actions.
- Clarified image-only, normative-data and clinical-use limitations.

# NeuroIQ v0.3 — Scientific scope, provenance and intended use

## 1. Intended use and data boundary
NeuroIQ v0.3 is a local-first qEEG image-documentation and research-review workflow. Supported inputs remain static PNG, JPEG, WEBP and TIFF images. It does not ingest raw EEG time series, EDF/BDF files or native device exports.

## 2. Electrode extraction and standard mapping
The uploaded original bytes are retained with a SHA-256 digest. A lossless RGB working PNG, reduced with nearest-neighbour sampling to a maximum 3000 pixels per side, is shared by the browser sampler, calibration engine and report. The Vision model receives a separate JPEG thumbnail. Tesseract OCR produces token text, confidence and bounding boxes. Candidate electrode labels are mapped to International 10–20 names and selected 10–10 extensions. Legacy aliases T3/T4/T5/T6 are mapped to T7/T8/P7/P8. The platform returns schematic 2-D standard coordinates. Optional geometric residuals require an operator-defined head ellipse ROI and explicit left/right orientation. This is not a digitizer transform and cannot prove that a visible label belongs to a physical sensor location. Verify the cap montage, reference electrodes, laterality, orientation and source report.

## 3. Legend/scale calibration
OCR records candidate numeric tick labels, positions and units. A calibration run is blocked unless the operator confirms the legend and map ROI, supplies at least five color/value anchors, and the fitted linear RGB-to-value relation achieves leave-one-out R² >= 0.90. The model reports fit and leave-one-out error plus ROI pixel percentiles. It assumes a locally linear RGB/value relation. Segmented, nonlinear, clipped, transparent, anti-aliased, palette-indexed, color-managed or non-monotonic legends may violate this assumption. RGB anchors must be sampled from the actual legend; ROI must contain only the relevant mapped region. A successful fit is image-specific and does not establish a validated voltage/power measurement or biological abnormality. Never transfer a calibration to another export or device.

## 4. Within-subject and pre/post comparison
Comparison requires one non-empty pseudonymous subject code and complete matching acquisition metadata: device, montage, reference, recording condition, sampling rate, duration, eyes state, artifact protocol, electrode layout and preprocessing. Pre/post review additionally requires explicit pre and post timepoints and the same named intervention. Incomplete or mismatched metadata block the operation. Current comparison presents images and extracted labels side by side; it does not calculate physiological change from pixel/color differences. A quantitative change analysis requires independently measured, comparable numeric features and a validated protocol.

## 5. Multi-page scientific report
The PDF report includes source images, pseudonymous case identifiers, operator-supplied acquisition metadata, image observations, frequency-band and electrode candidates, any image-specific calibration summary, limitations and the curated source register. It is an auditable research-support artifact, not a diagnostic report. Source links are provided so reviewers can consult the original publications and guidance.

## 6. Independent Vision/OCR benchmark
The real-device benchmark accepts a ZIP with `manifest.json`, de-identified image files, explicit held-out `test` split, device manufacturer/model/software identity and gold labels. The local Vision model and OCR pipeline run independently on each image. Metrics are grouped by device for electrode labels, frequency bands, visible labels, image type and legend text. Bootstrap intervals are reported for per-device metrics. Gold labels must be independently prepared; document annotation instructions, multiple blinded reviewers, adjudication and inter-rater agreement. Do not mix training/tuning images into the held-out test. Device-specific extraction metrics do not establish clinical diagnostic performance or utility. Benchmark results retain model identity and an audit record.

## 7. Normative references and qEEG metrics
The prior user-supplied CSV normative-reference module remains separate. It computes a univariate Z-score only from a separately supplied numeric feature and an exact metadata match. NeuroIQ does not bundle MNI qEEGt/CHBMP, HarMNqEEG, ISB-NormDB or any normative dataset. A screenshot cannot provide valid PSD, absolute/relative band power, coherence, phase synchrony, source localization, artifact rejection or normative Z-scores.

## 8. Knowledge base and provenance
The local knowledge base contains citation-linked summaries of technical qEEG requirements, normative database studies and MNE spectral-analysis documentation. Retrieval is lexical and intended for research orientation; consult the original sources. See `docs/KNOWLEDGE_BASE_AND_VALIDATION.md`.

## 9. Audit and deployment limitations
The local JSONL audit log is hash-chained and tamper-evident, with a read/verification endpoint, but it is not tamper-proof. The prototype has no authentication, role-based access, tenant isolation, encryption/key management, centralized immutable audit storage, backup/restore service, retention/deletion workflow, or formal security certification. Industrial deployment requires these controls plus threat modelling, privacy/legal review, regulatory assessment, external validation, human-factors testing, operational monitoring and documented change control.

## 10. Clinical boundary
NeuroIQ is not a diagnostic system or cleared/approved medical device. All outputs are drafts requiring qualified review. Do not use the platform alone for diagnosis, triage, treatment selection or patient management.

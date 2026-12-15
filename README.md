# NeuroIQ — qEEG Image Intelligence Platform

A local-first desktop/web platform for structured review of qEEG map images and report pages. Version 0.3.0 adds auditable workflow controls for electrode mapping, image-specific legend calibration, multi-map comparison, controlled pre/post review, scientific PDF reporting, and independent real-device Vision/OCR benchmarking.

## v0.3 industrial workflow capabilities

- **10–20 / selected 10–10 electrode review:** OCR labels retain bounding boxes and confidence; canonical labels and legacy aliases (T3/T4/T5/T6) are mapped to a schematic scalp coordinate reference. Optional operator-defined head ROI and left/right orientation allow a geometric candidate residual. The output remains a candidate map and requires human sign-off; it is not a digitizer transform.
- **Source preservation:** the uploaded original bytes are retained with a SHA-256 digest; a lossless RGB working PNG (nearest-neighbour reduced to at most 3000 px per side) is used consistently for browser color sampling, calibration and report imagery. The VLM receives a separate JPEG thumbnail.
- **Legend and scale assessment:** OCR surfaces candidate tick values, their image positions, and units. A scale is never inferred from color alone. The UI samples RGB values directly from the displayed source image when the operator clicks legend swatches. Calibration requires at least five operator-picked RGB/value anchors, explicit verification of the original legend and map ROI, a linear RGB fit, and leave-one-out validation (R² threshold 0.90). The fit and pixel summary are specific to that image, legend, palette, ROI and unit; they cannot be transferred to another map.
- **Multi-map / frequency-band review:** select multiple maps from one pseudonymous subject. The API requires matching acquisition metadata before releasing a comparison package. Images are displayed side by side for expert review; raw pixel differences are not reported as physiological change.
- **Before/after intervention review:** requires explicit `pre` and `post` timepoints, a named common intervention, and matching device, montage, reference, recording condition, sample rate, duration, eyes state, artifact protocol, preprocessing and electrode layout. Missing or mismatched fields block comparison.
- **Scientific PDF report:** multi-page report with source images, acquisition metadata, extracted observations, electrode candidates, calibration summary, limitations and the curated source register. It is an evidence report, not a diagnosis.
- **Independent real-device validation:** upload a ZIP containing de-identified real device images and an independently annotated `manifest.json`. NeuroIQ runs local Vision and OCR separately, then reports device-stratified precision/recall/F1 and exact-match accuracy with bootstrap intervals. Model/device/version and a benchmark audit record are retained. The test set must be held out and gold labels must be independently reviewed.
- **Audit trail:** key metadata, electrode review, calibration, report and benchmark actions append to a local hash-chained JSONL audit log. This is tamper-evident logging, not a substitute for authenticated identity, secure centralized audit storage or regulatory-grade controls.

## Real-device benchmark ZIP format

The archive must contain `manifest.json` plus each referenced image path. Use `GET /api/evaluation/manifest-template` or `data/real_device_benchmark_manifest_template.json` for the live template. Example:

```json
{
  "dataset_name": "deidentified_device_validation_set",
  "split": "test",
  "annotation_protocol": "two blinded reviewers with adjudication",
  "annotator_count": 2,
  "adjudicated": true,
  "records": [
    {
      "image": "images/deviceA_case001.png",
      "split": "test",
      "device": "Manufacturer Model / software version",
      "gold": {
        "image_type": "scalp_topography",
        "electrode_labels": ["Fp1", "Fp2", "Cz"],
        "frequency_bands": ["Alpha"],
        "visible_labels": ["Eyes closed"],
        "legend_and_scale": "-3 to +3 µV"
      }
    }
  ]
}
```

The `gold` annotations must be independent of model output. Use a held-out test set, report annotator agreement, and preserve device manufacturer/model/software/export version. The endpoint runs up to 500 images per archive. It requires the local Ollama Vision model to be available.

## Important engineering and scientific limits

- This product accepts **images only**. It cannot reconstruct raw EEG, calculate PSD/band power/coherence/phase synchrony/source localization, or perform signal-level artifact rejection from a screenshot.
- Electrode matching is label/position assistance. The 2-D standard coordinates are schematic; head ROI, orientation, montage and human review are required for spatial interpretation.
- Legend calibration is only meaningful when the original map has a valid readable scale and the operator samples the actual legend swatches and values. The model assumes a locally linear RGB-to-value relation; nonlinear, segmented, clipped, transparency-blended or non-monotonic legends may be rejected or remain invalid. Calibration does not establish a physiological measurement.
- Band comparisons are controlled visual review, not quantitative treatment-effect estimation. A numerical change analysis requires independently measured, comparable features and a validated protocol.
- No normative dataset is bundled. The prior user-supplied normative CSV workflow remains separate from image-only review.
- Not a diagnostic system, medical device, or cleared product. Before clinical/industrial deployment, complete formal external validation, identity/RBAC, encryption/key management, backups, tenant isolation, threat modelling, privacy/legal review, regulatory assessment, human-factors testing, and monitored operational release.

## Run locally
1. Install Docker Desktop and start it.
2. From this folder run: `docker compose up -d --build`
3. First launch downloads `qwen2.5vl:3b`; allow several minutes and sufficient disk/RAM.
4. Open `http://127.0.0.1:3000`. API docs: `http://127.0.0.1:8000/docs`; health: `http://127.0.0.1:8000/health`.
5. Logs: `docker compose logs -f backend frontend ollama`.

## Windows EXE via GitHub Actions
1. Push this project to GitHub.
2. Open **Actions → Build NeuroIQ Windows Installer → Run workflow**.
3. Download `NeuroIQ-Windows-Installer` from the workflow run's Artifacts.
4. To publish a GitHub Release, push a tag such as `v0.3.0`.

The installer bundles the project and Electron launcher, not Docker Engine or model weights. Docker Desktop is required; the model is downloaded on first launch.

## Normative reference workflow
1. Obtain a reference dataset that you are legally entitled to use and whose documentation supports your intended population/protocol.
2. Prepare CSV columns listed at `/api/normative/template` (also see `data/normative_reference_template.csv`).
3. Upload it in the Research Toolkit panel or POST it to `/api/normative/upload`.
4. Enter a separately measured numerical feature value and exact matching metadata in the comparison panel or POST to `/api/normative/compare`.
5. Keep the reference source/version in the report. NeuroIQ does not bundle or endorse a normative database.

The sample CSV row is synthetic and must not be used. Matching metadata does not prove that a reference is appropriate. A screenshot cannot provide a valid numerical feature value or calibrated Z-score.

## Key platform endpoints
- `POST /api/electrodes/match` — map candidate labels to standard electrode names/coordinates.
- `GET /api/cases/{case_id}/source` — retrieve the preserved original source image.
- `PUT /api/cases/{case_id}/acquisition` — save acquisition conditions for a case.
- `POST /api/cases/{case_id}/legend-calibration` — fit an operator-verified legend model.
- `POST /api/cases/compare` — metadata-gated band-series or pre/post comparison.
- `POST /api/reports/pdf` — create a multi-page scientific report.
- `GET /api/evaluation/manifest-template` and `POST /api/evaluation/run-real-device-benchmark` — real-image, device-stratified Vision/OCR benchmark.
- `GET /api/knowledge?q=normative%20database` — cited knowledge retrieval.
- `GET /api/audit` — verify and inspect the local hash-chained audit events.

The small source register and evaluation protocol are in `docs/KNOWLEDGE_BASE_AND_VALIDATION.md`. The legacy `/api/evaluation/score` endpoint still accepts precomputed outputs; use the real-device ZIP endpoint for an independent end-to-end benchmark.

## Scientific and deployment scope
See `docs/SCIENTIFIC_SCOPE.md` for detailed image-only limitations, calibration assumptions, validation requirements and clinical deployment prerequisites. The local audit log is hash-chained but is not tamper-proof and does not replace authenticated enterprise audit infrastructure.

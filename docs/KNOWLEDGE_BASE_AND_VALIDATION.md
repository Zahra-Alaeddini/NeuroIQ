# Knowledge base and evaluation protocol

## Curated source register

1. **International QEEG Certification Board (accepted 2024; published 2025).** *Minimum Technical Requirements for Performing Clinical Quantitative Electroencephalography.* https://journals.sagepub.com/doi/10.1177/15500594241308654
   - Supports standardized acquisition, artifact handling, visual inspection, selection and quality reporting before spectral/statistical/topographic analysis.
2. **Ko J, Park U, Kim D, Kang SW (2021).** *Quantitative Electroencephalogram Standardization: A Sex- and Age-Differentiated Normative Database.* Frontiers in Neuroscience 15:766781. https://doi.org/10.3389/fnins.2021.766781
   - Example of a documented reference model built from screened participants; reports age/sex strata and acquisition differences. It is not bundled with NeuroIQ and no data are redistributed here.
3. **Prichep LS (2005).** *Use of Normative Databases and Statistical Methods in Demonstrating Clinical Utility of QEEG: Importance and Cautions.* Clinical EEG and Neuroscience 36(2):82–87. https://doi.org/10.1177/155005940503600207
   - Discusses sampling, inclusion/exclusion, artifact-free reliability/replicability, specificity and sensitivity.
4. **Lorensen TD, Dickson P.** *Quantitative EEG Normative Databases: A Comparative Investigation.* Journal of Neurotherapy. https://www.isnr-jnt.org/article/view/16978
   - Discusses differences among databases and the need to examine confounder control, sampling and methodology.
5. **MNE-Python documentation.** *Spectral analysis and power spectral density.* https://mne.tools/stable/auto_tutorials/time-freq/10_spectrum_class.html
   - Software documentation for spectral estimation from actual EEG data; this is not an image-to-signal reconstruction method.

## Normative CSV contract

Required columns:
`feature,age_min,age_max,sex,condition,montage,reference,mean,sd,n,source,version`

Rows must be user-owned/licensed and have traceable provenance. The API only performs a simple Z-score `(observed - mean) / sd` after exact metadata matching. It intentionally refuses ambiguous zero/multiple matches. The supplied CSV template contains an explicitly synthetic row and must never be treated as normative data.

## Evaluation JSON contract

Use `data/evaluation_template.json` as a format example. Each `predictions[i]` must correspond to independently adjudicated `annotations[i]`. Fields currently scored:
- `image_type`: exact-match accuracy
- `legend_and_scale`: exact-match accuracy (strict; consider a separately normalized metric in a formal study)
- `frequency_bands`: set precision/recall/F1
- `electrode_labels`: set precision/recall/F1

Do not use model-generated annotations as ground truth. Build a de-identified dataset with expert annotations, report inter-rater agreement, split by subject and ideally site/device, and keep a final held-out test set untouched until model/prompt changes are frozen.

## Normative source catalog (reference pointers, not bundled datasets)

- **MNI qEEGt / CHBMP:** published description of age-regression norms from 211 screened healthy participants, ages 5–87, covering eyes-closed, eyes-open and hyperventilation states and approximately 0.39–19.11 Hz. The source describes public toolbox/repository releases. This is a pipeline-specific method, not a generic image-to-Z lookup. https://pmc.ncbi.nlm.nih.gov/articles/PMC7427620/
- **HarMNqEEG (NeuroImage, 2022):** lifespan cross-spectral norms using 1,564 healthy participants from 9 countries, 12 devices and 14 studies; explicitly addresses batch effects and harmonization. Associated data are linked through Synapse and may have access/use conditions. https://www.sciencedirect.com/science/article/pii/S1053811922003147 and https://www.synapse.org/Synapse:syn26712979/wiki/615205
- **ISB-NormDB (Frontiers in Neuroscience, 2021):** published age- and sex-differentiated reference model with 1,289 screened participants, ages 4.5–81. NeuroIQ does not redistribute its data. https://pmc.ncbi.nlm.nih.gov/articles/PMC8718919/

NeuroIQ exposes these references in `/api/normative/sources` as a catalog. None is automatically installed or used to interpret screenshots. Obtain the data/software from the original providers and verify license, intended population, acquisition, montage/reference, state and processing compatibility.


## v0.3 real-device benchmark contract

The preferred end-to-end benchmark is `POST /api/evaluation/run-real-device-benchmark` with a ZIP containing `manifest.json` and referenced image files. `GET /api/evaluation/manifest-template` returns the live schema. Every record must identify a device/software version, contain an independent gold annotation, and be explicitly assigned to the held-out `test` split. The endpoint runs the configured local Vision model and Tesseract OCR independently, groups results by device, and returns precision/recall/F1 and exact-match accuracy with bootstrap intervals. The run stores model identity, annotation protocol metadata and an audit record. Never use the synthetic template as a performance dataset.

The local audit log is JSONL with a hash chain. This provides tamper evidence only; it is not a trusted timestamp service or secure enterprise audit backend.

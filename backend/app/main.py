from __future__ import annotations
import base64, json, os, uuid, io, math, zipfile, hashlib, mimetypes
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from PIL import Image, UnidentifiedImageError
from .image_pipeline import inspect_image
from .normative import parse_normative_csv, compare, NormativeError
from .knowledge import retrieve, DOCUMENTS, NORMATIVE_SOURCES
from .advanced import electrode_match, fit_legend_calibration, grouped_benchmark
from .audit import append_audit, verify_audit

DATA_DIR = Path(os.getenv("DATA_DIR", "./data")); DATA_DIR.mkdir(parents=True, exist_ok=True)
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
MODEL = os.getenv("OLLAMA_VISION_MODEL", "qwen2.5vl:3b")
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "20"))
ALLOWED = {"image/png", "image/jpeg", "image/webp", "image/tiff"}
NORMATIVE_FILE = DATA_DIR / "user_normative_reference.json"
app = FastAPI(title="NeuroIQ API", version="0.3.0", description="Auditable qEEG image workflow platform: image extraction, quality review, comparison and reporting")
app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

PROMPT = '''You are a cautious qEEG IMAGE DOCUMENTATION assistant, not a diagnostic system.
Inspect only visible evidence in the image. Never infer disease, diagnosis, treatment, numerical power, calibrated amplitude, Z-scores, abnormality, electrode identity, montage or acquisition metadata unless explicitly legible.
Return JSON only with keys: image_type (scalp_topography|spectral_plot|connectivity_map|report_page|waveform|unclear), visible_labels (array of exact readable labels), frequency_bands (array of {band, visual_observation, confidence}), electrode_labels (array of exact visible labels), legend_and_scale (exact visible legend description or "not legible"), spatial_observations (array describing visible map appearance without physiology claims), questions_for_reviewer (array), limitations (array).
Separate text you can read from interpretation. If uncertain say unknown. Never turn colors into power values. If image is not clearly qEEG-related say unclear.'''

class NormativeCompare(BaseModel):
    value: float
    feature: str
    age: float
    sex: str
    condition: str
    montage: str
    reference: str

class EvaluateRequest(BaseModel):
    predictions: list[dict] = Field(default_factory=list)
    annotations: list[dict] = Field(default_factory=list)

class ElectrodeRequest(BaseModel):
    labels: list[str] = Field(default_factory=list)
    positions: dict = Field(default_factory=dict)
    head_roi: dict = Field(default_factory=dict)
    orientation: str = "unknown"
    head_roi_verified: bool = False

class CalibrationRequest(BaseModel):
    anchors: list[dict] = Field(default_factory=list)
    roi: dict = Field(default_factory=dict)  # normalized x,y,width,height in [0,1]
    operator: str = ""
    units: str = ""
    scale_verified: bool = False
    roi_verified: bool = False

class CaseMetadataRequest(BaseModel):
    device: str
    montage: str
    reference: str
    condition: str
    sampling_rate_hz: float
    duration_sec: float
    eyes_state: str
    artifact_protocol: str
    electrode_layout: str = "10-20"
    preprocessing: str = ""
    timepoint: str = "unspecified"
    intervention: str = "none"

class CompareCasesRequest(BaseModel):
    case_ids: list[str] = Field(min_length=2, max_length=30)
    comparison_type: str = "band_series"  # band_series | pre_post

class ReportRequest(BaseModel):
    case_ids: list[str] = Field(min_length=1, max_length=20)
    title: str = "NeuroIQ qEEG Image Review Report"
    reviewer: str = ""

class DeviceBenchmarkRequest(BaseModel):
    records: list[dict] = Field(default_factory=list)

@app.get("/health")
async def health():
    model_ok=False
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            r=await client.get(f"{OLLAMA_URL}/api/tags")
            model_ok=r.status_code==200 and any(x.get("name","").startswith(MODEL.split(":")[0]) for x in r.json().get("models",[]))
    except Exception: pass
    return {"status":"ok","service":"NeuroIQ API","version":"0.3.0","vision_model":MODEL,"model_available":model_ok,"ocr":"tesseract optional","normative_reference_loaded":NORMATIVE_FILE.exists(),"mode":"local"}

@app.get("/api/audit")
async def audit_log(limit: int = 200):
    return verify_audit(DATA_DIR,limit)

@app.get("/api/knowledge")
async def knowledge(q: str="qEEG acquisition quality and normative database", limit: int=5):
    return {"query":q,"results":retrieve(q,limit),"documents_available":len(DOCUMENTS),"notice":"Curated reference summaries for research orientation; consult the linked original source before clinical or scientific use."}

@app.get("/api/normative/sources")
async def normative_sources():
    return {"sources":NORMATIVE_SOURCES,"notice":"Catalog only: NeuroIQ does not bundle these normative datasets. Check each original source, access terms, license and pipeline compatibility."}

@app.get("/api/normative/template")
async def normative_template():
    return {"required_columns":["feature","age_min","age_max","sex","condition","montage","reference","mean","sd","n","source","version"],
            "example_row":{"feature":"relative_alpha_power_O1","age_min":20,"age_max":29,"sex":"female","condition":"eyes_closed","montage":"10-20","reference":"linked_ears","mean":0.0,"sd":1.0,"n":100,"source":"USER_SUPPLIED_REFERENCE","version":"example-only"},
            "warning":"The example row is synthetic and MUST NOT be used as a clinical norm. NeuroIQ does not bundle a normative dataset."}

@app.post("/api/normative/upload")
async def upload_normative(file: UploadFile=File(...)):
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(415,"Upload a CSV reference table.")
    raw=await file.read()
    if len(raw)>5*1024*1024: raise HTTPException(413,"Reference CSV exceeds 5 MB.")
    try: rows=parse_normative_csv(raw)
    except NormativeError as exc: raise HTTPException(400,str(exc))
    payload={"uploaded_at":datetime.now(timezone.utc).isoformat(),"filename":file.filename,"rows":rows,
             "notice":"User-supplied reference. Verify licensing, population, acquisition and processing compatibility before use."}
    NORMATIVE_FILE.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
    append_audit(DATA_DIR,"normative_reference_uploaded",file.filename,{"rows":len(rows)})
    return {"status":"loaded","filename":file.filename,"rows":len(rows),"notice":payload["notice"]}

@app.post("/api/normative/compare")
async def normative_compare(req: NormativeCompare):
    if not math.isfinite(req.value) or not math.isfinite(req.age) or req.age < 0:
        raise HTTPException(422,"Observed value and age must be finite; age cannot be negative.")
    if not NORMATIVE_FILE.exists(): raise HTTPException(409,"No user-supplied normative reference is loaded.")
    data=json.loads(NORMATIVE_FILE.read_text(encoding="utf-8"))
    try: result=compare(req.value,req.feature,req.age,req.sex,req.condition,req.montage,req.reference,data["rows"])
    except NormativeError as exc: raise HTTPException(422,str(exc))
    result["reference_file"]=data["filename"]
    return result

@app.post("/api/analyze-image")
async def analyze_image(file: UploadFile=File(...), subject_code: str=Form(default=""), map_label: str=Form(default="Unspecified"), review_mode: str=Form(default="research"), context: str=Form(default=""), device: str=Form(default="unspecified"), acquisition_metadata: str=Form(default="{}")):
    if file.content_type not in ALLOWED: raise HTTPException(415,"Unsupported image type. Upload PNG, JPEG, WEBP, or TIFF.")
    raw=await file.read()
    if len(raw)>MAX_UPLOAD_MB*1024*1024: raise HTTPException(413,f"Image exceeds {MAX_UPLOAD_MB} MB limit.")
    try:
        img=Image.open(io.BytesIO(raw)); img.verify(); img=Image.open(io.BytesIO(raw)).convert("RGB")
    except (UnidentifiedImageError,OSError): raise HTTPException(400,"The uploaded file is not a readable image.")
    if img.width<100 or img.height<100: raise HTTPException(400,"Image resolution is too small for review.")
    if img.width*img.height>40_000_000: raise HTTPException(413,"Image exceeds the 40-megapixel safety limit.")
    original_dimensions={"width":img.width,"height":img.height}
    extraction=inspect_image(img)
    try:
        acquisition=json.loads(acquisition_metadata)
        if not isinstance(acquisition,dict): acquisition={}
    except Exception: acquisition={}
    acquisition.setdefault("device",device or "unspecified")
    case_id=str(uuid.uuid4())
    # Preserve the source bytes and a lossless RGB working image. Calibration and
    # browser color sampling both use this same PNG, never the lossy VLM thumbnail.
    safe_name=f"{case_id}.png"; working_image=img.copy(); working_image.thumbnail((3000,3000),resample=Image.Resampling.NEAREST); working_image.save(DATA_DIR/safe_name,format="PNG",compress_level=1)
    source_ext={"image/png":".png","image/jpeg":".jpg","image/webp":".webp","image/tiff":".tiff"}.get(file.content_type,".bin")
    source_name=f"{case_id}.source{source_ext}"; (DATA_DIR/source_name).write_bytes(raw)
    vlm_image=img.copy(); vlm_image.thumbnail((1800,1800)); buffer=io.BytesIO(); vlm_image.save(buffer,format="JPEG",quality=91)
    encoded=base64.b64encode(buffer.getvalue()).decode("ascii")
    mode=review_mode if review_mode in {"research","clinical_review"} else "research"
    prompt=PROMPT+f"\nReviewer label (unverified): {map_label}. Context (unverified): {context[:1500]}\nDeterministic OCR candidate text: {extraction['ocr']['text'][:2500]}\nCandidate electrodes from OCR: {extraction['electrodes_detected']}\nCandidate bands from OCR: {extraction['frequency_bands_detected']}\nImage category candidate: {extraction['image_type_candidate']}\nReview mode: {mode}. Treat OCR as candidate only; do not silently correct it."
    try:
        async with httpx.AsyncClient(timeout=240) as client:
            response=await client.post(f"{OLLAMA_URL}/api/generate",json={"model":MODEL,"prompt":prompt,"images":[encoded],"stream":False,"format":"json","options":{"temperature":0.05}})
            response.raise_for_status(); payload=response.json()
        try: result=json.loads(payload.get("response","{}"))
        except json.JSONDecodeError: result={"image_type":"unclear","limitations":["Vision model returned invalid JSON."],"raw_response":payload.get("response","")[:2000]}
        if not isinstance(result, dict):
            result={"image_type":"unclear","limitations":["Vision model response was not a JSON object."],"raw_response":str(result)[:2000]}
    except httpx.HTTPError as exc:
        raise HTTPException(503,f"Local vision model unavailable: {str(exc)[:240]}")
    # Preserve exact deterministic extractions separately; never let VLM overwrite them.
    result.setdefault("image_type",extraction["image_type_candidate"])
    result["image_extraction"]=extraction
    result["provenance"]={"vision_model":MODEL,"ocr_engine":"Tesseract (if installed)","image_processing":"Pillow palette summary","clinical_measurements_computed":False,"normative_comparison_computed":False}
    if not isinstance(result.get("limitations"), list):
        result["limitations"]=[str(result.get("limitations", ""))] if result.get("limitations") else []
    result["limitations"] += ["Image-only review cannot calculate EEG power, PSD, coherence, phase synchrony or source localization.",
        "No normative Z-score or clinical abnormality was computed from this image.",
        "Verify OCR labels, electrode names, legend, units, orientation and montage against the original report."]
    record={"id":case_id,"created_at":datetime.now(timezone.utc).isoformat(),"subject_code":subject_code[:80],"map_label":map_label[:100],"review_mode":mode,
            "filename":file.filename,"image_path":safe_name,"source_image_path":source_name,"source_sha256":hashlib.sha256(raw).hexdigest(),"dimensions":original_dimensions,"working_image_dimensions":{"width":working_image.width,"height":working_image.height},"analysis":result,"acquisition_metadata":acquisition,"electrode_review":electrode_match(extraction.get("electrodes_detected",[]),extraction.get("electrode_positions",{})),
            "review_status":"AI draft — expert verification required"}
    (DATA_DIR/f"{case_id}.json").write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding="utf-8")
    append_audit(DATA_DIR,"image_case_created",case_id,{"map_label":map_label[:100],"review_mode":mode,"image_type":result.get("image_type")})
    return record

@app.get("/api/cases")
async def list_cases():
    items=[]
    for p in DATA_DIR.glob("*.json"):
        if p.name==NORMATIVE_FILE.name: continue
        try: uuid.UUID(p.stem)
        except ValueError: continue
        try:
            item=json.loads(p.read_text(encoding="utf-8")); item.pop("image_path",None); item.pop("source_image_path",None); items.append(item)
        except Exception: continue
    return sorted(items,key=lambda x:x.get("created_at",""),reverse=True)[:100]

@app.get("/api/cases/{case_id}/source")
async def get_original_case_source(case_id: str):
    try: uuid.UUID(case_id)
    except ValueError: raise HTTPException(400,"Invalid case id")
    p=DATA_DIR/f"{case_id}.json"
    if not p.exists(): raise HTTPException(404,"Case not found")
    record=json.loads(p.read_text(encoding="utf-8")); source_path=DATA_DIR/record.get("source_image_path","")
    if not source_path.is_file(): raise HTTPException(404,"Original source image is not available for this legacy case")
    return FileResponse(source_path,media_type=mimetypes.guess_type(str(source_path))[0] or "application/octet-stream",filename=record.get("filename") or source_path.name)

@app.get("/api/cases/{case_id}/image")
async def get_case_image(case_id: str):
    try: uuid.UUID(case_id)
    except ValueError: raise HTTPException(400,"Invalid case id")
    p=DATA_DIR/f"{case_id}.json"
    if not p.exists(): raise HTTPException(404,"Case not found")
    record=json.loads(p.read_text(encoding="utf-8")); image_path=DATA_DIR/record.get("image_path","")
    if not image_path.is_file(): raise HTTPException(404,"Case image not found")
    return FileResponse(image_path,media_type=mimetypes.guess_type(str(image_path))[0] or "image/png")

@app.get("/api/cases/{case_id}")
async def get_case(case_id:str):
    try: uuid.UUID(case_id)
    except ValueError: raise HTTPException(400,"Invalid case id")
    p=DATA_DIR/f"{case_id}.json"
    if not p.exists(): raise HTTPException(404,"Case not found")
    return json.loads(p.read_text(encoding="utf-8"))

@app.post("/api/electrodes/match")
async def match_standard_electrodes(req: ElectrodeRequest):
    return electrode_match(req.labels)

@app.put("/api/cases/{case_id}/acquisition")
async def update_acquisition(case_id: str, req: CaseMetadataRequest):
    try: uuid.UUID(case_id)
    except ValueError: raise HTTPException(400,"Invalid case id")
    path=DATA_DIR/f"{case_id}.json"
    if not path.exists(): raise HTTPException(404,"Case not found")
    if req.sampling_rate_hz<=0 or req.duration_sec<=0: raise HTTPException(422,"Sampling rate and duration must be positive.")
    record=json.loads(path.read_text(encoding="utf-8")); record["acquisition_metadata"]=req.model_dump(); record["acquisition_metadata_status"]="operator_entered_unverified"
    path.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding="utf-8")
    append_audit(DATA_DIR,"acquisition_metadata_updated",case_id,{"fields":list(record["acquisition_metadata"].keys())})
    return {"status":"saved","case_id":case_id,"metadata":record["acquisition_metadata"],"notice":"Metadata are operator-entered. Verify against the original acquisition log/device export."}

@app.post("/api/cases/{case_id}/electrode-review")
async def case_electrode_review(case_id: str, req: ElectrodeRequest):
    try: uuid.UUID(case_id)
    except ValueError: raise HTTPException(400,"Invalid case id")
    path=DATA_DIR/f"{case_id}.json"
    if not path.exists(): raise HTTPException(404,"Case not found")
    record=json.loads(path.read_text(encoding="utf-8")); record["electrode_review"]=electrode_match(req.labels,req.positions,req.head_roi if req.head_roi_verified else None,req.orientation); record["electrode_review"]["reviewer_labels"]=req.labels
    record["electrode_review"]["status"]="candidate_mapping_pending_human_signoff"
    if req.orientation not in {"unknown","image_left_is_patient_left","image_left_is_patient_right"}: raise HTTPException(422,"Unsupported image orientation.")
    if req.head_roi_verified:
        roi=req.head_roi
        if not all(k in roi for k in ("x","y","width","height")) or any(not isinstance(roi[k],(int,float)) or roi[k]<0 or roi[k]>1 for k in ("x","y","width","height")) or roi["width"]<=0 or roi["height"]<=0 or roi["x"]+roi["width"]>1 or roi["y"]+roi["height"]>1:
            raise HTTPException(422,"Verified head ROI must be normalized x/y/width/height inside the image.")
    path.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding="utf-8")
    append_audit(DATA_DIR,"electrode_mapping_reviewed",case_id,{"candidate_count":len(record["electrode_review"].get("matches",[]))})
    return record["electrode_review"]

@app.post("/api/cases/{case_id}/legend-calibration")
async def calibrate_case_legend(case_id: str, req: CalibrationRequest):
    try: uuid.UUID(case_id)
    except ValueError: raise HTTPException(400,"Invalid case id")
    path=DATA_DIR/f"{case_id}.json"
    if not path.exists(): raise HTTPException(404,"Case not found")
    if not req.scale_verified: raise HTTPException(422,"Operator must confirm that the displayed legend, units and numeric ticks are readable and valid before calibration.")
    if not req.roi_verified: raise HTTPException(422,"Operator must confirm that the selected ROI contains only the intended map region.")
    try: model=fit_legend_calibration(req.anchors)
    except ValueError as exc: raise HTTPException(422,str(exc))
    roi=req.roi
    if not all(k in roi for k in ("x","y","width","height")) or any(not isinstance(roi[k],(int,float)) or roi[k]<0 or roi[k]>1 for k in ("x","y","width","height")) or roi["width"]<=0 or roi["height"]<=0 or roi["x"]+roi["width"]>1 or roi["y"]+roi["height"]>1:
        raise HTTPException(422,"ROI must be normalized x/y/width/height inside the image.")
    record=json.loads(path.read_text(encoding="utf-8")); image_path=DATA_DIR/record["image_path"]
    im=Image.open(image_path).convert("RGB"); w,h=im.size; x0=int(roi["x"]*w); y0=int(roi["y"]*h); x1=max(x0+1,int((roi["x"]+roi["width"])*w)); y1=max(y0+1,int((roi["y"]+roi["height"])*h))
    coeff=model["coefficients"]; vals=[]; low=min(float(a["value"]) for a in req.anchors); high=max(float(a["value"]) for a in req.anchors)
    for r,g,b in im.crop((x0,y0,x1,y1)).resize((min(500,x1-x0),min(500,y1-y0))).getdata(): vals.append(min(high,max(low,coeff[0]+coeff[1]*r+coeff[2]*g+coeff[3]*b)))
    vals.sort(); pick=lambda q: round(vals[min(len(vals)-1,int((len(vals)-1)*q))],5)
    model.update({"units":req.units,"roi":roi,"operator":req.operator,"calibrated_pixel_summary":{"n_pixels":len(vals),"p05":pick(.05),"median":pick(.5),"p95":pick(.95),"values_clipped_to_anchor_range":[low,high]},"created_at":datetime.now(timezone.utc).isoformat(),"human_signoff_required":True})
    record["legend_calibration"]=model; path.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding="utf-8")
    append_audit(DATA_DIR,"legend_calibration_created",case_id,{"r_squared":model["r_squared"],"rmse":model["leave_one_out_rmse_in_legend_units"],"units":req.units,"roi":roi},req.operator or "local_operator")
    return model

@app.post("/api/cases/compare")
async def compare_case_images(req: CompareCasesRequest):
    if len(set(req.case_ids))!=len(req.case_ids): raise HTTPException(422,"Duplicate case IDs are not allowed.")
    records=[]
    for cid in req.case_ids:
        try: uuid.UUID(cid)
        except ValueError: raise HTTPException(400,f"Invalid case id: {cid}")
        p=DATA_DIR/f"{cid}.json"
        if not p.exists(): raise HTTPException(404,f"Case not found: {cid}")
        records.append(json.loads(p.read_text(encoding="utf-8")))
    subjects={r.get("subject_code") for r in records}
    if len(subjects)!=1 or not next(iter(subjects)): raise HTTPException(422,"All maps must share the same non-empty pseudonymous subject code.")
    fields=("device","montage","reference","condition","sampling_rate_hz","duration_sec","eyes_state","artifact_protocol","electrode_layout","preprocessing")
    missing={r["id"]:[f for f in fields if not (r.get("acquisition_metadata") or {}).get(f)] for r in records}
    if any(missing.values()): raise HTTPException(422,{"message":"Complete acquisition metadata are required before comparison.","missing":missing})
    baseline=records[0]["acquisition_metadata"]
    mismatches={r["id"]:[f for f in fields if r["acquisition_metadata"].get(f)!=baseline.get(f)] for r in records[1:]}
    if any(mismatches.values()): raise HTTPException(422,{"message":"Acquisition conditions do not match. Comparison blocked to prevent confounded interpretation.","mismatches":mismatches})
    if req.comparison_type not in {"band_series","pre_post"}: raise HTTPException(422,"comparison_type must be band_series or pre_post")
    if req.comparison_type=="pre_post":
        tps=[r["acquisition_metadata"].get("timepoint") for r in records]
        if "pre" not in tps or "post" not in tps: raise HTTPException(422,"Pre/post comparison requires explicit timepoint=pre and timepoint=post metadata.")
        interventions={r["acquisition_metadata"].get("intervention") for r in records}
        if len(interventions)!=1 or "none" in interventions: raise HTTPException(422,"Pre/post comparison requires the same explicitly named intervention in all cases.")
    append_audit(DATA_DIR,"case_comparison_completed",str(uuid.uuid4()),{"comparison_type":req.comparison_type,"case_ids":req.case_ids,"controlled_fields":list(fields)})
    return {"comparison_type":req.comparison_type,"subject_code":next(iter(subjects)),"cases":[{"id":r["id"],"map_label":r.get("map_label"),"filename":r.get("filename"),"created_at":r.get("created_at"),"image_type":(r.get("analysis") or {}).get("image_type"),"bands":(r.get("analysis") or {}).get("image_extraction",{}).get("frequency_bands_detected",[]),"electrodes":(r.get("electrode_review") or {}).get("matches",[]),"calibration":r.get("legend_calibration",{}).get("calibrated_pixel_summary"),"timepoint":r["acquisition_metadata"].get("timepoint")} for r in records],"controlled_fields":fields,"acquisition_metadata":baseline,"status":"metadata_controlled_visual_review","notice":"Images are presented for side-by-side expert review. No physiological change score is calculated unless independently measured numeric features are supplied using a validated common scale. Pixel/color differences alone are not clinical change."}

@app.post("/api/reports/pdf")
async def create_scientific_report(req: ReportRequest):
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image as RLImage, PageBreak, Table, TableStyle
        from xml.sax.saxutils import escape
    except Exception: raise HTTPException(503,"PDF reporting dependency is unavailable.")
    records=[]
    for cid in req.case_ids:
        try: uuid.UUID(cid)
        except ValueError: raise HTTPException(400,f"Invalid case id: {cid}")
        p=DATA_DIR/f"{cid}.json"
        if not p.exists(): raise HTTPException(404,f"Case not found: {cid}")
        records.append(json.loads(p.read_text(encoding="utf-8")))
    from .knowledge import DOCUMENTS
    out=DATA_DIR/f"neuroiq-report-{uuid.uuid4()}.pdf"; styles=getSampleStyleSheet(); story=[]
    esc=lambda value: escape(str(value))
    story += [Paragraph(esc(req.title),styles["Title"]),Paragraph("Research-support image review · Human verification required",styles["Heading2"]),Spacer(1,5*mm)]
    story.append(Paragraph(f"Reviewer: {esc(req.reviewer or 'Not specified')} · Generated: {datetime.now(timezone.utc).isoformat()}",styles["Normal"]))
    story.append(Paragraph("Scope: this report documents visible image evidence and operator-supplied metadata. It does not diagnose, reconstruct raw EEG, or establish clinical abnormality.",styles["BodyText"]))
    for idx,r in enumerate(records):
        story.append(PageBreak()); story.append(Paragraph(f"Case {idx+1}: {esc(r.get('map_label','Unlabelled map'))}",styles["Heading1"]))
        story.append(Paragraph(f"Pseudonymous subject: {esc(r.get('subject_code') or 'Not supplied')} · Case ID: {esc(r['id'])}",styles["Normal"]))
        if r.get("source_sha256"): story.append(Paragraph(f"Original source SHA-256: {esc(r['source_sha256'])}",styles["Normal"]))
        imgp=DATA_DIR/r.get("image_path","")
        if imgp.exists():
            try:
                im=RLImage(str(imgp),width=165*mm,height=110*mm,kind='proportional'); story.append(im)
            except Exception: pass
        a=r.get("acquisition_metadata") or {}; rows=[["Acquisition field","Recorded value"]]+[[esc(k),esc(v)] for k,v in a.items()]
        if len(rows)>1:
            tb=Table(rows,colWidths=[55*mm,110*mm]); tb.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#20334b")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),.3,colors.grey),("FONTSIZE",(0,0),(-1,-1),8),("VALIGN",(0,0),(-1,-1),"TOP")])); story.append(tb)
        an=r.get("analysis") or {}
        for heading,key in [("Image category","image_type"),("Visible observations","spatial_observations"),("Frequency band labels","frequency_bands"),("Visible labels","visible_labels"),("Legend and scale","legend_and_scale"),("OCR transcript","image_extraction.ocr.text"),("Limitations","limitations")]:
            story.append(Paragraph(heading,styles["Heading3"]))
            if key=="image_extraction.ocr.text": val=((an.get("image_extraction") or {}).get("ocr") or {}).get("text","")
            else: val=an.get(key,"")
            story.append(Paragraph(esc("; ".join(str(x) for x in val) if isinstance(val,list) else str(val or "Not recorded")),styles["BodyText"]))
        extraction=(an.get("image_extraction") or {})
        if extraction.get("electrodes_detected"): story.append(Paragraph("OCR electrode candidates",styles["Heading3"])); story.append(Paragraph(esc(extraction["electrodes_detected"]),styles["BodyText"]))
        if extraction.get("legend_candidates"): story.append(Paragraph("OCR scale/tick candidates",styles["Heading3"])); story.append(Paragraph(esc(extraction["legend_candidates"]),styles["BodyText"]))
        if r.get("electrode_review"): story.append(Paragraph("10–20 electrode mapping candidates",styles["Heading3"])); story.append(Paragraph(esc(r["electrode_review"].get("matches",[])),styles["BodyText"]))
        if r.get("legend_calibration"): story.append(Paragraph("Legend calibration",styles["Heading3"])); story.append(Paragraph(esc(r["legend_calibration"]),styles["BodyText"]))
    story.append(PageBreak()); story.append(Paragraph("Scientific references and methods",styles["Heading1"]))
    for d in DOCUMENTS:
        story.append(Paragraph(esc(d.get("title","Reference")),styles["Heading3"])); story.append(Paragraph(esc(str(d.get("summary",""))+" Source: "+str(d.get("url",""))),styles["BodyText"]))
    story.append(Spacer(1,4*mm)); story.append(Paragraph("Quality statement: electrode matches, OCR and VLM outputs remain candidate evidence until signed off by a qualified reviewer. Legend calibration is image-specific and requires verified units, anchors and region of interest. Cross-session comparisons are blocked when acquisition metadata differ or are missing.",styles["BodyText"]))
    SimpleDocTemplate(str(out),pagesize=A4,rightMargin=20*mm,leftMargin=20*mm,topMargin=18*mm,bottomMargin=18*mm,title=req.title).build(story)
    append_audit(DATA_DIR,"scientific_report_generated",out.stem,{"case_ids":req.case_ids,"title":req.title},req.reviewer or "local_operator")
    return FileResponse(out,media_type="application/pdf",filename="NeuroIQ-Scientific-Review-Report.pdf")

@app.get("/api/evaluation/manifest-template")
async def evaluation_manifest_template():
    return {"manifest.json":{"dataset_name":"deidentified_real_device_images","split":"test","annotation_protocol":"two blinded expert annotators with adjudication","annotator_count":2,"adjudicated":True,"records":[{"image":"images/deviceA_case001.png","split":"test","device":"Manufacturer Model / software version","gold":{"image_type":"scalp_topography","electrode_labels":["Fp1","Fp2","Cz"],"frequency_bands":["Alpha"],"visible_labels":["Eyes closed"],"legend_and_scale":"-3 to +3 µV"}}]},"requirements":["Use de-identified real qEEG images and remove patient identifiers.","Gold labels must be independently annotated by qualified reviewers; document inter-rater agreement.","Include device manufacturer, model, software version, export settings and image type.","Do not mix train/tuning images with the held-out test set.","Vision and OCR are run independently on each image by NeuroIQ."],"archive":"ZIP containing manifest.json and each referenced image path."}

@app.post("/api/evaluation/run-real-device-benchmark")
async def run_real_device_benchmark(file: UploadFile=File(...)):
    if not (file.filename or "").lower().endswith(".zip"): raise HTTPException(415,"Upload a ZIP archive with manifest.json and real image files.")
    raw=await file.read()
    if len(raw)>250*1024*1024: raise HTTPException(413,"Benchmark archive exceeds 250 MB.")
    try: archive=zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile: raise HTTPException(400,"Invalid ZIP archive.")
    names=archive.namelist()
    infos=archive.infolist(); total_uncompressed=sum(info.file_size for info in infos)
    unsafe=any(n.startswith(("/","\\")) or ".." in Path(n.replace("\\","/")).parts or (len(n)>1 and n[1]==":") for n in names)
    has_symlink=any((info.external_attr >> 16) & 0o170000 == 0o120000 for info in infos)
    if len(names)>1002 or len(names)!=len(set(names)) or unsafe or has_symlink or total_uncompressed>500*1024*1024: raise HTTPException(400,"Unsafe, duplicated or oversized archive structure.")
    if "manifest.json" not in names: raise HTTPException(400,"manifest.json is missing.")
    try: manifest=json.loads(archive.read("manifest.json")); items=manifest.get("records",[])
    except Exception: raise HTTPException(400,"manifest.json is invalid.")
    if not items or len(items)>500: raise HTTPException(400,"Manifest must contain between 1 and 500 image records.")
    if not MODEL: raise HTTPException(503,"Vision model is not configured.")
    for idx,item in enumerate(items):
        if str(item.get("split", manifest.get("split", ""))).lower()!="test": raise HTTPException(400,f"Record {idx+1} must be explicitly assigned to the held-out test split.")
        if not str(item.get("device", "")).strip(): raise HTTPException(400,f"Record {idx+1} is missing manufacturer/model/software device identity.")
        gold=item.get("gold")
        if not isinstance(gold,dict) or not all(k in gold for k in ("image_type","electrode_labels","frequency_bands","legend_and_scale")):
            raise HTTPException(400,f"Record {idx+1} gold annotation must include image_type, electrode_labels, frequency_bands and legend_and_scale.")
        if not isinstance(gold.get("electrode_labels"),list) or not isinstance(gold.get("frequency_bands"),list): raise HTTPException(400,f"Record {idx+1} gold electrode/band labels must be arrays.")
    scored=[]
    async with httpx.AsyncClient(timeout=240) as client:
        for idx,item in enumerate(items):
            image_name=str(item.get("image", "")); device=str(item.get("device", "unspecified")); gold=item.get("gold")
            if image_name not in names or not isinstance(gold,dict): raise HTTPException(400,f"Record {idx+1} must reference an archive image and contain independent gold annotations.")
            try:
                image=Image.open(io.BytesIO(archive.read(image_name))).convert("RGB")
                if image.width<100 or image.height<100 or image.width*image.height>40_000_000: raise ValueError("image dimensions outside the supported safety range")
            except Exception: raise HTTPException(400,f"Cannot decode usable image in record {idx+1}.")
            ocr=inspect_image(image)
            ocr_prediction={"image_type":ocr["image_type_candidate"],"electrode_labels":ocr["electrodes_detected"],"frequency_bands":[{"band":x} for x in ocr["frequency_bands_detected"]],"visible_labels":[x["text"] for x in ocr["ocr"]["tokens"]],"legend_and_scale":ocr["legend_candidates"]["edge_text"]}
            buffer=io.BytesIO(); image.thumbnail((1800,1800)); image.save(buffer,format="JPEG",quality=90); encoded=base64.b64encode(buffer.getvalue()).decode("ascii")
            prompt=PROMPT+"\nThis is an independent benchmark. Extract only visible image evidence. Preserve uncertainty."
            vision_parse_error=None
            try:
                response=await client.post(f"{OLLAMA_URL}/api/generate",json={"model":MODEL,"prompt":prompt,"images":[encoded],"stream":False,"format":"json","options":{"temperature":0.0}}); response.raise_for_status()
                try:
                    vision=json.loads(response.json().get("response","{}"))
                    if not isinstance(vision,dict): raise ValueError("non-object JSON")
                except Exception as parse_exc:
                    vision={}; vision_parse_error=str(parse_exc)[:160]
            except Exception as exc: raise HTTPException(503,f"Vision inference failed at record {idx+1}: {str(exc)[:180]}")
            scored.append({"device":device,"vision":vision,"ocr":ocr_prediction,"gold":gold,"vision_parse_error":vision_parse_error})
    try: metrics=grouped_benchmark(scored)
    except ValueError as exc: raise HTTPException(422,str(exc))
    run_id=str(uuid.uuid4()); audit={"run_id":run_id,"created_at":datetime.now(timezone.utc).isoformat(),"dataset_name":manifest.get("dataset_name",file.filename),"annotation_protocol":manifest.get("annotation_protocol","not_reported"),"annotator_count":manifest.get("annotator_count"),"adjudicated":manifest.get("adjudicated",False),"vision_model":MODEL,"ocr_engine":"Tesseract (if installed)","metrics":metrics,"records":[{"device":x["device"],"vision":x["vision"],"ocr":x["ocr"],"gold":x["gold"]} for x in scored]}
    (DATA_DIR/f"benchmark-{run_id}.json").write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding="utf-8")
    append_audit(DATA_DIR,"real_device_benchmark_completed",run_id,{"records":len(scored),"vision_model":MODEL,"devices":list(metrics.get("by_device",{}).keys())})
    return {"run_id":run_id,"created_at":audit["created_at"],"dataset_name":audit["dataset_name"],"annotation_protocol":audit["annotation_protocol"],"annotator_count":audit["annotator_count"],"adjudicated":audit["adjudicated"],"vision_model":MODEL,"ocr_engine":audit["ocr_engine"],**metrics,"audit_record":f"benchmark-{run_id}.json"}

@app.post("/api/evaluation/device-benchmark")
async def device_benchmark(req: DeviceBenchmarkRequest):
    try: return grouped_benchmark(req.records)
    except ValueError as exc: raise HTTPException(422,str(exc))

@app.post("/api/evaluation/score")
async def evaluation_score(req: EvaluateRequest):
    """Score model outputs against independently prepared, de-identified gold annotations."""
    if not req.predictions or len(req.predictions)!=len(req.annotations):
        raise HTTPException(400,"Provide equal non-empty predictions and annotations arrays, aligned by item.")
    fields=["image_type","legend_and_scale"]
    exact={f:{"correct":0,"total":0,"accuracy":None} for f in fields}
    band_tp=band_fp=band_fn=0; electrode_tp=electrode_fp=electrode_fn=0
    for pred,gold in zip(req.predictions,req.annotations):
        for f in fields:
            if f in gold:
                exact[f]["total"]+=1; exact[f]["correct"]+=int(str(pred.get(f,"")).strip().lower()==str(gold[f]).strip().lower())
        for key,counts in [("frequency_bands",None),("electrode_labels",None)]:
            pset={str(x.get("band", "") if isinstance(x,dict) and key=="frequency_bands" else x).lower() for x in (pred.get(key) or [])}; gset={str(x.get("band", "") if isinstance(x,dict) and key=="frequency_bands" else x).lower() for x in (gold.get(key) or [])}
            if key=="frequency_bands": band_tp+=len(pset&gset); band_fp+=len(pset-gset); band_fn+=len(gset-pset)
            else: electrode_tp+=len(pset&gset); electrode_fp+=len(pset-gset); electrode_fn+=len(gset-pset)
    for f in fields: exact[f]["accuracy"]=round(exact[f]["correct"]/exact[f]["total"],4) if exact[f]["total"] else None
    def metrics(tp,fp,fn):
        precision=tp/(tp+fp) if tp+fp else 0; recall=tp/(tp+fn) if tp+fn else 0
        return {"precision":round(precision,4),"recall":round(recall,4),"f1":round(2*precision*recall/(precision+recall),4) if precision+recall else 0,"tp":tp,"fp":fp,"fn":fn}
    return {"items":len(req.predictions),"exact_match":exact,"frequency_band_extraction":metrics(band_tp,band_fp,band_fn),"electrode_extraction":metrics(electrode_tp,electrode_fp,electrode_fn),
            "warning":"This is a dataset-specific extraction benchmark, not clinical validation, diagnostic accuracy, or evidence of clinical utility. Report confidence intervals and subgroup performance in formal evaluation."}

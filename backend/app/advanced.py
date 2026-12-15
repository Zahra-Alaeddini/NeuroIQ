"""Auditable qEEG image-workflow utilities. No EEG signal inference is performed."""
from __future__ import annotations
import math, re, statistics, random
from difflib import SequenceMatcher
from typing import Any

# International 10-20 / commonly used 10-10 scalp positions in normalized head coordinates.
# Coordinates are schematic 2-D scalp positions for label validation, not digitized sensor locations.
ELECTRODE_XY = {
    "Fp1":(-.30,-.83),"Fp2":(.30,-.83),"F7":(-.78,-.48),"F3":(-.34,-.48),"Fz":(0,-.50),"F4":(.34,-.48),"F8":(.78,-.48),
    "T7":(-.94,0),"C3":(-.40,0),"Cz":(0,0),"C4":(.40,0),"T8":(.94,0),
    "P7":(-.78,.48),"P3":(-.34,.48),"Pz":(0,.50),"P4":(.34,.48),"P8":(.78,.48),
    "O1":(-.30,.83),"Oz":(0,.88),"O2":(.30,.83),
    "AF3":(-.30,-.68),"AF4":(.30,-.68),"F1":(-.17,-.45),"F2":(.17,-.45),"F5":(-.58,-.45),"F6":(.58,-.45),
    "FC1":(-.20,-.25),"FC2":(.20,-.25),"FC3":(-.48,-.25),"FC4":(.48,-.25),"FC5":(-.68,-.25),"FC6":(.68,-.25),
    "C1":(-.20,0),"C2":(.20,0),"C5":(-.65,0),"C6":(.65,0),
    "CP1":(-.20,.25),"CP2":(.20,.25),"CP3":(-.48,.25),"CP4":(.48,.25),"CP5":(-.68,.25),"CP6":(.68,.25),
    "PO3":(-.30,.68),"PO4":(.30,.68),"PO7":(-.60,.70),"PO8":(.60,.70),"FT7":(-.88,-.25),"FT8":(.88,-.25),"TP7":(-.88,.25),"TP8":(.88,.25),
    "A1":(-1.03,.22),"A2":(1.03,.22),"M1":(-1.05,.10),"M2":(1.05,.10)
}
ALIASES = {"T3":"T7","T4":"T8","T5":"P7","T6":"P8","M1":"A1","M2":"A2"}

def electrode_match(labels: list[str], positions: dict | None = None, head_roi: dict | None = None, orientation: str = "unknown") -> dict[str, Any]:
    out=[]; seen=set()
    for raw in labels:
        token=re.sub(r"[^A-Za-z0-9]", "", str(raw)).upper()
        token=token.replace("FP", "FP")
        canonical=next((k for k in ELECTRODE_XY if k.upper()==token), None)
        if not canonical: canonical=ALIASES.get(token)
        if canonical and canonical not in seen:
            seen.add(canonical)
            item={"observed":raw,"canonical":canonical,"status":"candidate_exact_or_legacy_alias","standard_xy":ELECTRODE_XY[canonical],"requires_human_confirmation":True}
            observed=(positions or {}).get(canonical) or (positions or {}).get(raw)
            if isinstance(observed,list) and observed: observed=observed[0]
            if isinstance(observed,dict):
                item["image_position"]={"x":observed.get("x"),"y":observed.get("y"),"confidence":observed.get("confidence")}
                if head_roi and orientation in {"image_left_is_patient_left","image_left_is_patient_right"}:
                    cx=head_roi.get("x",0)+head_roi.get("width",1)/2; cy=head_roi.get("y",0)+head_roi.get("height",1)/2
                    rx=head_roi.get("width",1)/2; ry=head_roi.get("height",1)/2
                    px=observed.get("x_norm",observed.get("x")); py=observed.get("y_norm",observed.get("y"))
                    if px is not None and py is not None and rx>0 and ry>0:
                        nx=(px-cx)/rx; ny=(py-cy)/ry
                        if orientation=="image_left_is_patient_right": nx=-nx
                        item["position_fit"]={"observed_head_xy":[round(nx,3),round(ny,3)],"distance_to_standard":round(math.dist((nx,ny),ELECTRODE_XY[canonical]),3),"orientation":orientation,"status":"geometric_candidate_only"}
            out.append(item)
            continue
        ranked=sorted(((SequenceMatcher(None,token,k.upper()).ratio(),k) for k in ELECTRODE_XY),reverse=True)
        score,name=ranked[0] if ranked else (0,None)
        out.append({"observed":raw,"canonical_candidate":name if score>=.78 else None,"similarity":round(score,3),"status":"fuzzy_candidate" if score>=.78 else "unmatched","requires_human_confirmation":True})
    return {"standard":"International 10-20 with selected 10-10 extensions","matches":out,"coverage":round(sum(1 for x in out if x.get("canonical"))/max(len(out),1),3),"coordinates_note":"Schematic normalized scalp coordinates; geometric residuals are only candidate checks after operator-defined head ROI and left/right orientation. Not a digitizer transform."}

def fit_legend_calibration(anchors: list[dict[str,Any]]) -> dict[str,Any]:
    """Fit value = b0 + b1*R + b2*G + b3*B using operator-picked legend swatches.

    At least five anchors are required so each point can be held out in leave-one-out
    validation rather than accepting a four-point exact interpolation as evidence.
    """
    if len(anchors)<5: raise ValueError("At least five operator-verified color/value anchors are required for leave-one-out validation.")
    rows=[]; ys=[]
    for a in anchors:
        rgb=a.get("rgb"); value=a.get("value")
        if not isinstance(rgb,list) or len(rgb)!=3 or any(not isinstance(v,(int,float)) or v<0 or v>255 for v in rgb): raise ValueError("Each anchor requires RGB channels in [0,255].")
        if not isinstance(value,(int,float)) or not math.isfinite(value): raise ValueError("Each anchor requires a finite numeric value.")
        rows.append([1.0,*[float(v) for v in rgb]]); ys.append(float(value))
    def solve(xrows,xys):
        n=4; a=[[sum(row[i]*row[j] for row in xrows) for j in range(n)]+[sum(xrows[k][i]*xys[k] for k in range(len(xrows)))] for i in range(n)]
        for i in range(n):
            pivot=max(range(i,n),key=lambda r:abs(a[r][i]))
            if abs(a[pivot][i])<1e-8: raise ValueError("Legend colors do not span a stable calibration; choose more distinct swatches.")
            a[i],a[pivot]=a[pivot],a[i]; div=a[i][i]; a[i]=[v/div for v in a[i]]
            for r in range(n):
                if r==i: continue
                factor=a[r][i]; a[r]=[a[r][c]-factor*a[i][c] for c in range(n+1)]
        return [a[i][-1] for i in range(n)]
    coeff=solve(rows,ys)
    pred=[sum(coeff[j]*row[j] for j in range(4)) for row in rows]
    mean=sum(ys)/len(ys); ss_res=sum((y-p)**2 for y,p in zip(ys,pred)); ss_tot=sum((y-mean)**2 for y in ys)
    in_sample_r2=1-ss_res/ss_tot if ss_tot else 0.0
    cv_pred=[]
    for i in range(len(rows)):
        train_rows=rows[:i]+rows[i+1:]; train_y=ys[:i]+ys[i+1:]
        cv_coeff=solve(train_rows,train_y); cv_pred.append(sum(cv_coeff[j]*rows[i][j] for j in range(4)))
    cv_res=sum((y-p)**2 for y,p in zip(ys,cv_pred)); cv_rmse=math.sqrt(cv_res/len(ys)); cv_r2=1-cv_res/ss_tot if ss_tot else 0.0
    if cv_r2<.90: raise ValueError(f"Calibration rejected: leave-one-out validation R²={cv_r2:.3f} is below 0.90. Check colorbar samples, units, and nonlinear/discrete scales.")
    return {"model":"linear_rgb_least_squares","coefficients":coeff,"r_squared":round(in_sample_r2,5),"leave_one_out_r_squared":round(cv_r2,5),"leave_one_out_rmse_in_legend_units":round(cv_rmse,5),"anchors":anchors,"status":"operator_verified_fit_required","warning":"Valid only for this image's exact legend, palette, rendering and units. Do not transfer to other maps or infer EEG values outside the calibrated colorbar."}

def _prf(tp,fp,fn):
    p=tp/(tp+fp) if tp+fp else 0; r=tp/(tp+fn) if tp+fn else 0
    return {"precision":round(p,4),"recall":round(r,4),"f1":round(2*p*r/(p+r),4) if p+r else 0,"tp":tp,"fp":fp,"fn":fn}

def extraction_metrics(pred:dict,gold:dict)->dict:
    def norm(v):
        if isinstance(v,dict): return str(v.get("band",v.get("label",""))).strip().lower()
        return str(v).strip().lower()
    out={}
    for field in ("electrode_labels","frequency_bands","visible_labels"):
        p={norm(x) for x in pred.get(field,[]) if norm(x)}; g={norm(x) for x in gold.get(field,[]) if norm(x)}
        out[field]=_prf(len(p&g),len(p-g),len(g-p))
    for field in ("image_type","legend_and_scale"):
        out[field]={"accuracy":float(str(pred.get(field,"")).strip().lower()==str(gold.get(field,"")).strip().lower())}
    return out

def grouped_benchmark(records:list[dict])->dict:
    if not records: raise ValueError("Benchmark records are empty.")
    groups={}
    for rec in records:
        device=str(rec.get("device") or "unspecified"); groups.setdefault(device,{"vision":[],"ocr":[]})
        gold=rec.get("gold") or {}
        for engine in ("vision","ocr"):
            if isinstance(rec.get(engine),dict): groups[device][engine].append(extraction_metrics(rec[engine],gold))
    summary={}
    for device,engines in groups.items():
        summary[device]={}
        for engine,items in engines.items():
            if not items: summary[device][engine]={"n":0,"status":"no_predictions"}; continue
            fields={}
            for field in ("electrode_labels","frequency_bands","visible_labels"):
                vals=[x[field] for x in items]; tp=sum(v["tp"] for v in vals); fp=sum(v["fp"] for v in vals); fn=sum(v["fn"] for v in vals)
                rng=random.Random(20261216+len(items)+len(field)); samples=[]
                for _ in range(1000):
                    draw=[vals[rng.randrange(len(vals))] for __ in range(len(vals))]
                    dtp=sum(v["tp"] for v in draw); dfp=sum(v["fp"] for v in draw); dfn=sum(v["fn"] for v in draw)
                    p=dtp/(dtp+dfp) if dtp+dfp else 0; r=dtp/(dtp+dfn) if dtp+dfn else 0
                    samples.append(2*p*r/(p+r) if p+r else 0)
                samples.sort(); fields[field]={**_prf(tp,fp,fn),"bootstrap_95_ci_f1":[round(samples[24],4),round(samples[974],4)],"bootstrap_replicates":1000}
            for field in ("image_type","legend_and_scale"):
                vals=[x[field]["accuracy"] for x in items]; rng=random.Random(20261216+len(items)+len(field)); samples=sorted(sum(vals[rng.randrange(len(vals))] for _ in vals)/len(vals) for __ in range(1000)); fields[field]={"accuracy":round(sum(vals)/len(vals),4),"n":len(vals),"bootstrap_95_ci":[round(samples[24],4),round(samples[974],4)]}
            summary[device][engine]={"n":len(items),"metrics":fields}
    return {"records":len(records),"by_device":summary,"warning":"Independent, de-identified gold labels required. Results are dataset/device-specific extraction metrics, not diagnostic performance or clinical validation. Report sampling, annotator agreement, confidence intervals, missingness and device subgroups."}

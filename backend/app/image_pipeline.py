"""Deterministic, image-only qEEG document inspection helpers.

These routines extract visible text and image-layout cues. They do not reconstruct EEG
signals, estimate clinical power, or infer normative deviation from a screenshot.
"""
from __future__ import annotations
import re
from collections import Counter
from io import BytesIO
from typing import Any
from PIL import Image, ImageStat

BANDS = ["Delta", "Theta", "Alpha", "Beta", "Gamma"]
ELECTRODES = {
    "Fp1", "Fp2", "F7", "F3", "Fz", "F4", "F8", "T7", "C3", "Cz", "C4", "T8",
    "P7", "P3", "Pz", "P4", "P8", "O1", "Oz", "O2", "T3", "T4", "T5", "T6", "A1", "A2", "M1", "M2",
    "FC1", "FC2", "FC5", "FC6", "CP1", "CP2", "CP5", "CP6", "PO3", "PO4"
}


def _ocr(image: Image.Image) -> list[dict[str, Any]]:
    try:
        import pytesseract
        from pytesseract import Output
        data = pytesseract.image_to_data(image, output_type=Output.DICT, config="--psm 11")
        rows = []
        for i, raw in enumerate(data.get("text", [])):
            value = str(raw).strip()
            if value and int(data["conf"][i]) >= 15:
                rows.append({"text": value, "confidence": round(int(data["conf"][i]) / 100, 2),
                             "x": int(data["left"][i]), "y": int(data["top"][i]),
                             "width": int(data["width"][i]), "height": int(data["height"][i])})
        return rows
    except Exception:
        return []


def inspect_image(image: Image.Image) -> dict[str, Any]:
    width, height = image.size
    rgb = image.convert("RGB")
    words = _ocr(rgb)
    text = " ".join(x["text"] for x in words)
    compact = re.sub(r"\s+", "", text).lower()
    found_electrodes = sorted({e for e in ELECTRODES if re.search(rf"(?<![A-Za-z0-9]){re.escape(e)}(?![A-Za-z0-9])", text, re.I)})
    electrode_positions = {}
    for token in words:
        value = token["text"].strip()
        match = next((e for e in ELECTRODES if e.lower() == value.lower()), None)
        if match:
            electrode_positions.setdefault(match, []).append({"x": token["x"] + token["width"] / 2,
                "y": token["y"] + token["height"] / 2, "x_norm": (token["x"] + token["width"] / 2) / max(width, 1),
                "y_norm": (token["y"] + token["height"] / 2) / max(height, 1), "confidence": token["confidence"],
                "bbox": {"x": token["x"], "y": token["y"], "width": token["width"], "height": token["height"]}})
    found_bands = [b for b in BANDS if re.search(rf"\b{b}\b", text, re.I)]
    units = sorted(set(re.findall(r"(?i)\b(?:µv|uv|μv|mv|hz|db|z\s*score|z-score|%|ms)\b", text)))
    numeric_ticks = []
    for token in words:
        raw = token["text"].replace(",", ".")
        if re.fullmatch(r"[-+]?\d+(?:\.\d+)?", raw):
            numeric_ticks.append({"value": float(raw), "text": token["text"], "x": token["x"], "y": token["y"],
                "width": token["width"], "height": token["height"], "confidence": token["confidence"]})
    numeric_tokens = [x["text"] for x in words if re.fullmatch(r"[-+]?\d+(?:[.,]\d+)?", x["text"])]

    lower = text.lower()
    if any(k in lower for k in ["coherence", "phase lag", "connectivity", "synchrony"]):
        image_type = "connectivity_map"
    elif any(k in lower for k in ["spectrogram", "power spectral", "psd", "frequency (hz)", "frequency hz"]):
        image_type = "spectral_plot"
    elif any(k in lower for k in ["eeg recording", "waveform", "seconds", "time (s)", "time (sec)"]):
        image_type = "waveform"
    elif any(k in lower for k in ["patient", "impression", "interpretation", "report", "findings"]):
        image_type = "report_page"
    elif found_electrodes or (found_bands and "power" in lower) or any(k in lower for k in ["topography", "topographic", "scalp map", "absolute power", "relative power"]):
        image_type = "scalp_topography"
    else:
        image_type = "unclear"

    # A descriptive palette summary only; no mapping from RGB values to EEG amplitude.
    colors = rgb.resize((min(160, width), min(160, height))).convert("RGB")
    quantized = colors.quantize(colors=6, method=Image.Quantize.MEDIANCUT).convert("RGB")
    palette = [f"#{r:02X}{g:02X}{b:02X}" for (r, g, b), _ in Counter(quantized.getdata()).most_common(6)]

    # OCR tokens at image margins are potential scale labels; this is a cue for review,
    # not proof that a calibrated legend has been parsed.
    margin_words = [w for w in words if w["x"] < width * .18 or w["x"] + w["width"] > width * .82
                    or w["y"] < height * .12 or w["y"] + w["height"] > height * .88]
    legend_text = " ".join(w["text"] for w in margin_words[:40])
    return {
        "image_dimensions": {"width": width, "height": height},
        "ocr": {"available": bool(words), "text": text[:4000], "tokens": words[:160]},
        "image_type_candidate": image_type,
        "frequency_bands_detected": found_bands,
        "electrodes_detected": found_electrodes,
        "electrode_positions": electrode_positions,
        "legend_candidates": {"edge_text": legend_text[:1000], "numeric_tokens": numeric_tokens[:100], "numeric_ticks": numeric_ticks[:100], "units": units,
                              "scale_readability": "candidate_readable_needs_human_validation" if len(numeric_ticks)>=3 and units else "insufficient_evidence",
                              "status": "candidate_only" if (legend_text or numeric_tokens or units) else "not_detected"},
        "dominant_display_colors": palette,
        "extraction_notes": [
            "OCR results are candidates and must be checked against the source image.",
            "Color palette summaries are not calibrated voltage or power measurements.",
            "Electrode labels may be missed or confused by OCR; absence does not mean absent from the recording."
        ]
    }

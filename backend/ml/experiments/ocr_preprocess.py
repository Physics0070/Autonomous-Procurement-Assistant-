"""Phase 5 (Dec 2026): two OCR clean-ups the 28 Nov round did not try, denoising and adaptive thresholding.

Same measure as that round (docs/SCORING_FIX_VERIFICATION.md, "OCR clean-up"): **figure recall**, the share of printed
numbers (quantities, rates, line amounts, subtotal, GST, grand total) found in the OCR text of the benchmark's scans and
photos. No AI calls. Pages are rendered and read the way production does (scanned PDFs at 2x, photos as they are) with
the installed engine. Variants are compared on the tune split; only a variant that beats the current clean-up there
is measured on the locked split.

Usage (from backend/):  python -m ml.experiments.ocr_preprocess
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import cv2
import numpy as np

from app.services.documents.ocr import get_ocr_service, prepare_for_ocr
from ml.extraction_benchmark import DATA, split_of

RESULTS = Path(__file__).resolve().parent / "results" / "ocr_preprocess.json"


def _figures(truth: dict) -> list[float]:
    values = []
    for item in truth.get("items") or []:
        values += [item.get("quantity"), item.get("unit_price"), item.get("amount")]
    tax = truth.get("tax") or {}
    values += [truth.get("subtotal"), tax.get("cgst"), tax.get("sgst"), tax.get("igst"), tax.get("total"),
               truth.get("grand_total")]
    return [float(v) for v in values if isinstance(v, (int, float))]


def _found(value: float, text: str) -> bool:
    forms = {f"{value:.2f}"}
    if value == int(value):
        forms.add(str(int(value)))
    return any(re.search(rf"(?<![\d.]){re.escape(f)}(?![\d])", text) for f in forms)


def _decode(data: bytes):
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)


def _encode(img) -> bytes:
    return cv2.imencode(".png", img)[1].tobytes()


def denoise(data: bytes, photo: bool) -> bytes:
    img = _decode(prepare_for_ocr(data, photo=photo))
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return _encode(cv2.fastNlMeansDenoising(gray, None, h=10, templateWindowSize=7, searchWindowSize=21))


def adaptive_threshold(data: bytes, photo: bool) -> bytes:
    img = _decode(prepare_for_ocr(data, photo=photo))
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return _encode(cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15))


def median_denoise(data: bytes, photo: bool) -> bytes:
    img = _decode(prepare_for_ocr(data, photo=photo))
    return _encode(cv2.medianBlur(img, 3))


VARIANTS = {
    "current (shrink; flatten photos)": lambda data, photo: prepare_for_ocr(data, photo=photo),
    "current + non-local-means denoise": denoise,
    "current + median 3x3": median_denoise,
    "current + adaptive threshold": adaptive_threshold,
}


def _pages(path: Path) -> list[bytes]:
    data = path.read_bytes()
    if data[:4] != b"%PDF":
        return [data]
    import fitz

    pdf = fitz.open(stream=data, filetype="pdf")
    try:
        return [page.get_pixmap(matrix=fitz.Matrix(2, 2)).tobytes("png") for page in pdf]
    finally:
        pdf.close()


def run(split: str, variants: dict) -> dict:
    engine = get_ocr_service().select()
    if engine is None:
        raise SystemExit("no OCR engine installed")
    manifest = [m for m in csv.DictReader(open(DATA / "manifest.csv", encoding="utf-8"))
                if m["format"] in ("pdf_scanned", "photo_jpg") and split_of(m["rfq_id"]) == split]
    totals = {name: {"all": [0, 0], "pdf_scanned": [0, 0], "photo_jpg": [0, 0]} for name in variants}
    for m in manifest:
        truth = json.loads((DATA / "ground_truth" / f"{m['quotation_id']}.json").read_text(encoding="utf-8"))
        figures = _figures(truth)
        pages = _pages(DATA / m["file"])
        photo = m["format"] == "photo_jpg"
        for name, prepare in variants.items():
            text = "\n".join(engine.run(prepare(p, photo)).text for p in pages).replace(",", "")
            hit = sum(_found(v, text) for v in figures)
            for key in ("all", m["format"]):
                totals[name][key][0] += hit
                totals[name][key][1] += len(figures)
    return {"engine": engine.name, "documents": len(manifest),
            "recall": {name: {k: round(h / n, 4) if n else None for k, (h, n) in parts.items()}
                       for name, parts in totals.items()}}


def main() -> int:
    tune = run("tune", VARIANTS)
    current = "current (shrink; flatten photos)"
    best = max(tune["recall"], key=lambda n: (tune["recall"][n]["all"], n == current))
    report = {"tune": tune, "chosen_on_tune": best}
    if best != current:
        report["locked"] = run("locked", {current: VARIANTS[current], best: VARIANTS[best]})
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

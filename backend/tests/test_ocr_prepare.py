"""Image clean-up before OCR (app.services.documents.ocr.prepare_for_ocr). Whether it helps was measured on the
benchmark's photos and scans (docs/SCORING_FIX_VERIFICATION.md, "OCR clean-up"); these tests pin what it does."""
import cv2
import numpy as np

from app.core.config import settings
from app.services.documents import ocr
from app.services.documents.ocr import MAX_OCR_SIDE, prepare_for_ocr


def png(width, height, shade=200):
    img = np.full((height, width, 3), shade, np.uint8)
    cv2.putText(img, "Total 40,179", (20, height // 2), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 0, 0), 3)
    return cv2.imencode(".png", img)[1].tobytes()


def size(data):
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    return img.shape[1], img.shape[0]


def test_a_very_large_image_is_shrunk_keeping_its_proportions():
    out = prepare_for_ocr(png(4800, 3600))
    assert size(out) == (MAX_OCR_SIDE, 1800)


def test_a_normal_scan_is_passed_through_untouched():
    data = png(1200, 1600)
    assert prepare_for_ocr(data) is data


def test_a_photo_has_its_uneven_lighting_flattened():
    # Left half in shadow (80), right half lit (220): after flattening, the paper reads near-white on both sides.
    img = np.full((600, 800, 3), 220, np.uint8)
    img[:, :400] = 80
    out = cv2.imdecode(np.frombuffer(prepare_for_ocr(cv2.imencode(".png", img)[1].tobytes(), photo=True), np.uint8),
                       cv2.IMREAD_GRAYSCALE)
    assert out[300, 100] > 240 and out[300, 700] > 240


def test_unreadable_bytes_are_returned_unchanged():
    assert prepare_for_ocr(b"not an image", photo=True) == b"not an image"


def test_it_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(settings, "OCR_PREPROCESS", False)
    data = png(4800, 3600)
    assert prepare_for_ocr(data, photo=True) is data


def test_the_ocr_service_reads_the_prepared_image(monkeypatch):
    seen = {}

    class Engine:
        name = "fake"

        def is_available(self):
            return True

        def run(self, image_bytes, lang=None):
            seen["size"] = size(image_bytes)
            return ocr.OCRResult(text="ok", engine="fake", available=True)

    service = ocr.OCRService()
    monkeypatch.setattr(service, "select", lambda: Engine())
    service.run(png(4800, 3600), photo=True)
    assert seen["size"] == (MAX_OCR_SIDE, 1800)

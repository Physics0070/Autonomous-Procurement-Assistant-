"""Review flag: a figure that can be computed exactly from what was read is not a reason for review; a figure that
was not read, or does not add up, still is. Written before the change and run against the old code first
(docs/SCORING_FIX_VERIFICATION.md, "Review flag")."""
from app.schemas.extraction import AIExtractionResult
from app.services.procurement.normalizer_service import normalize_quotation
from app.services.procurement.validation import validate_extraction


def extraction(items, **commercials):
    return AIExtractionResult.model_validate({
        "supplier": {"name": "Shree Steel"},
        "quotation": {"reference": "Q-1", "currency": "INR"},
        "items": items,
        "commercials": {"delivery_days": 7, "payment_days": 30, **commercials},
    })


def needs_review(ex):
    """The pipeline's rule: validation requires review, or normalization reports a missing field."""
    return validate_extraction(ex).requires_review or bool(normalize_quotation(ex).missing_fields)


PRICED = {"original_name": "MS plate", "quantity": 100, "unit_price": 72, "total_price": 7200}
NO_TOTAL = {"original_name": "Hex bolt", "quantity": 500, "unit_price": 8.5}          # 500 x 8.5 = 4250, not printed


def codes(ex, severity=None):
    return {i.code for i in validate_extraction(ex).issues if severity is None or i.severity.value == severity}


def test_a_line_with_quantity_and_rate_but_no_printed_total_is_computed_not_flagged():
    ex = extraction([PRICED, NO_TOTAL], subtotal=11450, tax_percentage=18, total_amount=13511)  # 11450 x 1.18
    assert "incomplete_item" not in codes(ex)
    assert "computed_line_total" in codes(ex, "info")
    assert not needs_review(ex)


def test_a_line_with_no_numbers_read_is_still_flagged():
    # The real case behind most flags: OCR glued "100 292" and the model returned no figures for the line.
    ex = extraction([{"original_name": "PVC PIPE-2INCH"}, PRICED], subtotal=7200, tax_percentage=18, total_amount=8496)
    assert "incomplete_item" in codes(ex)
    assert needs_review(ex)


def test_a_line_missing_its_quantity_is_still_flagged():
    ex = extraction([{"original_name": "MS plate", "unit_price": 72, "total_price": 7200}],
                    subtotal=7200, tax_percentage=18, total_amount=8496)
    assert needs_review(ex)


def test_an_unprinted_subtotal_and_total_are_computed_when_every_line_and_gst_are_known():
    # Lines 7200 + 4250 = 11450; GST 18% -> 2061; total 13511. Neither subtotal nor total is printed.
    ex = extraction([PRICED, NO_TOTAL], tax_percentage=18)
    normalized = normalize_quotation(ex)
    assert "pricing.subtotal" not in normalized.missing_fields and "pricing.total_amount" not in normalized.missing_fields
    assert {"pricing.subtotal", "pricing.total_amount"} <= set(normalized.derived_fields)
    assert normalized.pricing.landed_total == 13511.0
    assert "missing_total" in codes(ex, "info")
    assert not needs_review(ex)


def test_an_unprinted_total_without_gst_information_is_still_flagged():
    ex = extraction([PRICED, NO_TOTAL])            # no GST rate or amount anywhere: the total cannot be worked out
    assert needs_review(ex)
    assert "pricing.tax" in normalize_quotation(ex).missing_fields


def test_an_unprinted_subtotal_with_an_unpriced_line_is_still_missing():
    ex = extraction([PRICED, {"original_name": "Hex bolt", "quantity": 500}], tax_percentage=18)
    assert "pricing.subtotal" in normalize_quotation(ex).missing_fields
    assert needs_review(ex)


def test_a_printed_total_that_does_not_add_up_is_still_flagged():
    ex = extraction([PRICED, NO_TOTAL], subtotal=11450, tax_percentage=18, total_amount=15000)
    assert "total_mismatch" in codes(ex)
    assert needs_review(ex)

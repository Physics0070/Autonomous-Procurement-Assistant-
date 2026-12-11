"""RFQ / negotiation drafts, the competitor guardrail, the status machine and .eml export."""
import json
from email import message_from_bytes

import pytest

from app.api.routes.automation import ai_provider
from app.integrations.ai.base import AIResponse
from app.main import app
from app.services.automation.communications import check_negotiation_guardrail
from tests.fakes.llm import ScriptedProvider


def use_llm(*replies):
    provider = ScriptedProvider(responses=list(replies))
    app.dependency_overrides[ai_provider] = lambda: provider
    return provider


async def rfq(api, s, supplier="shree"):
    response = await api.post(f"/api/v1/procurement-requests/{s['request']['id']}/rfqs", headers=s["headers"],
                              json={"supplier_ids": [s[supplier]["id"]]})
    assert response.status_code == 201, response.text
    return response.json()[0]


async def test_template_rfq_lists_every_item(api, sourcing):
    draft = await rfq(api, sourcing)
    assert draft["generated_by"] == "template"
    assert "AI_PROVIDER" in draft["fallback_reason"]
    assert draft["status"] == "draft" and draft["to_email"] == "sales@shreesteel.com"
    assert "MS plate 10mm: 100 kg - IS 2062" in draft["body"]
    assert "Hex bolt M12: 500 pcs" in draft["body"]


async def test_ai_rfq_is_recorded_as_ai(api, sourcing):
    use_llm(json.dumps({"subject": "RFQ - MS plates", "body": "Dear Shree Steel, please quote..."}))
    draft = await rfq(api, sourcing)
    assert (draft["generated_by"], draft["provider"], draft["subject"]) == ("ai", "scripted", "RFQ - MS plates")


async def test_ai_failure_falls_back_to_the_template_with_the_reason(api, sourcing):
    use_llm(AIResponse(ok=False, error="Rate limited (429)."))
    draft = await rfq(api, sourcing)
    assert draft["generated_by"] == "template" and draft["fallback_reason"] == "Rate limited (429)."


def test_guardrail_catches_competitor_names_and_amounts():
    rows = [{"supplier_name": "Shree Steel", "total_cost": 11450.0},
            {"supplier_name": "Apex Metals", "total_cost": 6800.0, "landed_cost": 8824.0}]
    assert check_negotiation_guardrail("Please match 10,000.", "Shree Steel", rows) == []
    assert check_negotiation_guardrail("apex metals is cheaper", "Shree Steel", rows) == ["Names another supplier (Apex Metals)."]
    assert check_negotiation_guardrail("Others quote INR 6,800.00", "Shree Steel", rows) == ["States another supplier's amount (6,800.00)."]


async def test_negotiation_targets_5_percent_below_and_rejects_a_leaky_ai_draft(api, sourcing):
    use_llm(json.dumps({"subject": "Price", "body": "Apex Metals offered INR 6,800. Please match."}))
    response = await api.post(
        f"/api/v1/comparisons/procurement-requests/{sourcing['request']['id']}/negotiations",
        headers=sourcing["headers"], json={"quotation_id": sourcing["q_shree"]["id"]})
    assert response.status_code == 201, response.text
    draft = response.json()
    assert draft["generated_by"] == "template"
    assert draft["target_price"] == pytest.approx(11450 * 0.95)
    assert "Apex" not in draft["body"] and "INR 10,877.50" in draft["body"]
    assert "Names another supplier (Apex Metals)." in draft["guardrail_findings"]


async def test_status_machine(api, sourcing):
    h, draft = sourcing["headers"], await rfq(api, sourcing)
    base = f"/api/v1/communications/{draft['id']}"
    assert (await api.post(f"{base}/mark-sent", headers=h)).status_code == 409
    edited = await api.patch(base, headers=h, json={"subject": "Updated subject"})
    assert edited.json()["subject"] == "Updated subject"
    approved = (await api.post(f"{base}/approve", headers=h)).json()
    assert approved["status"] == "approved" and approved["approved_by"]
    assert (await api.patch(base, headers=h, json={"body": "late edit"})).status_code == 409
    sent = (await api.post(f"{base}/mark-sent", headers=h)).json()
    assert sent["status"] == "sent" and [e["action"] for e in sent["history"]] == ["created", "edited", "approve", "mark_sent"]
    assert (await api.post(f"{base}/cancel", headers=h)).status_code == 409


async def test_eml_export(api, sourcing):
    draft = await rfq(api, sourcing)
    response = await api.get(f"/api/v1/communications/{draft['id']}/eml", headers=sourcing["headers"])
    message = message_from_bytes(response.content)
    assert response.headers["content-type"].startswith("message/rfc822")
    assert message["To"] == "sales@shreesteel.com" and message["X-Unsent"] == "1"
    assert "MS plate 10mm" in message.get_payload(decode=True).decode()


async def test_communications_are_isolated_per_organization(api, sourcing, org_b):
    draft = await rfq(api, sourcing)
    assert (await api.get(f"/api/v1/communications/{draft['id']}", headers=org_b["headers"])).status_code == 404
    assert (await api.get("/api/v1/communications", headers=org_b["headers"])).json() == []
    assert (await api.post(f"/api/v1/communications/{draft['id']}/approve", headers=org_b["headers"])).status_code == 404


def test_negotiation_asks_never_print_zero_or_missing_days():
    """"a longer credit period than 0 days" reads as a mistake to the supplier."""
    from app.services.automation.communications import negotiation_asks

    weak = [{"criterion": "delivery", "score": 0.1}, {"criterion": "payment", "score": 0.1}]
    advance = negotiation_asks({"criteria": weak, "payment_days": 0, "delivery_days": None}, None)
    assert advance == ["faster delivery", "some credit instead of advance payment"]

    with_terms = negotiation_asks({"criteria": weak, "payment_days": 15, "delivery_days": 12}, None)
    assert with_terms == ["faster delivery than 12 days", "a longer credit period than 15 days"]


# --- WhatsApp click-to-chat (personal WhatsApp has no API: the person sends it from their own WhatsApp) ---------


@pytest.mark.parametrize("phone, number", [
    ("98220 41556", "919822041556"),          # bare Indian mobile
    ("098220-41556", "919822041556"),         # trunk prefix
    ("+91 98220 41556", "919822041556"),
    ("91 9822041556", "919822041556"),
    ("0091 98220 41556", "919822041556"),
    ("+44 20 7946 0958", "442079460958"),     # foreign number with its country code
    ("020 2565 1234", None),                  # Indian landline: not on WhatsApp
    ("12345", None),
    ("", None),
    (None, None),
])
def test_whatsapp_number(phone, number):
    from app.services.automation.communications import whatsapp_number
    assert whatsapp_number(phone) == number


def test_whatsapp_link_carries_the_whole_message():
    from urllib.parse import parse_qs, urlparse
    from app.services.automation.communications import whatsapp_link
    link = whatsapp_link({"subject": "RFQ: MS plates & bolts", "body": "Dear Shree Steel,\nplease quote 100 kg."},
                         "+91 98220 41556")
    url = urlparse(link["url"])
    assert (url.scheme, url.netloc, url.path, link["phone"]) == ("https", "wa.me", "/919822041556", "+919822041556")
    assert parse_qs(url.query)["text"] == ["RFQ: MS plates & bolts\n\nDear Shree Steel,\nplease quote 100 kg."]


async def test_whatsapp_link_needs_approval_and_a_mobile_number(api, sourcing):
    h, draft = sourcing["headers"], await rfq(api, sourcing)
    base = f"/api/v1/communications/{draft['id']}"
    assert (await api.get(f"{base}/whatsapp", headers=h)).status_code == 409          # still a draft
    await api.post(f"{base}/approve", headers=h)
    missing = await api.get(f"{base}/whatsapp", headers=h)
    assert missing.status_code == 422 and "mobile number" in missing.text            # supplier has no phone
    shree = sourcing["shree"]
    await api.put(f"/api/v1/suppliers/{shree['id']}", headers=h, json={"phone": "98220 41556"})
    link = (await api.get(f"{base}/whatsapp", headers=h)).json()
    assert link["phone"] == "+919822041556" and link["url"].startswith("https://wa.me/919822041556?text=")
    await api.post(f"{base}/mark-sent", headers=h)
    assert (await api.get(f"{base}/whatsapp", headers=h)).status_code == 200          # can be opened again after sending


async def test_whatsapp_link_is_isolated_per_organization(api, sourcing, org_b):
    draft = await rfq(api, sourcing)
    await api.post(f"/api/v1/communications/{draft['id']}/approve", headers=sourcing["headers"])
    assert (await api.get(f"/api/v1/communications/{draft['id']}/whatsapp", headers=org_b["headers"])).status_code == 404

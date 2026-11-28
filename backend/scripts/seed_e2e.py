"""Seed the browser-test database: one admin, two suppliers, one request and two processed quotations.

Used by the Playwright tests in frontend/e2e (run before their backend starts). It refuses to touch any database
whose name does not end in "_e2e", and drops that database first, so every run starts from the same state.

    MONGODB_DB_NAME=procurement_assistant_e2e python -m scripts.seed_e2e

The sign-in details are test values for this local database only (E2E_EMAIL / E2E_PASSWORD, defaults below).
"""
from __future__ import annotations

import asyncio
import os
import sys

from bson import ObjectId

E2E_EMAIL = os.environ.get("E2E_EMAIL", "buyer@e2e-demo-works.com")
E2E_PASSWORD = os.environ.get("E2E_PASSWORD", "E2e-Test-Passw0rd")


def _quotation(qid, request, supplier, lines, *, delivery_days, payment_days, freight, issues=()):
    subtotal = sum(q * p for _, _, q, p in lines)
    return {
        "_id": qid, "procurement_request_id": ObjectId(request["id"]), "supplier_id": ObjectId(supplier["id"]),
        "supplier_name": supplier["name"], "processing_status": "COMPLETED", "document_type": "pdf_digital",
        "source": {"type": "manual_upload", "original_filename": f"{supplier['name'].lower().replace(' ', '_')}.pdf",
                   "metadata": {"channel": "upload"}},
        "effective_data": {
            "supplier": {"name": supplier["name"], "gst_number": supplier["gst_number"]},
            "items": [{"line_id": lid, "original_name": name, "quantity": q, "unit_price": p, "total_price": q * p,
                       "tax_percentage": 18} for lid, name, q, p in lines],
            "pricing": {"currency": "INR", "subtotal": subtotal, "tax_percentage": 18, "transportation_cost": freight,
                        "landed_total": round(subtotal * 1.18 + freight, 2)},
            "delivery": {"delivery_days": delivery_days},
            "payment_terms": {"payment_days": payment_days, "raw_terms": f"{payment_days} days credit"},
        },
        "match_result": {
            "quotation_id": str(qid), "procurement_request_id": request["id"],
            "matches": [{"request_item_id": item_id, "request_item_name": name, "quotation_line_id": lid,
                         "quotation_item_name": name, "matched": True, "requires_review": False, "score": 1.0,
                         "unit_price": p} for (lid, name, _, p), item_id in zip(lines, _items_for(request, lines))],
            "matched_count": len(lines), "coverage": len(lines) / len(request["items"]),
        },
        "validation": {"issues": list(issues), "requires_review": bool(issues),
                       "warning_count": len(issues), "error_count": 0},
        "user_corrections": [],
    }


def _items_for(request, lines):
    by_name = {item["name"]: item["item_id"] for item in request["items"]}
    return [by_name[name] for _, name, _, _ in lines]


async def main() -> None:
    os.environ.setdefault("MONGODB_DB_NAME", "procurement_assistant_e2e")
    import httpx

    from app.core import database
    from app.core.config import settings
    from app.core.security import create_access_token, hash_password
    from app.main import app
    from app.repositories.quotations import QuotationRepository
    from app.repositories.users import OrganizationRepository, UserRepository

    name = settings.MONGODB_DB_NAME
    if not name.endswith("_e2e"):
        sys.exit(f"Refusing to seed '{name}': the browser-test database name must end in _e2e.")
    db = await database.connect_to_database(db_name=name)
    await db.client.drop_database(name)
    db = await database.connect_to_database(db_name=name)  # recreates the indexes

    org = await OrganizationRepository(db).create("E2E Test Works", "Manufacturing")
    await OrganizationRepository(db).update_profile(org["id"], {"gst_number": "27AABCV1234K1Z5", "address": "Pune"})
    user = await UserRepository(db).create(name="E2E Buyer", email=E2E_EMAIL, hashed_password=hash_password(E2E_PASSWORD),
                                           organization_id=org["id"], role="admin")
    token = create_access_token(str(user["id"]), {"org": org["id"], "role": "admin"})
    h = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://e2e") as api:
        shree = (await api.post("/api/v1/suppliers", headers=h, json={
            "name": "Shree Steel", "email": "sales@shreesteel.example", "gst_number": "27AABCS1429B1ZQ"})).json()
        apex = (await api.post("/api/v1/suppliers", headers=h, json={
            "name": "Apex Metals", "email": "quotes@apexmetals.example", "gst_number": "29ABCDE1234F2Z5"})).json()
        request = (await api.post("/api/v1/procurement-requests", headers=h, json={
            "title": "MS plates for press line",
            "items": [{"name": "MS plate 10mm", "quantity": 100, "unit": "kg"},
                      {"name": "Hex bolt M12", "quantity": 500, "unit": "pcs"}]})).json()
    repo = QuotationRepository(db)
    await repo.create(org["id"], _quotation(ObjectId(), request, shree, [
        ("L1", "MS plate 10mm", 100, 72.0), ("L2", "Hex bolt M12", 500, 8.5)], delivery_days=7, payment_days=30, freight=1500))
    await repo.create(org["id"], _quotation(ObjectId(), request, apex, [("L1", "MS plate 10mm", 100, 68.0)],
                                            delivery_days=30, payment_days=0, freight=800, issues=[{
        "field": "commercials.total_amount", "code": "total_mismatch", "severity": "warning",
        "message": "Total does not reconcile with subtotal + tax + transportation."}]))
    await database.close_database_connection()
    print(f"Seeded {name}: request {request['id']}, sign in as {E2E_EMAIL}")


if __name__ == "__main__":
    asyncio.run(main())

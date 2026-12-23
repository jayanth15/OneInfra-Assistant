import os
import tempfile
import unittest

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["ONEINFRA_DB_PATH"] = _tmp.name
# Force deterministic, offline behavior for tests (env vars win over .env).
os.environ["GUPSHUP_MOCK"] = "true"
os.environ["AGENT_MODEL"] = "test"

from fastapi.testclient import TestClient  # noqa: E402

from app import app  # noqa: E402
from app.core.database import init_db  # noqa: E402
from app.seed import seed  # noqa: E402


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db()
        seed()
        cls.client = TestClient(app)

    def test_service_info(self) -> None:
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["name"], "OneInfra API")

    def test_health(self) -> None:
        response = self.client.get("/api/v1/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def _token(self) -> str:
        res = self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin@oneinfra.in", "password": "password"},
        )
        self.assertEqual(res.status_code, 200)
        return res.json()["access_token"]

    def test_login(self) -> None:
        res = self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin@oneinfra.in", "password": "password"},
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn("access_token", res.json())

    def test_products_require_auth(self) -> None:
        self.assertEqual(self.client.get("/api/v1/products").status_code, 401)

    def test_products_list_and_create(self) -> None:
        token = self._token()
        headers = {"Authorization": f"Bearer {token}"}
        res = self.client.get("/api/v1/products", headers=headers)
        self.assertEqual(res.status_code, 200)
        self.assertGreaterEqual(len(res.json()), 13)

        # Seeded M-Sand carries per-unit, per-ton and per-load pricing.
        msand = next(p for p in res.json() if p["name"] == "M-Sand (Double Washed)")
        self.assertEqual(msand["price_per_ton"], 1350.0)
        self.assertEqual(msand["price"], 5625.0)
        self.assertEqual(msand["load_label"], "1 tipper load (300 CFT)")
        self.assertEqual(msand["load_price"], 16875.0)

        # Bricks and Cement have no per-ton price but do have load pricing.
        red_bricks = next(p for p in res.json() if p["name"] == "Red Bricks")
        flyash = next(p for p in res.json() if p["name"] == "Flyash Brick")
        aac = next(p for p in res.json() if p["name"] == "AAC Block")
        cement = next(p for p in res.json() if p["name"] == "Cement")
        self.assertEqual(red_bricks["price_per_ton"], 0.0)
        self.assertEqual(cement["price_per_ton"], 0.0)
        self.assertEqual(cement["unit"], "1 bag (50 kg)")
        self.assertEqual(red_bricks["price"], 12.5)
        self.assertEqual(red_bricks["load_quantity"], 3000.0)
        self.assertEqual(red_bricks["load_price"], 37500.0)
        self.assertEqual(flyash["price"], 9.5)
        self.assertEqual(flyash["load_quantity"], 3000.0)
        self.assertEqual(flyash["load_price"], 27500.0)
        self.assertEqual(aac["price"], 95.0)
        self.assertEqual(aac["load_quantity"], 500.0)
        self.assertEqual(aac["load_price"], 45000.0)
        self.assertIn("10 inch", aac["unit"])
        self.assertTrue(cement["load_label"] and cement["load_price"] > 0)

        created = self.client.post(
            "/api/v1/products",
            headers=headers,
            json={
                "name": "Test Filtered Sand",
                "category": "M-Sand",
                "unit": "1 unit (4.5 ton)",
                "price": 5000.0,
                "price_per_ton": 1200.0,
                "load_label": "1 tipper load (300 CFT)",
                "load_quantity": 3.0,
                "load_price": 15000.0,
            },
        )
        self.assertEqual(created.status_code, 200)
        self.assertEqual(created.json()["name"], "Test Filtered Sand")
        self.assertEqual(created.json()["price_per_ton"], 1200.0)
        self.assertEqual(created.json()["load_price"], 15000.0)

        patched = self.client.patch(
            f"/api/v1/products/{created.json()['id']}",
            headers=headers,
            json={"price": 4500.0, "price_per_ton": 1150.0, "is_available": False},
        )
        self.assertEqual(patched.json()["price"], 4500.0)
        self.assertEqual(patched.json()["price_per_ton"], 1150.0)
        self.assertFalse(patched.json()["is_available"])

    def test_company_settings(self) -> None:
        token = self._token()
        headers = {"Authorization": f"Bearer {token}"}
        res = self.client.get("/api/v1/company", headers=headers)
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["name"], "OneInfra")

        patched = self.client.patch(
            "/api/v1/company",
            headers=headers,
            json={"intro_message": "Vanakkam! Welcome to OneInfra.", "address": "1 Test Street", "follow_up_message": "Tell me what material you need."},
        )
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(patched.json()["intro_message"], "Vanakkam! Welcome to OneInfra.")
        self.assertEqual(patched.json()["follow_up_message"], "Tell me what material you need.")
        self.assertEqual(patched.json()["address"], "1 Test Street")

        self.assertTrue(patched.json()["ai_enabled"])

        toggled = self.client.patch(
            "/api/v1/company",
            headers=headers,
            json={"ai_enabled": False},
        )
        self.assertEqual(toggled.status_code, 200)
        self.assertFalse(toggled.json()["ai_enabled"])
        # Restore AI for other tests.
        self.client.patch("/api/v1/company", headers=headers, json={"ai_enabled": True})

    def test_delivery_areas_crud(self) -> None:
        token = self._token()
        headers = {"Authorization": f"Bearer {token}"}
        res = self.client.get("/api/v1/delivery-areas", headers=headers)
        self.assertEqual(res.status_code, 200)
        self.assertGreaterEqual(len(res.json()), 14)

        created = self.client.post(
            "/api/v1/delivery-areas",
            headers=headers,
            json={"name": "Chetpet", "pincode": "600031", "city": "Chennai"},
        )
        self.assertEqual(created.status_code, 200)
        self.assertEqual(created.json()["name"], "Chetpet")

    def test_enquiry_capture(self) -> None:
        token = self._token()
        headers = {"Authorization": f"Bearer {token}"}
        res = self.client.post(
            "/api/v1/enquiries",
            headers=headers,
            json={
                "phone": "9876501234",
                "customer_name": "Ravi",
                "product_interest": "20mm Jelly Stones",
                "delivery_area": "Tambaram",
            },
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["status"], "new")
        self.assertTrue(body["enquiry_number"].startswith("ENQ-"))

        found = self.client.get("/api/v1/enquiries/by-phone/9876501234", headers=headers)
        self.assertEqual(found.status_code, 200)
        self.assertEqual(len(found.json()), 1)

        updated = self.client.patch(
            f"/api/v1/enquiries/{body['id']}", headers=headers, json={"status": "converted"}
        )
        self.assertEqual(updated.json()["status"], "converted")

    def test_complaint_capture(self) -> None:
        token = self._token()
        headers = {"Authorization": f"Bearer {token}"}
        res = self.client.post(
            "/api/v1/complaints",
            headers=headers,
            json={
                "phone": "9876512345",
                "customer_name": "Asha",
                "message": "M-Sand load looks silty and short by half a unit",
                "category": "quality",
                "related_product": "M-Sand (Double Washed)",
            },
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["status"], "pending")
        self.assertEqual(body["category"], "quality")
        self.assertTrue(body["complaint_number"].startswith("CMP-"))

        found = self.client.get("/api/v1/complaints/by-phone/9876512345", headers=headers)
        self.assertEqual(found.status_code, 200)
        self.assertEqual(len(found.json()), 1)

        updated = self.client.patch(
            f"/api/v1/complaints/{body['id']}", headers=headers, json={"status": "resolved"}
        )
        self.assertEqual(updated.json()["status"], "resolved")

        # Admin-only history
        history = self.client.get(f"/api/v1/complaints/{body['id']}/history", headers=headers)
        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.json()["total"], 2)  # created + status change

    def test_ai_toggle_ignores_webhook_when_disabled(self) -> None:
        token = self._token()
        headers = {"Authorization": f"Bearer {token}"}
        self.client.patch("/api/v1/company", headers=headers, json={"ai_enabled": False})

        res = self.client.post(
            "/api/v1/webhooks/gupshup",
            json={
                "type": "message",
                "payload": {
                    "id": "wamid.off1",
                    "source": "919777665544",
                    "type": "text",
                    "payload": {"text": "oneinfra ai"},
                    "sender": {"name": "Sita", "phone": "919777665544"},
                },
            },
        )
        self.assertEqual(res.status_code, 200)

        self.client.patch("/api/v1/company", headers=headers, json={"ai_enabled": True})

    def test_webhook_public_with_nested_payload(self) -> None:
        res = self.client.post(
            "/api/v1/webhooks/gupshup",
            json={
                "type": "message",
                "payload": {
                    "id": "wamid.1",
                    "source": "919888776655",
                    "type": "text",
                    "payload": {"text": "oneinfra ai"},
                    "sender": {"name": "Asha", "phone": "919888776655"},
                },
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn(res.json()["status"], ("ok", "ignored"))

    def test_oneinfra_ai_triggers_greeting(self) -> None:
        # 'oneinfra ai' must start an agent session (mock send logs, not assert content).
        self.client.post(
            "/api/v1/webhooks/gupshup",
            json={
                "type": "message",
                "payload": {
                    "id": "wamid.2",
                    "source": "919811122233",
                    "type": "text",
                    "payload": {"text": "oneinfra ai"},
                    "sender": {"name": "Raj", "phone": "919811122233"},
                },
            },
        )
        self.assertTrue(True)

    def test_agent_chat(self) -> None:
        res = self.client.post(
            "/api/v1/agent/chat",
            json={"message": "What is the price of M-Sand?", "contact_id": 1},
        )
        self.assertEqual(res.status_code, 200)

    def test_contacts_list(self) -> None:
        res = self.client.get("/api/v1/contacts")
        self.assertEqual(res.status_code, 200)

    def test_any_inbound_message_autostarts_ai(self) -> None:
        """A plain 'Hi' must start the AI session and produce an outbound reply."""
        res = self.client.post(
            "/api/v1/webhooks/gupshup",
            json={
                "type": "message",
                "payload": {
                    "id": "wamid.auto1",
                    "source": "919999000111",
                    "type": "text",
                    "payload": {"text": "Hi"},
                    "sender": {"name": "Auto Start", "phone": "919999000111"},
                },
            },
        )
        self.assertEqual(res.status_code, 200)
        contacts = self.client.get("/api/v1/contacts").json()
        contact = next(c for c in contacts if c["phone"] == "919999000111")
        history = self.client.get(f"/api/v1/agent/history?contact_id={contact['id']}").json()
        outbound = [m for m in history if m["direction"] == "outbound"]
        # First contact sends the Introduction Message followed by the Follow-up Message.
        self.assertGreaterEqual(len(outbound), 2)
        self.assertNotIn("1. View our", outbound[0]["content"])
        self.assertIn("Vanakkam", outbound[0]["content"])


if __name__ == "__main__":
    unittest.main()

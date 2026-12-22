import asyncio
import os
import tempfile
import unittest

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["ONEINFRA_DB_PATH"] = _tmp.name
os.environ["GUPSHUP_MOCK"] = "true"
os.environ["AGENT_MODEL"] = "test"

from fastapi.testclient import TestClient  # noqa: E402

from app import app  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.database import init_db  # noqa: E402
from app.mcp_server import mcp_server  # noqa: E402
from app.seed import seed  # noqa: E402


def call_tool(name: str, args: dict | None = None):
    _, structured = asyncio.run(mcp_server.call_tool(name, args or {}))
    # FastMCP wraps non-object return values (e.g. list) under {"result": ...}.
    if isinstance(structured, dict) and list(structured.keys()) == ["result"]:
        return structured["result"]
    return structured


class McpToolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db()
        seed()

    def test_dashboard_and_company_tools(self) -> None:
        summary = call_tool("get_dashboard_summary")
        self.assertGreaterEqual(summary["products_total"], 11)
        self.assertGreaterEqual(summary["delivery_areas_total"], 202)

        company = call_tool("get_company_info")
        self.assertEqual(company["name"], "OneInfra")
        self.assertIn("Vanakkam", company["intro_message"])

        updated = call_tool(
            "update_company_info",
            {"follow_up_message": "Share the material and delivery area."},
        )
        self.assertEqual(updated["follow_up_message"], "Share the material and delivery area.")

    def test_product_tools(self) -> None:
        products = call_tool("list_products")
        self.assertGreaterEqual(len(products), 11)

        cement = call_tool("get_product", {"name": "Cement"})
        self.assertEqual(cement["price"], 420.0)
        self.assertEqual(cement["price_per_ton"], 0.0)

        updated = call_tool(
            "update_product",
            {
                "product_id": cement["id"],
                "price": 430.0,
                "load_price": 86000.0,
                "load_label": "1 truck load (200 bags)",
            },
        )
        self.assertEqual(updated["price"], 430.0)
        self.assertEqual(updated["load_price"], 86000.0)

        created = call_tool(
            "create_product",
            {
                "name": "MCP Test Material",
                "category": "Aggregate",
                "unit": "1 unit (4.5 ton)",
                "price": 1000.0,
                "price_per_ton": 250.0,
                "load_label": "1 tipper load",
                "load_quantity": 3.0,
                "load_price": 3000.0,
            },
        )
        self.assertEqual(created["name"], "MCP Test Material")

        deleted = call_tool("delete_product", {"product_id": created["id"]})
        self.assertTrue(deleted["ok"])

    def test_delivery_area_tools(self) -> None:
        listed = call_tool("list_delivery_areas", {"pincode": "600045"})
        self.assertGreaterEqual(listed["count"], 1)
        self.assertTrue(any(a["name"] == "Tambaram" for a in listed["items"]))

        added = call_tool(
            "add_delivery_area",
            {"name": "MCP Test Area", "pincode": "600999", "city": "Chennai"},
        )
        self.assertEqual(added["name"], "MCP Test Area")

        updated = call_tool(
            "update_delivery_area",
            {"area_id": added["id"], "is_active": False},
        )
        self.assertFalse(updated["is_active"])

        deleted = call_tool("delete_delivery_area", {"area_id": added["id"]})
        self.assertTrue(deleted["ok"])

    def test_enquiry_and_complaint_tools(self) -> None:
        enquiry = call_tool(
            "create_enquiry",
            {
                "phone": "9876509999",
                "customer_name": "MCP Customer",
                "product_interest": "M-Sand (Double Washed)",
                "delivery_area": "Tambaram",
            },
        )
        self.assertTrue(enquiry["enquiry_number"].startswith("ENQ-"))

        updated_enquiry = call_tool(
            "update_enquiry",
            {"enquiry_id": enquiry["id"], "status": "contacted"},
        )
        self.assertEqual(updated_enquiry["status"], "contacted")

        complaint = call_tool(
            "create_complaint",
            {
                "phone": "9876508888",
                "customer_name": "MCP Customer",
                "message": "Load was short",
                "category": "quantity",
                "related_product": "M-Sand (Double Washed)",
            },
        )
        self.assertTrue(complaint["complaint_number"].startswith("CMP-"))

        updated_complaint = call_tool(
            "update_complaint",
            {"complaint_id": complaint["id"], "status": "resolved"},
        )
        self.assertEqual(updated_complaint["status"], "resolved")


class McpHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db()
        seed()

    def test_mcp_endpoint_requires_token_when_configured(self) -> None:
        original = settings.mcp_api_token
        settings.mcp_api_token = "test-mcp-token"
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "1.0"},
            },
        }
        headers = {"Accept": "application/json, text/event-stream"}
        try:
            with TestClient(app) as client:
                unauth = client.post("/mcp", json=payload, headers=headers)
                self.assertEqual(unauth.status_code, 401)

                ok = client.post(
                    "/mcp",
                    json=payload,
                    headers={**headers, "Authorization": "Bearer test-mcp-token"},
                )
                self.assertEqual(ok.status_code, 200)
                self.assertIn("oneinfra-assistant", ok.text)
        finally:
            settings.mcp_api_token = original


if __name__ == "__main__":
    unittest.main()

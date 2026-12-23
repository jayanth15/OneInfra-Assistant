# OneInfra Assistant — Construction Materials WhatsApp CRM

An AI-powered WhatsApp platform for **OneInfra**, a Chennai supplier of double-washed **M-Sand, P-Sand, crusher dust, blue-metal aggregates (12mm / 20mm / 25mm / 40mm) and WMM**. Customers message OneInfra's WhatsApp number to browse materials, check per-unit and per-ton prices, verify Chennai delivery coverage, and submit quote enquiries or complaints. Staff manage the catalogue, delivery areas, enquiries, complaints, and chats from a web dashboard.

## Stack

| Layer     | Tech                                                                  |
| --------- | --------------------------------------------------------------------- |
| Frontend  | TanStack Start (Vite + React Router), Tailwind CSS 4, shadcn/ui, HugeIcons |
| Backend   | FastAPI, SQLModel (SQLite), Pydantic AI v2, JWT, Argon2               |
| Auth      | Email/password login, platform admin seeding                          |
| WhatsApp  | Gupshup (webhook + client) & Meta WhatsApp Cloud API, mock mode toggle |

## Quick Start

**Backend:**

```bash
cd backend
uv venv
uv pip install -r requirements.txt
uv run python -m app.seed
uv run python -m app
```

**Frontend:**

```bash
cd frontend
npm install
npm run dev
```

Login: `admin@oneinfra.in` / `password`

## WhatsApp flow

Any inbound WhatsApp message auto-starts the assistant (no trigger word needed). On first contact it sends two configurable messages from **Settings**: the **Introduction Message** and the **Follow-up Message**. Send `stop ai` to hand back to a human; any message afterwards restarts the AI. You can also send `oneinfra ai <question>` to start a fresh session with a prompt. The assistant (Pydantic AI) uses tools to serve real data from the database:

- `list_materials` — available materials with per-unit and per-ton prices
- `get_product_price` — price and details for a named material (e.g. "M-Sand", "20mm jelly", "WMM")
- `check_delivery_area` — does OneInfra deliver to a given Chennai area/pincode
- `list_delivery_area_names` — full Chennai delivery coverage list
- `create_enquiry_tool` — capture a customer quote enquiry (sends a WhatsApp confirmation)
- `find_enquiries_by_phone` — past enquiries
- `capture_complaint` — record a delivery / quality / quantity / billing complaint
- `find_complaints_by_phone` — past complaints
- `request_operator_handoff` — switch to a human agent

Seed data (from OneInfra's current price list):

- **13 materials** — M-Sand (Double Washed), P-Sand, Crusher Dust, 12mm Chips, 20mm Jelly Stones, 20mm Blue Metal (Grade A), 25mm Aggregate, 40mm Gravel (HBG), WMM, Red Bricks, Flyash Brick, AAC Block and Cement — with per-unit pricing, optional `price_per_ton` for ton-based materials, and per-load details (`load_label`, `load_quantity`, `load_price`) for every product. Bricks are sold per brick, AAC Block per 10-inch block and Cement per 50 kg bag (no per-ton price).
- **202 Chennai delivery areas** — all major Chennai localities, suburbs and OMR / ECR / GST Road areas with pincodes (sourced from India Post PIN code listings and Chennai neighbourhood lists), including Tambaram, Velachery, Porur, Medavakkam, Guduvanchery, OMR, Sholinganallur, ECR, Ambattur, Avadi, Anna Nagar, Poonamallee, Madipakkam and Perambur.

Prices exclude transport; transport is quoted separately by delivery area (the assistant is instructed never to invent transport charges).

## Pages

- `/login` — authentication
- `/dashboard` — products, delivery areas, and enquiries summary with AI on/off toggle
- `/products` — manage the materials catalogue + per-unit and per-ton prices
- `/delivery-areas` — manage Chennai delivery coverage
- `/enquiries` — CRM enquiries (new / contacted / converted / closed) with audit history
- `/complaints` — customer complaints (pending / in_progress / resolved / closed) with audit history
- `/chat` — WhatsApp-style chat with contacts, manual send, and flag-as-complaint/enquiry
- `/users` — staff / admin / manager accounts
- `/settings` — company profile, introduction & follow-up messages, and WhatsApp messaging status

## Configuration

Set the following in `backend/.env` (see `.env.example`):

- `GUPSHUP_API_KEY`, `GUPSHUP_APP_NAME`, `GUPSHUP_SOURCE_NUMBER`
- `GUPSHUP_MOCK=true` to test without sending real messages
- `WHATSAPP_PROVIDER=cloud` + `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN` to use Meta WhatsApp Cloud API instead
- `AGENT_MODEL=test` for the deterministic test model, or an OpenRouter model for real replies
- `PROD_DB=true` + `DATABASE_URL` for Postgres (defaults to local SQLite in `backend/data/oneinfra.db`)
- `MCP_API_TOKEN` — Bearer token protecting the `/mcp` endpoint in production (leave blank locally to disable auth)

## MCP server

The backend includes a Model Context Protocol server (Streamable HTTP + stdio) for managing production data from an MCP client/chat:

- **HTTP endpoint:** `https://csb.onecorestack.com/mcp` (local: `http://localhost:8000/mcp`)
- **Auth:** set `MCP_API_TOKEN` in `backend/.env` / Dokploy env, then send `Authorization: Bearer <MCP_API_TOKEN>` (or `X-API-Key`)
- **Stdio:** `python -m app.mcp_server` from `backend/`
- **Info endpoint:** `GET /api/v1/mcp/info` (requires staff login)

Example MCP client config:

```json
{
  "mcpServers": {
    "oneinfra-assistant": {
      "url": "https://csb.onecorestack.com/mcp",
      "headers": {
        "Authorization": "Bearer <MCP_API_TOKEN>"
      }
    }
  }
}
```

Tools (21): `get_dashboard_summary`, `get_company_info`, `update_company_info`, `list_products`, `get_product`, `create_product`, `update_product`, `delete_product`, `list_delivery_areas`, `add_delivery_area`, `update_delivery_area`, `delete_delivery_area`, `list_enquiries`, `create_enquiry`, `update_enquiry`, `list_complaints`, `create_complaint`, `update_complaint`, `list_contacts`, `get_chat_history`, `send_whatsapp_message`.

Writes go directly to the production database; `send_whatsapp_message` sends via the live Gupshup sender and saves the message to chat history.

## Tests

```bash
cd backend
uv run python -m unittest discover -s tests -v
```

```bash
cd frontend
npm run typecheck
npm run lint
npm run build
```

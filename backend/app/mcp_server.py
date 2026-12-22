"""OneInfra Assistant MCP server (Streamable HTTP at /mcp + stdio).

Connect Claude Desktop / Cursor / OpenCode / ChatGPT connectors to the live
production backend to inspect and update products, delivery areas, company
settings, enquiries, complaints, and conversations.

Run over stdio locally:
    python -m app.mcp_server

HTTP endpoint (mounted in FastAPI): /mcp
    Authorization: Bearer <MCP_API_TOKEN>
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from sqlmodel import Session, desc, select

from app.core.config import settings
from app.core.database import engine, init_db
from app.core.normalize import normalize_phone
from app.models.company import Company
from app.models.complaint import Complaint
from app.models.contact import Contact
from app.models.conversation import Conversation, Message
from app.models.delivery import DeliveryArea
from app.models.enquiry import Enquiry
from app.models.product import Product
from app.models.user import User
from app.services.complaint_service import (
    create_complaint as create_complaint_record,
    log_complaint_change,
)
from app.services.conversation_service import (
    add_message,
    ensure_conversation,
    get_conversation_for_contact,
    list_messages,
)
from app.services.enquiry_service import create_enquiry as create_enquiry_record, log_enquiry_change
from app.messaging.sender import whatsapp_sender

logger = logging.getLogger(__name__)

MCP_TOOL_NAMES = [
    "get_dashboard_summary",
    "get_company_info",
    "update_company_info",
    "list_products",
    "get_product",
    "create_product",
    "update_product",
    "delete_product",
    "list_delivery_areas",
    "add_delivery_area",
    "update_delivery_area",
    "delete_delivery_area",
    "list_enquiries",
    "create_enquiry",
    "update_enquiry",
    "list_complaints",
    "create_complaint",
    "update_complaint",
    "list_contacts",
    "get_chat_history",
    "send_whatsapp_message",
]

mcp_server = FastMCP(
    name="oneinfra-assistant",
    instructions=(
        "Manage the live OneInfra WhatsApp CRM. Use read tools first, then make targeted "
        "updates. Products support unit price, optional per-ton price, and load details "
        "(load_label, load_quantity, load_price). Bricks and Cement have no per-ton price. "
        "Delivery areas cover Chennai localities with pincodes. Enquiries use statuses "
        "new/contacted/converted/closed; complaints use pending/in_progress/resolved/closed. "
        "All changes write directly to the production database."
    ),
    streamable_http_path="/mcp",
    stateless_http=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


def _iso(value: Any) -> Any:
    return value.isoformat() if hasattr(value, "isoformat") else value


def _company_dict(company: Company) -> dict[str, Any]:
    return {
        "id": str(company.id),
        "name": company.name,
        "address": company.address,
        "phone": company.phone,
        "whatsapp_number": company.whatsapp_number,
        "intro_message": company.intro_message,
        "follow_up_message": company.follow_up_message,
        "ai_enabled": company.ai_enabled,
    }


def _get_or_create_company(session: Session) -> Company:
    company = session.exec(select(Company)).first()
    if not company:
        company = Company(name="OneInfra")
        session.add(company)
        session.commit()
        session.refresh(company)
    return company


def _product_dict(product: Product) -> dict[str, Any]:
    return {
        "id": product.id,
        "name": product.name,
        "category": product.category,
        "unit": product.unit,
        "price": product.price,
        "price_per_ton": product.price_per_ton,
        "load_label": product.load_label,
        "load_quantity": product.load_quantity,
        "load_price": product.load_price,
        "description": product.description,
        "is_available": product.is_available,
        "created_at": _iso(product.created_at),
        "updated_at": _iso(product.updated_at),
    }


def _area_dict(area: DeliveryArea) -> dict[str, Any]:
    return {
        "id": area.id,
        "name": area.name,
        "pincode": area.pincode,
        "city": area.city,
        "is_active": area.is_active,
        "created_at": _iso(area.created_at),
    }


def _enquiry_dict(enquiry: Enquiry) -> dict[str, Any]:
    return {
        "id": enquiry.id,
        "enquiry_number": enquiry.enquiry_number,
        "customer_name": enquiry.customer_name,
        "phone": enquiry.phone,
        "message": enquiry.message,
        "product_interest": enquiry.product_interest,
        "delivery_area": enquiry.delivery_area,
        "status": enquiry.status,
        "source": enquiry.source,
        "created_at": _iso(enquiry.created_at),
        "updated_at": _iso(enquiry.updated_at),
    }


def _complaint_dict(complaint: Complaint) -> dict[str, Any]:
    return {
        "id": complaint.id,
        "complaint_number": complaint.complaint_number,
        "customer_name": complaint.customer_name,
        "phone": complaint.phone,
        "message": complaint.message,
        "category": complaint.category,
        "related_product": complaint.related_product,
        "status": complaint.status,
        "source": complaint.source,
        "created_at": _iso(complaint.created_at),
        "updated_at": _iso(complaint.updated_at),
    }


# ---------------------------------------------------------------------------
# Dashboard / company
# ---------------------------------------------------------------------------


@mcp_server.tool()
def get_dashboard_summary() -> dict[str, Any]:
    """Get a quick overview: product, delivery area, enquiry, complaint, and contact counts."""
    with Session(engine) as session:
        products = session.exec(select(Product)).all()
        areas = session.exec(select(DeliveryArea)).all()
        enquiries = session.exec(select(Enquiry)).all()
        complaints = session.exec(select(Complaint)).all()
        contacts = session.exec(select(Contact)).all()
        company = _get_or_create_company(session)
        return {
            "company": company.name,
            "ai_enabled": company.ai_enabled,
            "products_total": len(products),
            "products_available": sum(1 for p in products if p.is_available),
            "delivery_areas_total": len(areas),
            "delivery_areas_active": sum(1 for a in areas if a.is_active),
            "enquiries_total": len(enquiries),
            "enquiries_new": sum(1 for e in enquiries if e.status == "new"),
            "complaints_total": len(complaints),
            "complaints_open": sum(1 for c in complaints if c.status in ("pending", "in_progress")),
            "contacts_total": len(contacts),
        }


@mcp_server.tool()
def get_company_info() -> dict[str, Any]:
    """Get OneInfra company profile, WhatsApp intro/follow-up messages, and AI enabled flag."""
    with Session(engine) as session:
        return _company_dict(_get_or_create_company(session))


@mcp_server.tool()
def update_company_info(
    name: str | None = None,
    address: str | None = None,
    phone: str | None = None,
    whatsapp_number: str | None = None,
    intro_message: str | None = None,
    follow_up_message: str | None = None,
    ai_enabled: bool | None = None,
) -> dict[str, Any]:
    """Update company profile, WhatsApp intro/follow-up messages, or toggle the AI assistant."""
    with Session(engine) as session:
        company = _get_or_create_company(session)
        updates = {
            "name": name,
            "address": address,
            "phone": phone,
            "whatsapp_number": whatsapp_number,
            "intro_message": intro_message,
            "follow_up_message": follow_up_message,
            "ai_enabled": ai_enabled,
        }
        for field, value in updates.items():
            if value is not None:
                setattr(company, field, value)
        session.add(company)
        session.commit()
        session.refresh(company)
        return _company_dict(company)


# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------


@mcp_server.tool()
def list_products(search: str = "", available_only: bool = False) -> list[dict[str, Any]]:
    """List products with prices and load details. Optionally filter by name/category or availability."""
    with Session(engine) as session:
        query = select(Product).order_by(desc(Product.created_at))
        if available_only:
            query = query.where(Product.is_available == True)  # noqa: E712
        products = list(session.exec(query).all())
        if search.strip():
            needle = search.strip().lower()
            products = [
                p for p in products
                if needle in p.name.lower() or needle in (p.category or "").lower()
            ]
        return [_product_dict(p) for p in products]


@mcp_server.tool()
def get_product(product_id: int | None = None, name: str | None = None) -> dict[str, Any]:
    """Get a single product by id or name (partial name matching supported, e.g. 'M-Sand')."""
    if product_id is None and not (name and name.strip()):
        raise ValueError("Provide either product_id or name")
    with Session(engine) as session:
        product: Product | None = None
        if product_id is not None:
            product = session.get(Product, product_id)
        else:
            needle = name.strip().lower()  # type: ignore[union-attr]
            products = session.exec(select(Product)).all()
            product = next((p for p in products if p.name.lower() == needle), None)
            if product is None:
                product = next((p for p in products if needle in p.name.lower()), None)
        if product is None:
            raise ValueError("Product not found")
        return _product_dict(product)


@mcp_server.tool()
def create_product(
    name: str,
    category: str = "",
    unit: str = "",
    price: float = 0.0,
    price_per_ton: float = 0.0,
    load_label: str = "",
    load_quantity: float = 0.0,
    load_price: float = 0.0,
    description: str = "",
    is_available: bool = True,
) -> dict[str, Any]:
    """Create a new product. Use price_per_ton=0 for Bricks/Cement; set load_label/quantity/price for load pricing."""
    if not name.strip():
        raise ValueError("Product name is required")
    if price < 0 or price_per_ton < 0 or load_quantity < 0 or load_price < 0:
        raise ValueError("Prices and quantities cannot be negative")
    with Session(engine) as session:
        existing = session.exec(select(Product).where(Product.name == name.strip())).first()
        if existing:
            raise ValueError(f"Product '{name.strip()}' already exists (id={existing.id})")
        product = Product(
            name=name.strip(),
            category=category,
            unit=unit,
            price=price,
            price_per_ton=price_per_ton,
            load_label=load_label,
            load_quantity=load_quantity,
            load_price=load_price,
            description=description,
            is_available=is_available,
        )
        session.add(product)
        session.commit()
        session.refresh(product)
        return _product_dict(product)


@mcp_server.tool()
def update_product(
    product_id: int,
    name: str | None = None,
    category: str | None = None,
    unit: str | None = None,
    price: float | None = None,
    price_per_ton: float | None = None,
    load_label: str | None = None,
    load_quantity: float | None = None,
    load_price: float | None = None,
    description: str | None = None,
    is_available: bool | None = None,
) -> dict[str, Any]:
    """Update fields of a product by id. Only provided fields are changed."""
    with Session(engine) as session:
        product = session.get(Product, product_id)
        if not product:
            raise ValueError(f"Product id={product_id} not found")
        updates = {
            "name": name,
            "category": category,
            "unit": unit,
            "price": price,
            "price_per_ton": price_per_ton,
            "load_label": load_label,
            "load_quantity": load_quantity,
            "load_price": load_price,
            "description": description,
            "is_available": is_available,
        }
        for field, value in updates.items():
            if value is not None:
                if field in ("price", "price_per_ton", "load_quantity", "load_price") and value < 0:
                    raise ValueError(f"{field} cannot be negative")
                setattr(product, field, value)
        product.updated_at = datetime.now(timezone.utc)
        session.add(product)
        session.commit()
        session.refresh(product)
        return _product_dict(product)


@mcp_server.tool()
def delete_product(product_id: int) -> dict[str, Any]:
    """Delete a product by id."""
    with Session(engine) as session:
        product = session.get(Product, product_id)
        if not product:
            raise ValueError(f"Product id={product_id} not found")
        name = product.name
        session.delete(product)
        session.commit()
        return {"ok": True, "deleted_id": product_id, "name": name}


# ---------------------------------------------------------------------------
# Delivery areas
# ---------------------------------------------------------------------------


@mcp_server.tool()
def list_delivery_areas(
    search: str = "",
    pincode: str = "",
    is_active: bool | None = None,
    limit: int = 500,
) -> dict[str, Any]:
    """List Chennai delivery areas, optionally filtered by name/pincode/active status."""
    with Session(engine) as session:
        query = select(DeliveryArea).order_by(DeliveryArea.name)
        if is_active is not None:
            query = query.where(DeliveryArea.is_active == is_active)
        areas = list(session.exec(query).all())
        if pincode.strip():
            areas = [a for a in areas if a.pincode == pincode.strip()]
        if search.strip():
            needle = search.strip().lower()
            areas = [
                a for a in areas
                if needle in a.name.lower() or needle in a.pincode or needle in (a.city or "").lower()
            ]
        total = len(areas)
        items = [_area_dict(a) for a in areas[: max(1, limit)]]
        return {"count": total, "returned": len(items), "items": items}


@mcp_server.tool()
def add_delivery_area(
    name: str,
    pincode: str = "",
    city: str = "Chennai",
    is_active: bool = True,
) -> dict[str, Any]:
    """Add a new delivery area (e.g. 'Porur', pincode '600116')."""
    if not name.strip():
        raise ValueError("Area name is required")
    with Session(engine) as session:
        existing = session.exec(
            select(DeliveryArea).where(
                DeliveryArea.name == name.strip(), DeliveryArea.city == city
            )
        ).first()
        if existing:
            raise ValueError(
                f"Delivery area '{name.strip()}' already exists (id={existing.id}, pincode={existing.pincode})"
            )
        area = DeliveryArea(
            name=name.strip(), pincode=pincode.strip(), city=city, is_active=is_active
        )
        session.add(area)
        session.commit()
        session.refresh(area)
        return _area_dict(area)


@mcp_server.tool()
def update_delivery_area(
    area_id: int,
    name: str | None = None,
    pincode: str | None = None,
    city: str | None = None,
    is_active: bool | None = None,
) -> dict[str, Any]:
    """Update an existing delivery area by id."""
    with Session(engine) as session:
        area = session.get(DeliveryArea, area_id)
        if not area:
            raise ValueError(f"Delivery area id={area_id} not found")
        updates = {"name": name, "pincode": pincode, "city": city, "is_active": is_active}
        for field, value in updates.items():
            if value is not None:
                setattr(area, field, value)
        session.add(area)
        session.commit()
        session.refresh(area)
        return _area_dict(area)


@mcp_server.tool()
def delete_delivery_area(area_id: int) -> dict[str, Any]:
    """Delete a delivery area by id."""
    with Session(engine) as session:
        area = session.get(DeliveryArea, area_id)
        if not area:
            raise ValueError(f"Delivery area id={area_id} not found")
        name = area.name
        session.delete(area)
        session.commit()
        return {"ok": True, "deleted_id": area_id, "name": name}


# ---------------------------------------------------------------------------
# Enquiries
# ---------------------------------------------------------------------------

ENQUIRY_STATUSES = ("new", "contacted", "converted", "closed")


@mcp_server.tool()
def list_enquiries(
    status: str = "",
    phone: str = "",
    limit: int = 100,
) -> dict[str, Any]:
    """List customer enquiries, optionally filtered by status or phone."""
    with Session(engine) as session:
        query = select(Enquiry).order_by(desc(Enquiry.created_at))
        if status.strip():
            query = query.where(Enquiry.status == status.strip())
        if phone.strip():
            query = query.where(Enquiry.phone == normalize_phone(phone.strip()))
        rows = list(session.exec(query).all())
        items = [_enquiry_dict(e) for e in rows[: max(1, limit)]]
        return {"count": len(rows), "returned": len(items), "items": items}


@mcp_server.tool()
def create_enquiry(
    phone: str,
    customer_name: str = "",
    message: str = "",
    product_interest: str = "",
    delivery_area: str = "",
    source: str = "mcp",
) -> dict[str, Any]:
    """Create a customer enquiry / quote request manually."""
    if not phone.strip():
        raise ValueError("Phone is required")
    with Session(engine) as session:
        enquiry = create_enquiry_record(
            session,
            phone=phone,
            message=message,
            customer_name=customer_name,
            product_interest=product_interest,
            delivery_area=delivery_area,
            source=source,
        )
        log_enquiry_change(
            session,
            enquiry.id,  # type: ignore[arg-type]
            "enquiry_number",
            "",
            enquiry.enquiry_number,
            changed_by="mcp",
            actor_role="system",
        )
        session.commit()
        session.refresh(enquiry)
        return _enquiry_dict(enquiry)


@mcp_server.tool()
def update_enquiry(
    enquiry_id: int,
    status: str | None = None,
    customer_name: str | None = None,
    message: str | None = None,
    product_interest: str | None = None,
    delivery_area: str | None = None,
) -> dict[str, Any]:
    """Update an enquiry (e.g. status new/contacted/converted/closed). Changes are audit-logged."""
    if status is not None and status not in ENQUIRY_STATUSES:
        raise ValueError(f"status must be one of {ENQUIRY_STATUSES}")
    with Session(engine) as session:
        enquiry = session.get(Enquiry, enquiry_id)
        if not enquiry:
            raise ValueError(f"Enquiry id={enquiry_id} not found")
        updates = {
            "status": status,
            "customer_name": customer_name,
            "message": message,
            "product_interest": product_interest,
            "delivery_area": delivery_area,
        }
        for field, value in updates.items():
            if value is not None and getattr(enquiry, field) != value:
                log_enquiry_change(
                    session,
                    enquiry_id,
                    field,
                    str(getattr(enquiry, field) or ""),
                    str(value),
                    changed_by="mcp",
                    actor_role="system",
                )
                setattr(enquiry, field, value)
        enquiry.updated_at = datetime.now(timezone.utc)
        session.add(enquiry)
        session.commit()
        session.refresh(enquiry)
        return _enquiry_dict(enquiry)


# ---------------------------------------------------------------------------
# Complaints
# ---------------------------------------------------------------------------

COMPLAINT_STATUSES = ("pending", "in_progress", "resolved", "closed")


@mcp_server.tool()
def list_complaints(
    status: str = "",
    phone: str = "",
    limit: int = 100,
) -> dict[str, Any]:
    """List customer complaints, optionally filtered by status or phone."""
    with Session(engine) as session:
        query = select(Complaint).order_by(desc(Complaint.created_at))
        if status.strip():
            query = query.where(Complaint.status == status.strip())
        if phone.strip():
            query = query.where(Complaint.phone == normalize_phone(phone.strip()))
        rows = list(session.exec(query).all())
        items = [_complaint_dict(c) for c in rows[: max(1, limit)]]
        return {"count": len(rows), "returned": len(items), "items": items}


@mcp_server.tool()
def create_complaint(
    phone: str,
    customer_name: str = "",
    message: str = "",
    category: str = "other",
    related_product: str = "",
    source: str = "mcp",
) -> dict[str, Any]:
    """Create a customer complaint manually (category e.g. delivery, quality, quantity, product, billing, other)."""
    if not phone.strip():
        raise ValueError("Phone is required")
    with Session(engine) as session:
        complaint = create_complaint_record(
            session,
            phone=phone,
            message=message,
            customer_name=customer_name,
            category=category,
            related_product=related_product,
            source=source,
        )
        log_complaint_change(
            session,
            complaint.id,  # type: ignore[arg-type]
            "complaint_number",
            "",
            complaint.complaint_number,
            changed_by="mcp",
            actor_role="system",
        )
        session.commit()
        session.refresh(complaint)
        return _complaint_dict(complaint)


@mcp_server.tool()
def update_complaint(
    complaint_id: int,
    status: str | None = None,
    category: str | None = None,
    customer_name: str | None = None,
    message: str | None = None,
    related_product: str | None = None,
) -> dict[str, Any]:
    """Update a complaint (e.g. status pending/in_progress/resolved/closed). Changes are audit-logged."""
    if status is not None and status not in COMPLAINT_STATUSES:
        raise ValueError(f"status must be one of {COMPLAINT_STATUSES}")
    with Session(engine) as session:
        complaint = session.get(Complaint, complaint_id)
        if not complaint:
            raise ValueError(f"Complaint id={complaint_id} not found")
        updates = {
            "status": status,
            "category": category,
            "customer_name": customer_name,
            "message": message,
            "related_product": related_product,
        }
        for field, value in updates.items():
            if value is not None and getattr(complaint, field) != value:
                log_complaint_change(
                    session,
                    complaint_id,
                    field,
                    str(getattr(complaint, field) or ""),
                    str(value),
                    changed_by="mcp",
                    actor_role="system",
                )
                setattr(complaint, field, value)
        complaint.updated_at = datetime.now(timezone.utc)
        session.add(complaint)
        session.commit()
        session.refresh(complaint)
        return _complaint_dict(complaint)


# ---------------------------------------------------------------------------
# Contacts / conversations
# ---------------------------------------------------------------------------


@mcp_server.tool()
def list_contacts(limit: int = 100) -> dict[str, Any]:
    """List WhatsApp contacts with their last message preview."""
    with Session(engine) as session:
        contacts = list(
            session.exec(select(Contact).order_by(desc(Contact.created_at))).all()
        )
        items: list[dict[str, Any]] = []
        for contact in contacts[: max(1, limit)]:
            conv = session.exec(
                select(Conversation)
                .where(Conversation.contact_id == contact.id)
                .order_by(desc(Conversation.last_message_at))
            ).first()
            last_msg = ""
            if conv:
                msg = session.exec(
                    select(Message)
                    .where(Message.conversation_id == conv.id)
                    .order_by(desc(Message.created_at))
                ).first()
                if msg:
                    last_msg = msg.content[:120]
            items.append(
                {
                    "id": contact.id,
                    "phone": contact.phone,
                    "name": contact.name,
                    "last_message": last_msg,
                    "created_at": _iso(contact.created_at),
                }
            )
        return {"count": len(contacts), "returned": len(items), "items": items}


@mcp_server.tool()
def get_chat_history(contact_id: int, limit: int = 50) -> dict[str, Any]:
    """Get recent WhatsApp messages for a contact (chronological last N messages)."""
    with Session(engine) as session:
        contact = session.get(Contact, contact_id)
        if not contact:
            raise ValueError(f"Contact id={contact_id} not found")
        conv = get_conversation_for_contact(session, contact_id)
        if not conv:
            return {
                "contact_id": contact_id,
                "phone": contact.phone,
                "name": contact.name,
                "messages": [],
            }
        messages = list_messages(session, conv.id)  # type: ignore[arg-type]
        recent = messages[-max(1, limit):]
        return {
            "contact_id": contact_id,
            "phone": contact.phone,
            "name": contact.name,
            "messages": [
                {
                    "role": m.role,
                    "direction": m.direction,
                    "content": m.content,
                    "created_at": _iso(m.created_at),
                }
                for m in recent
            ],
        }


@mcp_server.tool()
async def send_whatsapp_message(contact_id: int, message: str) -> dict[str, Any]:
    """Send a WhatsApp message to a contact via the live Gupshup sender and save it to the chat history."""
    if not message.strip():
        raise ValueError("Message cannot be empty")
    with Session(engine) as session:
        contact = session.get(Contact, contact_id)
        if not contact:
            raise ValueError(f"Contact id={contact_id} not found")
        conversation = ensure_conversation(session, contact_id)
        conv_id = conversation.id
        assert conv_id is not None
        phone = contact.phone
        name = contact.name

    await whatsapp_sender.send_text(phone, message)
    with Session(engine) as session:
        add_message(
            session,
            conv_id,
            role="assistant",
            content=message,
            direction="outbound",
        )
    return {"ok": True, "contact_id": contact_id, "phone": phone, "name": name}


# Build the Streamable HTTP sub-application once at import time so its session
# manager is initialised before the FastAPI lifespan starts serving requests.
mcp_http_app = mcp_server.streamable_http_app()


if __name__ == "__main__":
    init_db()
    from app.seed import seed_if_empty

    seed_if_empty()
    mcp_server.run(transport="stdio")

"""Pydantic AI agent for OneInfra — construction materials, delivery, enquiries.

OneInfra is a Chennai supplier of washed M-Sand, P-Sand, crusher dust and
blue-metal aggregates. The agent returns a structured ``AssistantReply``
(discriminated union) rather than free-form text. Tools collect real data;
rendering happens once in ``app.messaging.templates.render_reply``.
"""

from pydantic import BaseModel
from pydantic_ai import Agent, RunContext
from pydantic_ai.models import Model
from sqlmodel import Session

from app.core.config import settings
from app.core.database import engine
from app.core.normalize import normalize_phone
from app.agents.replies import (
    AssistantReply,
    CompanyInfo,
    CompanyInfoReply,
    ComplaintConfirmedReply,
    ComplaintInProgressReply,
    ComplaintItem,
    ComplaintListReply,
    DeliveryCoverageReply,
    DeliveryReply,
    EnquiryConfirmedReply,
    EnquiryItem,
    EnquiryListReply,
    HandoffReply,
    HelpReply,
    ProductItem,
    ProductListReply,
    ProductPriceReply,
    TextReply,
)
from app.services.catalog import (
    get_brand_name,
    get_company_info,
    list_products,
    get_product_by_name,
    is_delivery_available,
    list_delivery_areas,
)
from app.services.enquiry_service import (
    create_enquiry,
    list_enquiries_for_phone,
    get_latest_enquiry_for_phone,
    update_enquiry_fields,
)
from app.services.complaint_service import (
    create_complaint,
    list_complaints_for_phone,
    get_latest_open_complaint_for_phone,
)
from app.messaging.sender import whatsapp_sender


class AgentDeps(BaseModel):
    """Carries the current customer phone so tools can update their enquiry."""
    phone: str


def _build_model() -> Model | str:
    if settings.agent_model == "test":
        from pydantic_ai.models.test import TestModel

        return TestModel()
    return settings.agent_model


def _msg_brand(session: Session) -> str:
    return get_brand_name(session)


def normalize_output(text: str) -> str:
    """Convert literal unicode-escape sequences (e.g. \\u20b9) that an LLM may
    reproduce into the real characters so WhatsApp shows the rupee symbol."""
    import re

    text = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), text)
    return text


agent = Agent(
    _build_model(),
    output_type=AssistantReply,
    deps_type=AgentDeps,
    system_prompt=(
        "You are a helpful civil-materials assistant for OneInfra, a Chennai supplier of "
        "washed M-Sand, P-Sand, crusher dust, blue-metal aggregates (12mm chips, 20mm jelly, "
        "20mm blue metal, 25mm, 40mm), WMM road base, bricks and cement bags. "
        "Always answer with one of the allowed structured reply types — never free text. "
        "\n\n"
        "MANDATORY TOOL RULES:\n"
        "- For ANY question about a material price, product existence, grade, or catalog, you MUST call "
        "get_product_price or list_materials. Never answer a price from memory.\n"
        "- For ANY question about delivery to an area or pincode in Chennai, you MUST call check_delivery_area.\n"
        "- For the company address/contact, you MUST call get_company_information.\n"
        "- Never invent products, prices, grades, or delivery areas. If a tool returns nothing, say so.\n"
        "- Prices are per selling unit, per ton where applicable, and per load, and EXCLUDE transport. "
        "Bricks are sold per brick and cement per bag; they do not have a per-ton price. "
        "Always quote the load price and load label returned by the tools when a customer asks for a load. "
        "Transport is quoted separately based on the delivery area — never invent transport charges.\n\n"
        "CLASSIFY THE MESSAGE FIRST: is it an ENQUIRY or a COMPLAINT?\n"
        "- COMPLAINT = the customer is unhappy / reporting a problem (e.g. short load / less tonnage, "
        "wrong grade or size delivered, material is unwashed or silty, late delivery, wet or damaged "
        "load, weighbridge or billing issue). "
        "If it is a complaint you MUST call capture_complaint. Use category one of: "
        "delivery, quality, quantity, product, billing, other.\n"
        "- ENQUIRY = the customer is asking about materials, prices, grades, availability, delivery, "
        "or wants a quote / tipper load. If it is an enquiry you MUST call create_enquiry_tool.\n\n"
        "DUPLICATE COMPLAINTS: capture_complaint returns an 'in-progress' reply if the customer "
        "already has an open complaint. In that case do NOT create another one — just apologise, "
        "reassure them the support team will contact them soon, and ask if they need anything else.\n\n"
        "CUSTOMER PHONE: You already know the customer's phone number (it is provided to you in "
        "the tool context). DO NOT ask the customer for their phone number. Read it back and just "
        "confirm it before registering (e.g. \"I have your number as 91XXXXXXXXXX — correct?\"). "
        "Do not request payment details.\n\n"
        "Reply mapping:\n"
        "- ProductListReply for the catalogue, ProductPriceReply for a price.\n"
        "- DeliveryReply for availability, DeliveryCoverageReply for the full list of areas,\n"
        "  CompanyInfoReply for company details.\n"
        "- EnquiryConfirmedReply for a confirmed enquiry, EnquiryListReply for past enquiries.\n"
        "- ComplaintConfirmedReply for a captured complaint, ComplaintListReply for past complaints.\n"
        "- HelpReply for a menu, HandoffReply to escalate, TextReply only for brief chat."
    ),
)


@agent.tool
async def get_company_information(ctx: RunContext[AgentDeps]) -> CompanyInfo:
    """Get the company name, address, and contact details."""
    with Session(engine) as session:
        info = get_company_info(session)
        return CompanyInfo(
            name=info["name"],
            address=info["address"],
            phone=info["phone"],
            whatsapp_number=info["whatsapp_number"],
        )


@agent.tool
async def list_materials(ctx: RunContext[AgentDeps]) -> list[ProductItem]:
    """List all available construction materials with per-unit and per-ton prices."""
    with Session(engine) as session:
        products = list_products(session)
        return [
            ProductItem(
                name=p.name,
                unit=p.unit,
                price=p.price,
                price_per_ton=p.price_per_ton,
                load_label=p.load_label,
                load_quantity=p.load_quantity,
                load_price=p.load_price,
                category=p.category,
                description=p.description,
            )
            for p in products
        ]


@agent.tool
async def get_product_price(ctx: RunContext[AgentDeps], product_name: str) -> ProductItem | None:
    """Get the current price and details for a material by name (e.g. 'M-Sand', '20mm jelly', 'WMM')."""
    with Session(engine) as session:
        product = get_product_by_name(session, product_name)
        if not product:
            return None
        enquiry = get_latest_enquiry_for_phone(session, ctx.deps.phone)
        if enquiry:
            update_enquiry_fields(
                session,
                enquiry,
                product_interest=product.name,
                changed_by="whatsapp-agent",
                actor_role="system",
            )
        return ProductItem(
            name=product.name,
            unit=product.unit,
            price=product.price,
            price_per_ton=product.price_per_ton,
            load_label=product.load_label,
            load_quantity=product.load_quantity,
            load_price=product.load_price,
            category=product.category,
            description=product.description,
        )


@agent.tool
async def check_delivery_area(ctx: RunContext[AgentDeps], area: str) -> bool:
    """Check whether OneInfra delivers to a given Chennai area or pincode."""
    with Session(engine) as session:
        matched, _token = is_delivery_available(session, area)
        if matched:
            enquiry = get_latest_enquiry_for_phone(session, ctx.deps.phone)
            if enquiry:
                update_enquiry_fields(
                    session,
                    enquiry,
                    delivery_area=matched.name,
                    changed_by="whatsapp-agent",
                    actor_role="system",
                )
        return matched is not None


@agent.tool
async def list_delivery_area_names(ctx: RunContext[AgentDeps]) -> list[str]:
    """List all Chennai areas/localities OneInfra delivers to."""
    with Session(engine) as session:
        areas = list_delivery_areas(session)
        return [a.name for a in areas]


@agent.tool
async def find_enquiries_by_phone(ctx: RunContext[AgentDeps], phone: str = "") -> list[EnquiryItem]:
    """Find past enquiries for a customer by phone number. Defaults to the caller's number."""
    target = normalize_phone(phone) if phone else normalize_phone(ctx.deps.phone)
    with Session(engine) as session:
        enquiries = list_enquiries_for_phone(session, target)
        return [
            EnquiryItem(
                enquiry_number=e.enquiry_number,
                product_interest=e.product_interest,
                delivery_area=e.delivery_area,
                status=e.status,
            )
            for e in enquiries
        ]


@agent.tool
async def create_enquiry_tool(
    ctx: RunContext[AgentDeps],
    phone: str = "",
    message: str = "",
    customer_name: str = "",
    product_interest: str = "",
    delivery_area: str = "",
) -> EnquiryConfirmedReply:
    """Capture a customer enquiry / quote request for materials or tipper delivery.
    Defaults to the caller's phone number."""
    target = normalize_phone(phone) if phone else normalize_phone(ctx.deps.phone)
    with Session(engine) as session:
        brand = _msg_brand(session)
        enquiry = create_enquiry(
            session,
            phone=target,
            message=message,
            customer_name=customer_name,
            product_interest=product_interest,
            delivery_area=delivery_area,
            source="whatsapp",
        )

    return EnquiryConfirmedReply(
        enquiry_number=enquiry.enquiry_number,
        product_interest=product_interest,
        delivery_area=delivery_area,
        brand=brand,
    )


@agent.tool
async def request_operator_handoff(ctx: RunContext[AgentDeps], phone: str = "") -> HandoffReply:
    """Hand the customer over to a human member of the OneInfra team. Defaults to the caller's number."""
    normalized = normalize_phone(phone) if phone else normalize_phone(ctx.deps.phone)
    try:
        from app.messaging.templates import operator_handoff_msg

        await whatsapp_sender.send_text(normalized, operator_handoff_msg())
    except Exception:
        pass
    return HandoffReply()


@agent.tool
async def capture_complaint(
    ctx: RunContext[AgentDeps],
    phone: str = "",
    message: str = "",
    customer_name: str = "",
    category: str = "other",
    related_product: str = "",
) -> ComplaintConfirmedReply | ComplaintInProgressReply:
    """Capture a customer complaint (e.g. short load, wrong grade, late delivery, billing).
    Defaults to the caller's phone number. If they already have an open complaint,
    do NOT create a duplicate — return the in-progress reply."""
    target = normalize_phone(phone) if phone else normalize_phone(ctx.deps.phone)
    with Session(engine) as session:
        brand = _msg_brand(session)
        existing = get_latest_open_complaint_for_phone(session, target)
        if existing:
            return ComplaintInProgressReply(
                complaint_number=existing.complaint_number,
                brand=brand,
            )

        complaint = create_complaint(
            session,
            phone=target,
            message=message,
            customer_name=customer_name,
            category=category,
            related_product=related_product,
            source="whatsapp",
        )

    return ComplaintConfirmedReply(
        complaint_number=complaint.complaint_number,
        category=category,
        related_product=related_product,
        brand=brand,
    )


@agent.tool
async def find_complaints_by_phone(ctx: RunContext[AgentDeps], phone: str = "") -> list[ComplaintItem]:
    """Find past complaints for a customer by phone number. Defaults to the caller's number."""
    target = normalize_phone(phone) if phone else normalize_phone(ctx.deps.phone)
    with Session(engine) as session:
        complaints = list_complaints_for_phone(session, target)
        return [
            ComplaintItem(
                complaint_number=c.complaint_number,
                category=c.category,
                related_product=c.related_product,
                status=c.status,
            )
            for c in complaints
        ]

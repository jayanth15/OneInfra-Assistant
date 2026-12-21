from sqlmodel import Session, select

from app.models.company import Company
from app.models.product import Product
from app.models.delivery import DeliveryArea

DEFAULT_BRAND = "OneInfra"


def get_company(session: Session) -> Company | None:
    return session.exec(select(Company)).first()


def get_brand_name(session: Session) -> str:
    company = get_company(session)
    return company.name if company else DEFAULT_BRAND


def get_company_info(session: Session) -> dict:
    company = get_company(session)
    return {
        "name": company.name if company else DEFAULT_BRAND,
        "address": company.address if company else "",
        "phone": company.phone if company else "",
        "whatsapp_number": company.whatsapp_number if company else "",
        "intro_message": company.intro_message if company else "",
        "follow_up_message": company.follow_up_message if company else "",
        "ai_enabled": company.ai_enabled if company else True,
    }


def list_products(session: Session, query: str = "", available_only: bool = True) -> list[Product]:
    q = select(Product)
    if available_only:
        q = q.where(Product.is_available == True)  # noqa: E712
    if query:
        like = f"%{query}%"
        q = q.where(Product.name.like(like) | Product.category.like(like))
    return list(session.exec(q).all())


def get_product_by_name(session: Session, name: str) -> Product | None:
    """Find a product by name, falling back to a keyword match.

    Handles both full names ("M-Sand (Double Washed)") and short queries
    ("M-Sand", "20mm jelly", "WMM") that customers type on WhatsApp.
    """
    query = name.strip()
    if not query:
        return None
    products = list_products(session, available_only=False)
    lower = query.lower()

    # 1. Exact (case-insensitive) name match.
    for p in products:
        if p.name.lower() == lower:
            return p

    # 2. Name contains the query ("M-Sand" -> "M-Sand (Double Washed)").
    for p in products:
        if lower in p.name.lower():
            return p

    # 3. Query contains the product name or its first word ("20mm jelly stones price").
    for p in products:
        if p.name.lower() in lower:
            return p
    for p in products:
        first_word = p.name.lower().split()[0]
        if first_word and first_word in lower:
            return p

    # 4. Category match ("sand", "aggregate").
    for p in products:
        if lower in (p.category or "").lower():
            return p
    return None


def is_delivery_available(session: Session, area_query: str) -> tuple[DeliveryArea | None, str]:
    """Return (area, matched_token). Matches by area name or pincode."""
    token = area_query.strip()
    if not token:
        return None, token
    areas = session.exec(
        select(DeliveryArea).where(DeliveryArea.is_active == True)  # noqa: E712
    ).all()
    lower = token.lower()
    area = next(
        (
            a
            for a in areas
            if token == a.pincode
            or a.name.lower() == lower
            or lower in a.name.lower()
            or a.name.lower() in lower
        ),
        None,
    )
    return area, token


def list_delivery_areas(session: Session, active_only: bool = True) -> list[DeliveryArea]:
    """Return the delivery areas we cover, optionally only active ones."""
    q = select(DeliveryArea)
    if active_only:
        q = q.where(DeliveryArea.is_active == True)  # noqa: E712
    return list(session.exec(q).all())

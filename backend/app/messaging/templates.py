DEFAULT_BRAND = "OneInfra"


def _format_price(price: float) -> str:
    if price == int(price):
        return f"\u20b9{int(price)}"
    return f"\u20b9{price}"


def greeting_msg(brand: str) -> str:
    return (
        f"Vanakkam! Welcome to *{brand}* \U0001f69b\n\n"
        f"I can help you with our materials catalogue, prices per ton and per unit, "
        f"Chennai delivery, and quote enquiries. Just ask your question in your own words."
    )


def products_list_msg(brand: str, products: list) -> str:
    if not products:
        return "We currently have no materials available. Please check back later."
    header = f"*{brand} - Available Materials:*"
    name_width = max(len(p.name) for p in products)
    unit_width = max(len(p.unit or "<") for p in products)
    pad = " " * 3
    rows = "\n".join(
        f"{p.name.ljust(name_width)}{pad}{p.unit.ljust(unit_width)}{pad}{_format_price(p.price)}"
        for p in products
    )
    note = (
        "Prices are per selling unit and exclude transport. "
        "Reply with a material name for details, or ask to place an enquiry."
    )
    return f"{header}\n\n```\n{rows}\n```\n\n{note}"


def product_price_msg(product) -> str:
    unit = f" for {product.unit}" if product.unit else ""
    lines = [
        f"*{product.name}*",
        f"Price: *{_format_price(product.price)}*{unit}",
    ]
    if getattr(product, "price_per_ton", 0):
        lines.append(f"Per ton: *{_format_price(product.price_per_ton)}*/ton")
    load_label = getattr(product, "load_label", "")
    load_quantity = getattr(product, "load_quantity", 0) or 0
    load_price = getattr(product, "load_price", 0) or 0
    if not load_price and load_quantity:
        load_price = load_quantity * product.price
    if load_label and load_price:
        lines.append(f"Load: *{_format_price(load_price)}* for {load_label}")
    lines.append(f"Category: {product.category or 'N/A'}")
    description = getattr(product, "description", "")
    if description:
        lines.append("")
        lines.append(description)
    lines.append("")
    lines.append("Prices exclude transport \u2014 send your delivery area for a transport quote.")
    return "\n".join(lines)


def delivery_available_msg(area: str) -> str:
    return (
        f"\u2705 *Yes! We deliver to {area}.*\n\n"
        f"Great news \u2014 {area} is within our Chennai delivery coverage. "
        f"We can supply washed M-Sand, P-Sand and aggregates by tipper. "
        f"Place an enquiry and we'll confirm the transport charge and a delivery slot."
    )


def delivery_unavailable_msg(area: str) -> str:
    return (
        f"\u274c We're sorry, but we don't currently deliver directly to {area}.\n\n"
        f"Please check the area name or try a nearby locality in Chennai. "
        f"You can also talk to our team for alternatives."
    )


def delivery_coverage_msg(brand: str, areas: list[str]) -> str:
    if not areas:
        return "We don't currently cover any delivery areas. Please check back later."
    bullets = "\n".join(f"\u2022 {area}" for area in areas)
    return (
        f"*{brand} - Areas We Deliver:*\n\n"
        f"{bullets}\n\n"
        f"Reply with an area name to check delivery or place an enquiry."
    )


def enquiry_captured_msg(enquiry_number: str, product_interest: str, area: str, brand: str) -> str:
    product = f" for *{product_interest}*" if product_interest else ""
    area_line = f" to *{area}*" if area else ""
    return (
        f"\U0001f4cb *Enquiry received!*\n\n"
        f"Reference: *{enquiry_number}*\n"
        f"Enquiry{product}{area_line}.\n\n"
        f"Thank you for reaching out to {brand}. Our team will call you shortly with a "
        f"per-unit price and transport quote \u23f3"
    )


def complaint_captured_msg(complaint_number: str, category: str, related_product: str, brand: str) -> str:
    cat = f" *{category.capitalize()}*" if category else ""
    product = f" regarding *{related_product}*" if related_product else ""
    return (
        f"\U0001f4a1 *Complaint received!*\n\n"
        f"Reference: *{complaint_number}*\n"
        f"Complaint{cat}{product}.\n\n"
        f"Thank you for letting us know, {brand}. Our team will look into this and get back to you shortly \u23f0"
    )


def complaint_in_progress_msg(brand: str, complaint_number: str = "") -> str:
    ref = f"\n\nYour reference: *{complaint_number}*" if complaint_number else ""
    return (
        f"Thank you for reaching out again. We already have your complaint on record "
        f"and our team is looking into it \u23f0{ref}\n\n"
        f"We're sorry for the inconvenience. A support team member will contact you soon.\n\n"
        f"Is there anything else you need? \U0001f44d"
    )


def complaint_list_msg(brand: str, complaints: list) -> str:
    if not complaints:
        return "You have no complaints on record."
    lines = [f"*{brand} - Your Complaints:*"]
    for c in complaints:
        cat = c.category.capitalize() if c.category else "General"
        product = f" ({c.related_product})" if c.related_product else ""
        lines.append(f"{c.complaint_number}: {cat}{product} [{c.status}]")
    return "\n".join(lines)


def operator_handoff_msg() -> str:
    return (
        "Connecting you to our OneInfra team. Please wait while we transfer you to a human agent. \u23f3"
    )


def render_reply(reply, brand: str = DEFAULT_BRAND) -> str:
    """Render a structured agent reply to WhatsApp text.

    This is the single place messaging is formatted, so every session gets
    consistent output and the model can never invent raw pricing text.
    """
    kind = reply.type

    if kind == "text":
        return reply.message

    if kind == "product_list":
        return products_list_msg(brand, reply.products)

    if kind == "product_price":
        if reply.unavailable:
            return (
                f"We don't currently have '{reply.product.name}' on our list. "
                f"Ask me to list all materials."
            )
        return product_price_msg(reply.product)

    if kind == "delivery":
        return (
            delivery_available_msg(reply.area)
            if reply.available
            else delivery_unavailable_msg(reply.area)
        )

    if kind == "delivery_coverage":
        return delivery_coverage_msg(brand, reply.areas)

    if kind == "company_info":
        c = reply.company
        lines = [f"*{c.name}*"]
        if c.address:
            lines.append(f"Address: {c.address}")
        if c.phone:
            lines.append(f"Phone: {c.phone}")
        if c.whatsapp_number:
            lines.append(f"WhatsApp: {c.whatsapp_number}")
        return "\n".join(lines)

    if kind == "enquiry_list":
        if not reply.enquiries:
            return "No enquiries found for this number."
        lines = ["*Your Enquiries:*"]
        for e in reply.enquiries:
            interest = e.product_interest or "General"
            area = f" \u2013 {e.delivery_area}" if e.delivery_area else ""
            lines.append(f"{e.enquiry_number}: {interest}{area} [{e.status}]")
        return "\n".join(lines)

    if kind == "enquiry_confirmed":
        return enquiry_captured_msg(
            reply.enquiry_number, reply.product_interest, reply.delivery_area, reply.brand or brand
        )

    if kind == "complaint_confirmed":
        return complaint_captured_msg(
            reply.complaint_number, reply.category, reply.related_product, reply.brand or brand
        )

    if kind == "complaint_in_progress":
        return complaint_in_progress_msg(reply.brand or brand, reply.complaint_number)

    if kind == "complaint_list":
        return complaint_list_msg(brand, reply.complaints)

    if kind == "handoff":
        return operator_handoff_msg()

    if kind == "help":
        return greeting_msg(brand)

    return getattr(reply, "message", "")

from sqlmodel import Session, select

from app.core.database import engine, init_db
from app.core.security import hash_password
from app.models.user import User
from app.models.company import Company
from app.models.product import Product
from app.models.delivery import DeliveryArea

BRAND = "OneInfra"

COMPANY_INFO = {
    "name": BRAND,
    "address": "Tambaram, Chennai, Tamil Nadu 600045",
    "phone": "+91 99943 33918",
    "whatsapp_number": "919994333918",
    "intro_message": (
        "🚛 *OneInfra on WhatsApp!* Vanakkam! I can help you with M-Sand, P-Sand, "
        "blue-metal aggregates and WMM — prices, delivery to your area in Chennai, and "
        "tipper enquiries. Say *stop ai* to reach a human."
    ),
    "follow_up_message": (
        "Tell me which material you need — M-Sand, P-Sand, 20mm jelly, WMM or any other "
        "grade — and your delivery area in Chennai. I can share prices, check delivery, "
        "and raise a quote enquiry."
    ),
    "ai_enabled": True,
}

UNIT_LABEL = "1 unit (4.5 ton)"

PRODUCTS = [
    {
        "name": "M-Sand (Double Washed)",
        "category": "M-Sand",
        "unit": UNIT_LABEL,
        "price": 5625.0,
        "price_per_ton": 1350.0,
        "load_label": "1 tipper load (300 CFT)",
        "load_quantity": 3.0,
        "load_price": 16875.0,
        "description": "Crushed granite fines, double-washed to IS 383 Zone II/III. The default for Chennai RCC and plaster in 2026.",
    },
    {
        "name": "P-Sand (Plastering Sand)",
        "category": "P-Sand",
        "unit": UNIT_LABEL,
        "price": 6300.0,
        "price_per_ton": 1400.0,
        "load_label": "1 tipper load (300 CFT)",
        "load_quantity": 3.0,
        "load_price": 18900.0,
        "description": "Fine-grade double-washed plastering sand. IS 1542 graded. Silt removed for smooth wall and ceiling finishes.",
    },
    {
        "name": "Crusher Dust",
        "category": "Crusher Dust",
        "unit": UNIT_LABEL,
        "price": 4275.0,
        "price_per_ton": 950.0,
        "load_label": "1 tipper load (300 CFT)",
        "load_quantity": 3.0,
        "load_price": 12825.0,
        "description": "Fine blue-metal dust (< 4.75 mm). Sub-base under floor slabs, backfill, pathway compaction and brick manufacturing.",
    },
    {
        "name": "12mm Chips",
        "category": "Aggregate",
        "unit": UNIT_LABEL,
        "price": 4950.0,
        "price_per_ton": 1100.0,
        "load_label": "1 tipper load (300 CFT)",
        "load_quantity": 3.0,
        "load_price": 14850.0,
        "description": "Small (10-12 mm) blue-metal chips. Floor screed, thin RCC sections, pathway gravel, plinth protection.",
    },
    {
        "name": "20mm Jelly Stones",
        "category": "Aggregate",
        "unit": UNIT_LABEL,
        "price": 5175.0,
        "price_per_ton": 1150.0,
        "load_label": "1 tipper load (300 CFT)",
        "load_quantity": 3.0,
        "load_price": 15525.0,
        "description": "Standard 16-20 mm coarse aggregate for Chennai RCC slabs, beams and columns. The most-used size on residential sites.",
    },
    {
        "name": "20mm Blue Metal (Grade A)",
        "category": "Aggregate",
        "unit": UNIT_LABEL,
        "price": 5400.0,
        "price_per_ton": 1200.0,
        "load_label": "1 tipper load (300 CFT)",
        "load_quantity": 3.0,
        "load_price": 16200.0,
        "description": "16-20 mm clean blue metal, tighter grading and lower dust. Preferred for high-grade M25+ concrete and exposed-aggregate finish.",
    },
    {
        "name": "25mm Aggregate",
        "category": "Aggregate",
        "unit": UNIT_LABEL,
        "price": 5625.0,
        "price_per_ton": 1250.0,
        "load_label": "1 tipper load (300 CFT)",
        "load_quantity": 3.0,
        "load_price": 16875.0,
        "description": "20-25 mm coarse aggregate for mass-concrete pours (footings, rafts, dams), lean-concrete bases, road sub-base.",
    },
    {
        "name": "40mm Gravel (HBG)",
        "category": "Aggregate",
        "unit": UNIT_LABEL,
        "price": 5400.0,
        "price_per_ton": 1200.0,
        "load_label": "1 tipper load (300 CFT)",
        "load_quantity": 3.0,
        "load_price": 16200.0,
        "description": "40-63 mm large aggregate for foundation backfill, retaining-wall drainage, road base, gabion walls.",
    },
    {
        "name": "WMM (Wet Mix Macadam)",
        "category": "WMM",
        "unit": UNIT_LABEL,
        "price": 4950.0,
        "price_per_ton": 1100.0,
        "load_label": "1 tipper load (300 CFT)",
        "load_quantity": 3.0,
        "load_price": 14850.0,
        "description": "Pre-mixed graded aggregate with controlled moisture. MoRTH-spec base layer for bitumen roads, driveways, parking lots and compound roads.",
    },
    {
        "name": "Red Bricks",
        "category": "Bricks",
        "unit": "1 brick",
        "price": 12.5,
        "price_per_ton": 0.0,
        "load_label": "1 load (3,000 bricks)",
        "load_quantity": 3000.0,
        "load_price": 37500.0,
        "description": "Red clay bricks for masonry walls, foundations and compound walls. Prices exclude transport.",
    },
    {
        "name": "Flyash Brick",
        "category": "Bricks",
        "unit": "1 brick",
        "price": 9.5,
        "price_per_ton": 0.0,
        "load_label": "1 load (3,000 bricks)",
        "load_quantity": 3000.0,
        "load_price": 27500.0,
        "description": "Fly ash bricks for masonry walls and partitions. Lightweight and uniform. Prices exclude transport.",
    },
    {
        "name": "AAC Block",
        "category": "Blocks",
        "unit": "1 block (10 inch)",
        "price": 95.0,
        "price_per_ton": 0.0,
        "load_label": "1 load (500 blocks)",
        "load_quantity": 500.0,
        "load_price": 45000.0,
        "description": "AAC block (10 inch) for lightweight masonry walls and partitions. Prices exclude transport.",
    },
    {
        "name": "Cement",
        "category": "Cement",
        "unit": "1 bag (50 kg)",
        "price": 420.0,
        "price_per_ton": 0.0,
        "load_label": "1 truck load (200 bags)",
        "load_quantity": 200.0,
        "load_price": 84000.0,
        "description": "OPC 53 grade cement, 50 kg bag. Prices exclude transport.",
    },
]

# All major Chennai localities, suburbs and OMR / ECR / GST Road delivery areas.
# Sourced from India Post PIN code listings and Chennai neighbourhood lists.
CHENNAI_AREAS = [
    ("Adambakkam", "600088"),
    ("Adyar", "600020"),
    ("Alandur", "600016"),
    ("Alapakkam", "600116"),
    ("Alwarpet", "600018"),
    ("Alwarthirunagar", "600087"),
    ("Ambattur", "600053"),
    ("Ambattur Industrial Estate", "600058"),
    ("Aminjikarai", "600029"),
    ("Anakaputhur", "600070"),
    ("Anna Nagar", "600040"),
    ("Anna Nagar East", "600102"),
    ("Anna Nagar West", "600040"),
    ("Anna Nagar West Extension", "600101"),
    ("Anna Salai", "600002"),
    ("Arumbakkam", "600106"),
    ("Ashok Nagar", "600083"),
    ("Avadi", "600054"),
    ("Ayanambakkam", "600095"),
    ("Ayanavaram", "600023"),
    ("Ayappakkam", "600077"),
    ("Besant Nagar", "600090"),
    ("Broadway", "600001"),
    ("Chepauk", "600005"),
    ("Chetpet", "600031"),
    ("Chintadripet", "600002"),
    ("Chitlapakkam", "600064"),
    ("Choolai", "600112"),
    ("Choolaimedu", "600094"),
    ("Chromepet", "600044"),
    ("East Tambaram", "600059"),
    ("ECR", "600115"),
    ("Egmore", "600008"),
    ("Ekkaduthangal", "600032"),
    ("Ennore", "600057"),
    ("Ernavoor", "600057"),
    ("Erukkanchery", "600118"),
    ("Flower Bazaar", "600001"),
    ("Foreshore Estate", "600004"),
    ("Fort St. George", "600009"),
    ("George Town", "600001"),
    ("Gerugambakkam", "600122"),
    ("Gopalapuram", "600086"),
    ("Greams Road", "600006"),
    ("Guduvanchery", "603202"),
    ("Guindy", "600032"),
    ("Hasthinapuram", "600064"),
    ("Injambakkam", "600115"),
    ("Irumbuliyur", "600045"),
    ("Iyyappanthangal", "600056"),
    ("Jamalia", "600012"),
    ("K.K. Nagar", "600078"),
    ("Kadaperi", "600047"),
    ("Kanathur", "603112"),
    ("Karambakkam", "600116"),
    ("Karapakkam", "600097"),
    ("Karayanchavadi", "600056"),
    ("Kathivakkam", "600057"),
    ("Kattankulathur", "603203"),
    ("Kattupakkam", "600056"),
    ("Keelkattalai", "600117"),
    ("Kelambakkam", "603103"),
    ("Kilpauk", "600010"),
    ("Kodambakkam", "600024"),
    ("Kodungaiyur", "600118"),
    ("Kolapakkam", "600122"),
    ("Kolathur", "600099"),
    ("Korattur", "600080"),
    ("Korukkupet", "600021"),
    ("Kosapet", "600012"),
    ("Kottivakkam", "600041"),
    ("Kotturpuram", "600085"),
    ("Kovalam", "603112"),
    ("Kovilambakkam", "600129"),
    ("Kovur", "600128"),
    ("Koyambedu", "600107"),
    ("Kundrathur", "600069"),
    ("Lakshmipuram", "600099"),
    ("Madambakkam", "600126"),
    ("Madhanandapuram", "600125"),
    ("Madhavaram", "600060"),
    ("Madhavaram Milk Colony", "600051"),
    ("Madipakkam", "600091"),
    ("Maduravoyal", "600095"),
    ("Mambalam", "600033"),
    ("Manali", "600068"),
    ("Manali New Town", "600103"),
    ("Manapakkam", "600125"),
    ("Mandaveli", "600028"),
    ("Mangadu", "600122"),
    ("Manjambakkam", "600060"),
    ("Mannadi", "600001"),
    ("Maraimalai Nagar", "603209"),
    ("Mathur", "600068"),
    ("Medavakkam", "600100"),
    ("Meenambakkam", "600027"),
    ("MKB Nagar", "600039"),
    ("Mogappair", "600037"),
    ("Mogappair West", "600037"),
    ("Moolakadai", "600060"),
    ("Moulivakkam", "600116"),
    ("Mudichur", "600048"),
    ("Mugalivakkam", "600125"),
    ("Muttukadu", "603112"),
    ("Mylapore", "600004"),
    ("Nagalkeni", "600044"),
    ("Nandambakkam", "600089"),
    ("Nandanam", "600035"),
    ("Nanganallur", "600061"),
    ("Nanmangalam", "600117"),
    ("Navalur", "600130"),
    ("Neelankarai", "600115"),
    ("Nerkundram", "600107"),
    ("Nesapakkam", "600078"),
    ("New Washermanpet", "600081"),
    ("Nolambur", "600095"),
    ("Nungambakkam", "600034"),
    ("Old Pallavaram", "600117"),
    ("Old Washermanpet", "600021"),
    ("OMR", "600096"),
    ("Otteri", "600012"),
    ("Padi", "600050"),
    ("Padur", "603103"),
    ("Palavakkam", "600041"),
    ("Pallavaram", "600043"),
    ("Pallikaranai", "600100"),
    ("Pammal", "600075"),
    ("Park Town", "600003"),
    ("Parry's Corner", "600001"),
    ("Pattabiram", "600072"),
    ("Pattalam", "600012"),
    ("Pazhavanthangal", "600061"),
    ("Perambur", "600011"),
    ("Peravallur", "600082"),
    ("Periamet", "600003"),
    ("Periyar Nagar", "600082"),
    ("Perumbakkam", "600100"),
    ("Perungalathur", "600063"),
    ("Perungudi", "600096"),
    ("Ponniammanmedu", "600110"),
    ("Poonamallee", "600056"),
    ("Porur", "600116"),
    ("Potheri", "603203"),
    ("Pozhichalur", "600074"),
    ("Pudupet", "600002"),
    ("Pulianthope", "600012"),
    ("Purasawalkam", "600084"),
    ("Puzhal", "600066"),
    ("Raja Annamalaipuram", "600028"),
    ("Ramapuram", "600089"),
    ("Red Hills", "600052"),
    ("Royapettah", "600014"),
    ("Royapuram", "600013"),
    ("Saidapet", "600015"),
    ("Saligramam", "600093"),
    ("Santhome", "600004"),
    ("Selaiyur", "600073"),
    ("Sembakkam", "600073"),
    ("Sembium", "600011"),
    ("Semmencherry", "600119"),
    ("Shenoy Nagar", "600030"),
    ("Sholinganallur", "600119"),
    ("Sikkarayapuram", "600069"),
    ("Siruseri", "603103"),
    ("Sithalapakkam", "600126"),
    ("Sowcarpet", "600001"),
    ("St. Thomas Mount", "600016"),
    ("Surapet", "600066"),
    ("T. Nagar", "600017"),
    ("Tambaram", "600045"),
    ("Tambaram Sanatorium", "600047"),
    ("Taramani", "600113"),
    ("Teynampet", "600018"),
    ("Thalambur", "600130"),
    ("Thirumangalam", "600040"),
    ("Thirumazhisai", "600124"),
    ("Thirumullaivoyal", "600062"),
    ("Thiruneermalai", "600069"),
    ("Thiruvanmiyur", "600041"),
    ("Thiruverkadu", "600077"),
    ("Thoraipakkam", "600097"),
    ("Thousand Lights", "600006"),
    ("Tirusulam", "600043"),
    ("Tiruvottiyur", "600019"),
    ("Tondiarpet", "600081"),
    ("Triplicane", "600005"),
    ("Urapakkam", "603210"),
    ("Uthandi", "600119"),
    ("Vadapalani", "600026"),
    ("Valasaravakkam", "600087"),
    ("Vallalar Nagar", "600021"),
    ("Vanagaram", "600095"),
    ("Vandalur", "600048"),
    ("Velachery", "600042"),
    ("Vengaivasal", "600073"),
    ("Vepery", "600007"),
    ("Villivakkam", "600049"),
    ("Virugambakkam", "600092"),
    ("Vyasarpadi", "600039"),
    ("Washermanpet", "600021"),
    ("West Mambalam", "600033"),
    ("West Tambaram", "600045"),
]


def init_data() -> None:
    """Ensure tables exist and base data is present. Idempotent."""
    init_db()
    with Session(engine) as session:
        _seed_company(session)
        _seed_admin(session)
        _seed_products(session)
        _seed_delivery_areas(session)
        session.commit()


def seed() -> None:
    init_data()
    print("Seeding complete.")


def seed_if_empty() -> None:
    """Seed base data on a brand-new database (e.g. first production deploy).

    Only runs when there are no users and no company yet, so later admin edits
    (including deleting products or areas) are not reverted on restart.
    """
    init_db()
    with Session(engine) as session:
        has_user = session.exec(select(User)).first() is not None
        has_company = session.exec(select(Company)).first() is not None
    if has_user or has_company:
        return
    seed()


def _seed_company(session: Session) -> None:
    existing = session.exec(select(Company).where(Company.name == BRAND)).first()
    if existing:
        print(f"Company '{BRAND}' already exists.")
        return
    session.add(Company(**COMPANY_INFO))
    print(f"Seeded company: {BRAND}")


ADMIN_EMAIL = "admin@oneinfra.in"
ADMIN_PASSWORD = "password"
ADMIN_NAME = "OneInfra Admin"


def _seed_admin(session: Session) -> None:
    existing = session.exec(select(User).where(User.email == ADMIN_EMAIL)).first()
    if existing:
        if not existing.is_admin:
            existing.role = "admin"
            session.add(existing)
        print("Admin user already exists.")
        return
    user = User(
        name=ADMIN_NAME,
        email=ADMIN_EMAIL,
        password_hash=hash_password(ADMIN_PASSWORD),
        is_platform_admin=True,
        role="admin",
    )
    session.add(user)
    print(f"Seeded platform admin: {ADMIN_EMAIL}")


def _seed_products(session: Session) -> None:
    count = 0
    for data in PRODUCTS:
        existing = session.exec(select(Product).where(Product.name == data["name"])).first()
        if existing:
            continue
        session.add(Product(**data, is_available=True))
        count += 1
    print(f"Seeded {count} product(s).")


def _seed_delivery_areas(session: Session) -> None:
    count = 0
    for name, pincode in CHENNAI_AREAS:
        existing = session.exec(select(DeliveryArea).where(DeliveryArea.name == name)).first()
        if existing:
            continue
        session.add(DeliveryArea(name=name, pincode=pincode, city="Chennai", is_active=True))
        count += 1
    print(f"Seeded {count} delivery area(s).")


if __name__ == "__main__":
    seed()

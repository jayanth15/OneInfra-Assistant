from datetime import datetime, timezone

from sqlmodel import SQLModel, Field


class Product(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    category: str = ""  # e.g. "M-Sand", "P-Sand", "Aggregate", "WMM"
    unit: str = ""  # e.g. "1 unit (4.5 ton)", "per ton"
    price: float = 0.0  # price in INR for the given unit
    price_per_ton: float = 0.0  # price in INR per metric ton (0 = not applicable)
    load_label: str = ""  # e.g. "1 tipper load (300 CFT)", "1 truck load (200 bags)"
    load_quantity: float = 0.0  # number of primary units in one load
    load_price: float = 0.0  # price in INR per load (0 = derive from quantity * price)
    description: str = ""
    is_available: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

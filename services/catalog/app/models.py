from pydantic import BaseModel, Field


class Product(BaseModel):
    id: str = Field(..., description="Stable product identifier")
    name: str
    price_cents: int = Field(..., ge=0, description="Price in minor units to avoid float drift")
    stock: int = Field(..., ge=0)

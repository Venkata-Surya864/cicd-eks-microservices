from pydantic import BaseModel, Field


class OrderRequest(BaseModel):
    product_id: str
    quantity: int = Field(..., gt=0, le=100)


class Order(BaseModel):
    id: str
    product_id: str
    quantity: int
    total_cents: int
    status: str

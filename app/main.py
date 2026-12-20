"""Service orders: nhận đơn hàng, gọi service shops để trừ tồn kho."""
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal

import httpx
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, Integer, Numeric, String, select, text
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.db import Base, engine, get_session, lock_db

# Địa chỉ nội bộ của service shops (trên Kubernetes là tên Service).
SHOPS_URL = os.getenv("SHOPS_URL", "http://localhost:8000")


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_name: Mapped[str] = mapped_column(String(100))
    product_id: Mapped[int] = mapped_column(Integer)
    product_name: Mapped[str] = mapped_column(String(100))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 0))
    total: Mapped[Decimal] = mapped_column(Numeric(14, 0))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    with engine.begin() as conn:
        lock_db(conn)
        Base.metadata.create_all(conn)
    yield


app = FastAPI(title="orders", lifespan=lifespan)

# Cho phép trang web của shops (khác cổng khi chạy Docker Compose) gọi API này.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def app_version() -> str:
    return os.getenv("APP_VERSION", "dev")


def get_shops_client():
    with httpx.Client(base_url=SHOPS_URL, timeout=5.0) as client:
        yield client


class OrderIn(BaseModel):
    customer_name: str = Field(min_length=1, max_length=100)
    product_id: int
    quantity: int = Field(gt=0, le=100)


class OrderOut(BaseModel):
    id: int
    customer_name: str
    product_id: int
    product_name: str
    quantity: int
    unit_price: Decimal
    total: Decimal
    created_at: datetime


def to_out(o: Order) -> OrderOut:
    return OrderOut.model_validate(o, from_attributes=True)


@app.get("/healthz")
@app.get("/api/orders/healthz")
def healthz(session: Session = Depends(get_session)) -> dict:
    session.execute(text("SELECT 1"))
    return {"status": "ok", "service": "orders", "version": app_version()}


@app.get("/api/orders", response_model=list[OrderOut])
def list_orders(session: Session = Depends(get_session)):
    orders = session.scalars(select(Order).order_by(Order.id.desc()))
    return [to_out(o) for o in orders]


@app.get("/api/orders/{order_id}", response_model=OrderOut)
def get_order(order_id: int, session: Session = Depends(get_session)):
    order = session.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng")
    return to_out(order)


@app.post("/api/orders", response_model=OrderOut, status_code=201)
def create_order(
    data: OrderIn,
    session: Session = Depends(get_session),
    shops: httpx.Client = Depends(get_shops_client),
):
    # Bước 1: nhờ service shops kiểm tra và trừ tồn kho
    try:
        response = shops.post(
            f"/api/products/{data.product_id}/reserve", json={"quantity": data.quantity}
        )
    except httpx.HTTPError:
        raise HTTPException(status_code=503, detail="Service shops không phản hồi")
    if response.status_code in (404, 409):
        raise HTTPException(status_code=response.status_code, detail=response.json()["detail"])
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail="Service shops trả về lỗi")

    # Bước 2: lưu đơn hàng
    reserved = response.json()
    unit_price = Decimal(str(reserved["unit_price"]))
    order = Order(
        customer_name=data.customer_name,
        product_id=data.product_id,
        product_name=reserved["name"],
        quantity=data.quantity,
        unit_price=unit_price,
        total=unit_price * data.quantity,
    )
    session.add(order)
    session.commit()
    return to_out(order)

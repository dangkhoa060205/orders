import os

# Test dùng SQLite trong bộ nhớ, không cần Postgres. Phải đặt trước khi import app.
os.environ["DATABASE_URL"] = "sqlite://"

import httpx
import pytest
from fastapi.testclient import TestClient

from app.db import Base, engine
from app.main import app, get_shops_client

# Service shops giả: không cần chạy shops thật khi test orders.
FAKE_STOCK = {1: {"name": "Áo thun DevOps", "price": 150000, "stock": 2}}


def fake_shops(request: httpx.Request) -> httpx.Response:
    product_id = int(request.url.path.split("/")[3])
    quantity = int(httpx.Response(200, content=request.content).json()["quantity"])
    product = FAKE_STOCK.get(product_id)
    if product is None:
        return httpx.Response(404, json={"detail": "Không tìm thấy sản phẩm"})
    if product["stock"] < quantity:
        return httpx.Response(409, json={"detail": "Không đủ hàng trong kho"})
    return httpx.Response(200, json={
        "product_id": product_id, "name": product["name"], "unit_price": product["price"],
        "quantity": quantity, "stock_left": product["stock"] - quantity,
    })


def shops_down(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("shops is down")


def make_client(handler):
    def override():
        with httpx.Client(base_url="http://shops", transport=httpx.MockTransport(handler)) as c:
            yield c
    app.dependency_overrides[get_shops_client] = override
    Base.metadata.drop_all(engine)
    return TestClient(app)


@pytest.fixture
def client():
    with make_client(fake_shops) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def client_shops_down():
    with make_client(shops_down) as c:
        yield c
    app.dependency_overrides.clear()

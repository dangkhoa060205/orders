def test_healthz(client):
    assert client.get("/healthz").json()["service"] == "orders"
    assert client.get("/api/orders/healthz").json()["status"] == "ok"


def test_create_order_calculates_total(client):
    response = client.post(
        "/api/orders", json={"customer_name": "An", "product_id": 1, "quantity": 2}
    )
    assert response.status_code == 201
    order = response.json()
    assert order["product_name"] == "Áo thun DevOps"
    assert float(order["total"]) == 300000


def test_list_and_get_orders(client):
    client.post("/api/orders", json={"customer_name": "An", "product_id": 1, "quantity": 1})
    orders = client.get("/api/orders").json()
    assert len(orders) == 1
    assert client.get(f"/api/orders/{orders[0]['id']}").json()["customer_name"] == "An"


def test_order_unknown_product(client):
    response = client.post(
        "/api/orders", json={"customer_name": "An", "product_id": 99, "quantity": 1}
    )
    assert response.status_code == 404


def test_order_out_of_stock(client):
    response = client.post(
        "/api/orders", json={"customer_name": "An", "product_id": 1, "quantity": 5}
    )
    assert response.status_code == 409
    assert client.get("/api/orders").json() == []


def test_order_rejects_zero_quantity(client):
    response = client.post(
        "/api/orders", json={"customer_name": "An", "product_id": 1, "quantity": 0}
    )
    assert response.status_code == 422


def test_order_when_shops_down(client_shops_down):
    response = client_shops_down.post(
        "/api/orders", json={"customer_name": "An", "product_id": 1, "quantity": 1}
    )
    assert response.status_code == 503

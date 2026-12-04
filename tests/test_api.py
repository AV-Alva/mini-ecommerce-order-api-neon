import os

# Set up a disposable database URL before importing app modules.
os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app

engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, expire_on_commit=False)
Base.metadata.create_all(engine)


def override_db():
    with TestingSession() as db:
        yield db


app.dependency_overrides[get_db] = override_db
client = TestClient(app)


def test_full_order_flow():
    mouse = client.post("/products", json={"name": "Mouse", "price": "799.00", "stock": 5})
    cable = client.post("/products", json={"name": "Cable", "price": "299.50", "stock": 8})
    assert mouse.status_code == 201 and cable.status_code == 201
    mouse_id, cable_id = mouse.json()["id"], cable.json()["id"]
    order = client.post("/orders", json={"customer_name": "Asha", "customer_email": "asha@example.com", "items": [{"product_id": mouse_id, "quantity": 2}, {"product_id": cable_id, "quantity": 1}]})
    assert order.status_code == 201, order.text
    order_id = order.json()["id"]
    assert order.json()["total_amount"] == "1897.50"
    assert order.json()["status"] == "PLACED"
    stock = {p["id"]: p["stock"] for p in client.get("/products").json()}
    assert stock[mouse_id] == 3 and stock[cable_id] == 7
    assert client.get(f"/orders/{order_id}").status_code == 200
    assert any(o["id"] == order_id for o in client.get("/orders").json())
    assert client.put(f"/orders/{order_id}/status", json={"status": "SHIPPED"}).status_code == 400
    for stage in ["PROCESSING", "SHIPPED", "DELIVERED"]:
        result = client.put(f"/orders/{order_id}/status", json={"status": stage})
        assert result.status_code == 200
        assert result.json()["status"] == stage
    assert client.put(f"/orders/{order_id}/status", json={"status": "PROCESSING"}).status_code == 400


def test_validation_and_stock():
    bad = client.post("/products", json={"name": "Bad", "price": -1, "stock": 0})
    assert bad.status_code == 422
    prod = client.post("/products", json={"name": "Keyboard", "price": "1500", "stock": 1}).json()
    base = {"customer_name": "Asha", "customer_email": "asha@example.com"}
    missing = client.post("/orders", json={**base, "items": [{"product_id": 9999999, "quantity": 1}]})
    assert missing.status_code == 404
    excessive = client.post("/orders", json={**base, "items": [{"product_id": prod["id"], "quantity": 2}]})
    assert excessive.status_code == 400
    invalid = client.post("/orders", json={**base, "items": [{"product_id": prod["id"], "quantity": 0}]})
    assert invalid.status_code == 422
    duplicate = client.post("/orders", json={**base, "items": [{"product_id": prod["id"], "quantity": 1}, {"product_id": prod["id"], "quantity": 1}]})
    assert duplicate.status_code == 422
    assert client.get("/orders/999999").status_code == 404

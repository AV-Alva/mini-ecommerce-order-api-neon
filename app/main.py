from decimal import Decimal
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import Base, engine, get_db
from .models import Order, OrderItem, Product
from .schemas import OrderCreate, OrderOut, OrderStatus, ProductCreate, ProductOut, StatusUpdate

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Learning project only; use Alembic migrations in production.
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Mini E-Commerce Order API",
    version="1.0.0",
    description="FastAPI + Neon PostgreSQL order management",
    lifespan=lifespan,
)


@app.get("/")
def home():
    return {"message": "Mini E-Commerce API is running", "docs": "/docs"}


@app.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductCreate, db: Session = Depends(get_db)):
    product = Product(**payload.model_dump())
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


@app.get("/products", response_model=list[ProductOut])
def list_products(db: Session = Depends(get_db)):
    return db.scalars(select(Product).order_by(Product.id)).all()


@app.post("/orders", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def create_order(payload: OrderCreate, db: Session = Depends(get_db)):
    # Lock requested product rows until the transaction commits, so two orders
    # cannot simultaneously purchase the same last units on PostgreSQL.
    ids = sorted(item.product_id for item in payload.items)
    try:
        products = db.scalars(select(Product).where(Product.id.in_(ids)).order_by(Product.id).with_for_update()).all()
        product_by_id = {p.id: p for p in products}
        for requested in payload.items:
            product = product_by_id.get(requested.product_id)
            if product is None:
                raise HTTPException(status_code=404, detail=f"Product {requested.product_id} not found")
            if product.stock < requested.quantity:
                raise HTTPException(
                    status_code=400,
                    detail=f"Insufficient stock for {product.name}. Available: {product.stock}",
                )

        order = Order(
            customer_name=payload.customer_name,
            customer_email=str(payload.customer_email),
            status=OrderStatus.PLACED.value,
            total_amount=Decimal("0.00"),
        )
        total = Decimal("0.00")
        for requested in payload.items:
            product = product_by_id[requested.product_id]
            subtotal = product.price * requested.quantity
            total += subtotal
            product.stock -= requested.quantity
            order.items.append(OrderItem(
                product_id=product.id,
                product_name=product.name,
                quantity=requested.quantity,
                unit_price=product.price,
                subtotal=subtotal,
            ))
        order.total_amount = total
        db.add(order)
        db.commit()
        db.refresh(order)
        return order
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@app.get("/orders", response_model=list[OrderOut])
def list_orders(db: Session = Depends(get_db)):
    return db.scalars(select(Order).order_by(Order.id)).all()


@app.get("/orders/{order_id}", response_model=OrderOut)
def get_order(order_id: int, db: Session = Depends(get_db)):
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


@app.put("/orders/{order_id}/status", response_model=OrderOut)
def update_order_status(order_id: int, payload: StatusUpdate, db: Session = Depends(get_db)):
    try:
        order = db.scalars(select(Order).where(Order.id == order_id).with_for_update()).first()
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found")
        transitions = {
            OrderStatus.PLACED.value: OrderStatus.PROCESSING.value,
            OrderStatus.PROCESSING.value: OrderStatus.SHIPPED.value,
            OrderStatus.SHIPPED.value: OrderStatus.DELIVERED.value,
        }
        expected = transitions.get(order.status)
        if payload.status.value != expected:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot change status from {order.status} to {payload.status.value}. Next allowed: {expected or 'none (order delivered)'}",
            )
        order.status = payload.status.value
        db.commit()
        db.refresh(order)
        return order
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise

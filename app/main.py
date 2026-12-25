import asyncio
import time
import uuid
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from app.logging_config import setup_logger
from app.metrics import HTTP_DURATION, HTTP_REQUESTS, ORDERS_CREATED, ORDERS_IN_PROGRESS

PRICES = {"espresso": 150, "cappuccino": 220, "tea": 120}
PAYMENT_SECONDS = 0.2

logger = setup_logger()
app = FastAPI(title="Сервис заказов кофейни")
orders: dict[str, dict] = {}  # заказы хранятся в памяти процесса


class OrderIn(BaseModel):
    drink: Literal["espresso", "cappuccino", "tea"]
    quantity: int = Field(ge=1, le=10, strict=True)


class OrderOut(BaseModel):
    id: str
    drink: str
    quantity: int
    total: int
    status: str


async def pay(order_id: str, amount: int) -> None:
    """Имитация оплаты: 200 мс, всегда успешно."""
    await asyncio.sleep(PAYMENT_SECONDS)


@app.middleware("http")
async def collect_metrics(request: Request, call_next):
    if request.url.path in ("/metrics", "/health"):
        return await call_next(request)

    start = time.perf_counter()
    status = 500  # останется, если обработчик упадет с исключением
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        # шаблон маршрута, а не фактический адрес с order_id
        route = request.scope.get("route")
        path = route.path if route else "unmatched"
        HTTP_REQUESTS.labels(request.method, path, str(status)).inc()
        HTTP_DURATION.labels(request.method, path).observe(time.perf_counter() - start)


@app.post("/orders", status_code=201, response_model=OrderOut)
async def create_order(data: OrderIn):
    order_id = str(uuid.uuid4())  # создается до начала оплаты
    total = PRICES[data.drink] * data.quantity
    await pay(order_id, total)
    order = {
        "id": order_id,
        "drink": data.drink,
        "quantity": data.quantity,
        "total": total,
        "status": "in_progress",
    }
    orders[order_id] = order
    ORDERS_CREATED.labels(data.drink).inc()
    ORDERS_IN_PROGRESS.inc()
    logger.info("order_created", extra={"order_id": order_id})
    return order


@app.post("/orders/{order_id}/complete", response_model=OrderOut)
async def complete_order(order_id: str):
    order = orders.get(order_id)
    if order is None:
        raise HTTPException(404, "Заказ не найден")
    if order["status"] == "completed":
        raise HTTPException(409, "Заказ уже выполнен")
    order["status"] = "completed"
    ORDERS_IN_PROGRESS.dec()
    logger.info("order_completed", extra={"order_id": order_id})
    return order


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

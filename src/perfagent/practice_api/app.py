"""The practice shop API: a realistic target to prove and demo PerfAgent safely.

It behaves like a real shop backend: sign-in with expiring tokens, field validation,
duplicate checks, IDs that later requests must reuse, an idempotency key on orders,
an order that finishes in the background, a file upload, a per-user rate limit, and
latency that grows once more requests are in flight than its capacity.

Run it locally (never expose it):

    uv run python -m perfagent.practice_api            # http://127.0.0.1:8010

Everything is in memory and resets on restart or POST /practice/reset. All handlers
are async and run on one event loop, so the shared state needs no locks.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import random
import re
import secrets
import time
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import unquote
from xml.sax.saxutils import escape as xml_escape

from fastapi import (
    FastAPI,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field, field_validator, model_validator

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
CATEGORIES = ["shoes", "shirts", "bags", "watches", "books"]
USER_PASSWORD = "Practice-123"
# OAuth2 client credentials for a service account (POST /oauth/token).
CLIENT_ID = "practice-client"
CLIENT_SECRET = "Practice-client-secret"
SERVICE_EMAIL = "service@practice.test"


@dataclass
class Settings:
    token_seconds: int = 900
    client_token_seconds: int = 900  # lifetime of client-credentials tokens
    capacity: int = 40  # requests in flight before waiting time grows
    base_ms: float = 15.0  # time for an ordinary request
    order_ms: float = 45.0  # placing an order does more work
    queue_ms_per_request: float = 6.0
    search_per_second: int = 20


@dataclass
class State:
    settings: Settings = field(default_factory=Settings)
    users: dict[str, dict] = field(default_factory=dict)  # email -> user
    tokens: dict[str, tuple[str, float]] = field(default_factory=dict)  # access -> (email, expires)
    refresh: dict[str, str] = field(default_factory=dict)  # refresh -> email
    products: dict[int, dict] = field(default_factory=dict)
    carts: dict[str, dict] = field(default_factory=dict)
    orders: dict[str, dict] = field(default_factory=dict)
    idempotency: dict[tuple[str, str], tuple[str, str]] = field(
        default_factory=dict
    )  # (email, key) -> (body hash, order id)
    search_hits: dict[str, list[float]] = field(default_factory=dict)
    in_flight: int = 0
    peak_in_flight: int = 0
    responses: dict[str, int] = field(default_factory=dict)  # "POST /orders 201" -> count
    created: dict[str, int] = field(default_factory=dict)
    accounts_signed_in: set[str] = field(default_factory=set)
    web_sessions: dict[str, dict] = field(default_factory=dict)  # browser cookie -> {email, cart}
    web_orders: dict[str, dict] = field(default_factory=dict)  # orders placed in the browser journey


def _seed(state: State) -> None:
    rng = random.Random(7)
    for pid in range(1, 51):
        state.products[pid] = {
            "id": pid,
            "name": f"Practice item {pid}",
            "category": CATEGORIES[pid % 5],
            "price": round(rng.uniform(5, 250), 2),
            "stock": 0 if pid % 17 == 0 else 1_000_000,
        }
    state.users[SERVICE_EMAIL] = {
        "id": "svc001",
        "email": SERVICE_EMAIL,
        "name": "Practice service client",
        "password": secrets.token_urlsafe(16),  # signs in only by client credentials
    }
    for n in range(1, 201):
        email = f"user{n:03d}@practice.test"
        state.users[email] = {
            "id": f"u{n:03d}",
            "email": email,
            "name": f"Practice User {n}",
            "password": USER_PASSWORD,
        }


STATE = State()
_seed(STATE)

app = FastAPI(
    title="PerfAgent practice shop API",
    version="1.0",
    description="A realistic shop backend for trying PerfAgent safely. Local use only.",
)


# ---------------------------------------------------------------- behaviour under load
def _route_label(request: Request) -> str:
    route = request.scope.get("route")
    return f"{request.method} {getattr(route, 'path', request.url.path)}"


def wait_ms(state: State, method: str, path: str) -> float:
    """Working time for one request: a base time, plus queueing once past capacity."""
    if path.startswith(("/practice/", "/openapi", "/docs", "/health")):
        return 0.0
    s = state.settings
    base = s.order_ms if (method, path) == ("POST", "/orders") else s.base_ms
    return base + max(0, state.in_flight - s.capacity) * s.queue_ms_per_request


@app.middleware("http")
async def load_model(request: Request, call_next):
    state = STATE
    state.in_flight += 1
    state.peak_in_flight = max(state.peak_in_flight, state.in_flight)
    try:
        wait = wait_ms(state, request.method, request.url.path)
        if wait:
            await asyncio.sleep(wait * random.uniform(0.9, 1.1) / 1000)
        response = await call_next(request)
    finally:
        state.in_flight -= 1
    key = f"{_route_label(request)} {response.status_code}"
    state.responses[key] = state.responses.get(key, 0) + 1
    return response


def _count(name: str) -> None:
    STATE.created[name] = STATE.created.get(name, 0) + 1


def _user(authorization: str | None) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Send 'Authorization: Bearer <access_token>' from /auth/login.")
    found = STATE.tokens.get(authorization[7:])
    if not found:
        raise HTTPException(401, "Unknown token. Sign in again.")
    email, expires = found
    if time.time() > expires:
        raise HTTPException(401, "Token expired. Use /auth/refresh or sign in again.")
    return STATE.users[email]


def _issue(email: str) -> dict:
    access, refresh = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    STATE.tokens[access] = (email, time.time() + STATE.settings.token_seconds)
    STATE.refresh[refresh] = email
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "Bearer",
        "expires_in": STATE.settings.token_seconds,
    }


# ---------------------------------------------------------------- accounts
class SignupIn(BaseModel):
    email: str = Field(max_length=120, json_schema_extra={"format": "email"}, examples=["new.user@practice.test"])
    password: str = Field(min_length=8, max_length=64, examples=["Practice-123"])
    name: str = Field(min_length=1, max_length=80, examples=["New User"])

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        if not EMAIL.match(value):
            raise ValueError("Enter a valid email address.")
        return value.lower()


class LoginIn(BaseModel):
    email: str = Field(max_length=120, examples=["user001@practice.test"])
    password: str = Field(max_length=64, examples=["Practice-123"])


class RefreshIn(BaseModel):
    refresh_token: str


@app.post("/auth/signup", status_code=201, tags=["Accounts"])
async def signup(body: SignupIn) -> dict:
    """Create an account. The email must not be in use."""
    if body.email in STATE.users:
        raise HTTPException(409, "An account with this email already exists.")
    user = {
        "id": "u" + secrets.token_hex(4),
        "email": body.email,
        "name": body.name,
        "password": body.password,
    }
    STATE.users[body.email] = user
    _count("signups")
    return {"id": user["id"], "email": user["email"], "name": user["name"]}


@app.post("/auth/login", tags=["Accounts"])
async def login(body: LoginIn) -> dict:
    """Sign in and receive an access token (expires) and a refresh token."""
    user = STATE.users.get(body.email.lower())
    if not user or user["password"] != body.password:
        raise HTTPException(401, "Email or password is wrong.")
    _count("logins")
    STATE.accounts_signed_in.add(user["email"])
    return _issue(user["email"])


@app.post("/auth/refresh", tags=["Accounts"])
async def refresh(body: RefreshIn) -> dict:
    """Swap a refresh token for a new access token. Each refresh token works once."""
    email = STATE.refresh.pop(body.refresh_token, None)
    if email is None:
        raise HTTPException(401, "Unknown or used refresh token.")
    return _issue(email)


@app.post("/oauth/token", tags=["Accounts"])
async def oauth_token(request: Request) -> dict:
    """OAuth2 client credentials: send grant_type=client_credentials with client_id and
    client_secret as form fields or in an HTTP Basic header. Tokens expire; ask again."""
    form = await request.form()
    client_id, secret = form.get("client_id"), form.get("client_secret")
    basic = request.headers.get("authorization", "")
    if basic.startswith("Basic "):
        try:
            client_id, _, secret = base64.b64decode(basic[6:]).decode().partition(":")
            client_id, secret = unquote(client_id), unquote(secret)
        except (ValueError, UnicodeDecodeError):
            client_id = secret = None
    if form.get("grant_type") != "client_credentials":
        return JSONResponse({"error": "unsupported_grant_type"}, status_code=400)
    if client_id != CLIENT_ID or secret != CLIENT_SECRET:
        return JSONResponse({"error": "invalid_client"}, status_code=401)
    _count("client_tokens")
    access = secrets.token_urlsafe(24)
    STATE.tokens[access] = (SERVICE_EMAIL, time.time() + STATE.settings.client_token_seconds)
    return {
        "access_token": access,
        "token_type": "Bearer",
        "expires_in": STATE.settings.client_token_seconds,
    }


@app.get("/me", tags=["Accounts"])
async def me(authorization: str | None = Header(default=None)) -> dict:
    """The signed-in account."""
    user = _user(authorization)
    return {"id": user["id"], "email": user["email"], "name": user["name"]}


# ---------------------------------------------------------------- catalogue
@app.get("/products", tags=["Catalogue"])
async def products(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    category: str | None = Query(None),
) -> dict:
    """Products, a page at a time."""
    items = [p for p in STATE.products.values() if not category or p["category"] == category]
    start = (page - 1) * size
    chunk = items[start : start + size]
    return {
        "items": [{k: v for k, v in p.items() if k != "stock"} | {"in_stock": p["stock"] > 0} for p in chunk],
        "page": page,
        "size": size,
        "total": len(items),
        "next_page": page + 1 if start + size < len(items) else None,
    }


@app.get("/products/{product_id}", tags=["Catalogue"])
async def product(product_id: int) -> dict:
    """One product."""
    found = STATE.products.get(product_id)
    if not found:
        raise HTTPException(404, "No product with this ID.")
    return {k: v for k, v in found.items() if k != "stock"} | {"in_stock": found["stock"] > 0}


@app.get("/search", tags=["Catalogue"])
async def search(q: str = Query(min_length=2, max_length=50), authorization: str | None = Header(default=None)):
    """Search products by name or category. Signed-in only; rate limited per user."""
    user = _user(authorization)
    now = time.monotonic()
    hits = [t for t in STATE.search_hits.get(user["email"], []) if t > now - 1]
    if len(hits) >= STATE.settings.search_per_second:
        STATE.search_hits[user["email"]] = hits
        return JSONResponse(
            {"detail": "Too many searches. Slow down."},
            status_code=429,
            headers={"Retry-After": "1"},
        )
    STATE.search_hits[user["email"]] = hits + [now]
    term = q.lower()
    found = [p["id"] for p in STATE.products.values() if term in p["name"].lower() or term in p["category"]]
    return {"query": q, "product_ids": found[:20], "total": len(found)}


# ---------------------------------------------------------------- cart
class CartItemIn(BaseModel):
    product_id: int = Field(ge=1, examples=[3])
    quantity: int = Field(ge=1, le=10, examples=[2])


def _cart(cart_id: str, user: dict) -> dict:
    cart = STATE.carts.get(cart_id)
    if not cart or cart["owner"] != user["email"]:
        raise HTTPException(404, "No cart with this ID for your account.")
    return cart


def _cart_view(cart: dict) -> dict:
    return {
        "id": cart["id"],
        "items": cart["items"],
        "total": round(sum(i["line_total"] for i in cart["items"]), 2),
    }


@app.post("/carts", status_code=201, tags=["Cart"])
async def new_cart(authorization: str | None = Header(default=None)) -> dict:
    """Start an empty cart. Later requests use its id."""
    user = _user(authorization)
    cart = {"id": "c" + secrets.token_hex(6), "owner": user["email"], "items": []}
    STATE.carts[cart["id"]] = cart
    _count("carts")
    return _cart_view(cart)


@app.post("/carts/{cart_id}/items", status_code=201, tags=["Cart"])
async def add_item(cart_id: str, body: CartItemIn, authorization: str | None = Header(default=None)) -> dict:
    """Add a product to the cart. Quantity 1 to 10; the product must be in stock."""
    cart = _cart(cart_id, _user(authorization))
    found = STATE.products.get(body.product_id)
    if not found:
        raise HTTPException(422, [{"loc": ["body", "product_id"], "msg": "No product with this ID."}])
    if found["stock"] < body.quantity:
        raise HTTPException(422, [{"loc": ["body", "product_id"], "msg": "Out of stock."}])
    cart["items"].append(
        {
            "product_id": found["id"],
            "quantity": body.quantity,
            "unit_price": found["price"],
            "line_total": round(found["price"] * body.quantity, 2),
        }
    )
    return _cart_view(cart)


@app.get("/carts/{cart_id}", tags=["Cart"])
async def get_cart(cart_id: str, authorization: str | None = Header(default=None)) -> dict:
    """One of your carts."""
    return _cart_view(_cart(cart_id, _user(authorization)))


# ---------------------------------------------------------------- orders
class Address(BaseModel):
    line1: str = Field(min_length=3, max_length=120, examples=["12 MG Road"])
    city: str = Field(min_length=2, max_length=60, examples=["Bengaluru"])
    postcode: str = Field(pattern=r"^[0-9]{6}$", examples=["560001"])
    country: Literal["IN", "US", "GB", "DE", "SG"] = "IN"


class Shipping(BaseModel):
    name: str = Field(min_length=1, max_length=80, examples=["Practice User"])
    address: Address


class Payment(BaseModel):
    method: Literal["card", "upi", "cod"]
    card_last4: str | None = Field(default=None, pattern=r"^[0-9]{4}$", examples=["4242"])

    @model_validator(mode="after")
    def card_details(self):
        if self.method == "card" and not self.card_last4:
            raise ValueError("card_last4 is required when paying by card.")
        if self.method != "card" and self.card_last4:
            raise ValueError("card_last4 is only for card payments.")
        return self


class OrderIn(BaseModel):
    cart_id: str = Field(min_length=2, examples=["c0123456789ab"])
    shipping: Shipping
    payment: Payment
    note: str | None = Field(default=None, max_length=200)


def _status(order: dict) -> str:
    age = time.time() - order["created"]
    return "completed" if age >= 2 else "processing" if age >= 0.5 else "pending"


def _order_view(order: dict) -> dict:
    return {k: v for k, v in order.items() if k not in ("owner", "created")} | {"status": _status(order)}


@app.post("/orders", status_code=201, tags=["Orders"])
async def place_order(
    body: OrderIn,
    request: Request,
    authorization: str | None = Header(default=None),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """Place an order from a cart. Send a unique Idempotency-Key header per order."""
    user = _user(authorization)
    if not idempotency_key or not 8 <= len(idempotency_key) <= 100:
        raise HTTPException(400, "Send an Idempotency-Key header (8 to 100 characters), unique per order.")
    digest = hashlib.sha256(json.dumps(body.model_dump(), sort_keys=True).encode()).hexdigest()
    earlier = STATE.idempotency.get((user["email"], idempotency_key))
    if earlier:
        if earlier[0] != digest:
            raise HTTPException(409, "This Idempotency-Key was already used for a different order.")
        return JSONResponse(_order_view(STATE.orders[earlier[1]]), status_code=200)
    cart = _cart(body.cart_id, user)
    if not cart["items"]:
        raise HTTPException(409, "The cart is empty. Add an item first.")
    order = {
        "id": "o" + secrets.token_hex(6),
        "owner": user["email"],
        "created": time.time(),
        "items": list(cart["items"]),
        "total": _cart_view(cart)["total"],
        "shipping": body.shipping.model_dump(),
        "payment_method": body.payment.method,
    }
    STATE.orders[order["id"]] = order
    STATE.idempotency[(user["email"], idempotency_key)] = (digest, order["id"])
    _count("orders")
    return _order_view(order)


@app.get("/orders/{order_id}", tags=["Orders"])
async def get_order(order_id: str, authorization: str | None = Header(default=None)) -> dict:
    """One of your orders. Status moves pending → processing → completed in about two seconds."""
    user = _user(authorization)
    order = STATE.orders.get(order_id)
    if not order or order["owner"] != user["email"]:
        raise HTTPException(404, "No order with this ID for your account.")
    return _order_view(order)


@app.post("/orders/{order_id}/receipt", status_code=201, tags=["Orders"])
async def upload_receipt(
    order_id: str,
    file: UploadFile,
    note: str | None = Form(default=None, max_length=200),
    authorization: str | None = Header(default=None),
) -> dict:
    """Attach a receipt: PNG, JPEG or PDF, at most 1 MB (multipart field 'file'),
    with an optional text field 'note'."""
    user = _user(authorization)
    order = STATE.orders.get(order_id)
    if not order or order["owner"] != user["email"]:
        raise HTTPException(404, "No order with this ID for your account.")
    if file.content_type not in {"image/png", "image/jpeg", "application/pdf"}:
        raise HTTPException(415, "Send a PNG, JPEG or PDF file.")
    data = await file.read(1_048_577)
    if len(data) > 1_048_576:
        raise HTTPException(413, "The file is larger than 1 MB.")
    _count("receipts")
    if note:
        _count("receipt_notes")
    return {"order_id": order_id, "filename": file.filename, "bytes": len(data), "note": note}


_XML_FIELD = re.compile(r"<(postcode|weight_kg)>\s*([^<]{1,20}?)\s*</\1>")


_QUOTE_EXAMPLE = "<quote><postcode>560001</postcode><weight_kg>2</weight_kg></quote>"


@app.post(
    "/shipping/quote",
    tags=["Shipping"],
    response_class=Response,
    # Kept out of the OpenAPI file: exploration and imports send JSON, and the XML quote
    # is there to prove raw bodies (tests/test_practice_api_acceptance.py).
    include_in_schema=False,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/xml": {"schema": {"type": "string"}, "example": _QUOTE_EXAMPLE}},
        }
    },
)
async def shipping_quote(request: Request) -> Response:
    """A legacy carrier's XML quote: send
    `<quote><postcode>560001</postcode><weight_kg>2</weight_kg></quote>` as application/xml."""
    if request.headers.get("content-type", "").split(";")[0].strip() not in {"application/xml", "text/xml"}:
        raise HTTPException(415, "Send the quote as application/xml.")
    text = (await request.body())[:10_000].decode("utf-8", "replace")
    fields = dict(_XML_FIELD.findall(text))
    try:
        weight = float(fields["weight_kg"])
        postcode = fields["postcode"]
    except (KeyError, ValueError):
        return Response("<error>Send postcode and weight_kg.</error>", status_code=422, media_type="application/xml")
    if not (re.fullmatch(r"\d{6}", postcode) and 0 < weight <= 50):
        return Response(
            "<error>Postcode must be 6 digits and weight 0-50 kg.</error>",
            status_code=422,
            media_type="application/xml",
        )
    _count("shipping_quotes")
    price = round(40 + weight * 12.5, 2)
    return Response(
        f"<quote><postcode>{xml_escape(postcode)}</postcode><price>{price}</price><currency>INR</currency></quote>",
        media_type="application/xml",
    )


# ---------------------------------------------------------------- practice helpers
@app.get("/practice/users.csv", tags=["Practice helpers"], response_class=PlainTextResponse)
async def users_csv() -> str:
    """The 200 ready-made accounts, as a CSV data file for tests."""
    return "email,password\n" + "".join(f"user{n:03d}@practice.test,{USER_PASSWORD}\n" for n in range(1, 201))


@app.get("/practice/prices.proto", response_class=PlainTextResponse, include_in_schema=False)
async def prices_proto() -> str:
    """The practice gRPC service's .proto file, for gRPC steps when reflection is off."""
    from perfagent.practice_api.grpc_prices import PRICES_PROTO

    return PRICES_PROTO


@app.get("/practice/stats", tags=["Practice helpers"])
async def stats() -> dict:
    """What the server actually received and created since the last reset."""
    return {
        "responses": dict(sorted(STATE.responses.items())),
        "created": dict(STATE.created),
        "accounts_signed_in": len(STATE.accounts_signed_in),
        "peak_in_flight": STATE.peak_in_flight,
        "capacity": STATE.settings.capacity,
    }


# ---------------------------------------------------------------- live prices (WebSocket practice)
_WS_LIMIT = 500  # open sessions at most
_WS_MAX_SECONDS = 120
_WS_MAX_MESSAGE = 65_536
_ws_open = 0


@app.websocket("/ws/prices")
async def ws_prices(socket: WebSocket) -> None:
    """Live prices: {"type":"subscribe","symbol":"AAA"} gets {"type":"subscribed",...}; anything else
    is echoed. A tick for the subscribed symbol arrives every 500 ms. Sessions end after 120 s."""
    global _ws_open
    if _ws_open >= _WS_LIMIT:
        await socket.close(code=1013)
        return
    await socket.accept()
    _ws_open += 1
    symbol = ["AAA"]
    rng = random.Random()

    async def ticks() -> None:
        while True:
            await asyncio.sleep(0.5)
            await socket.send_json({"type": "tick", "symbol": symbol[0], "price": round(rng.uniform(90, 110), 2)})

    ticker = asyncio.create_task(ticks())
    started = time.monotonic()
    try:
        while (left := _WS_MAX_SECONDS - (time.monotonic() - started)) > 0:
            try:
                text = await asyncio.wait_for(socket.receive_text(), timeout=left)
            except TimeoutError:
                break
            if len(text) > _WS_MAX_MESSAGE:
                await socket.close(code=1009)
                return
            try:
                message = json.loads(text)
            except ValueError:
                message = None
            if isinstance(message, dict) and message.get("type") == "subscribe":
                symbol[0] = str(message.get("symbol") or "AAA")[:12]
                await socket.send_json({"type": "subscribed", "symbol": symbol[0]})
            else:
                await socket.send_text(text)
        await socket.close()
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        ticker.cancel()
        _ws_open -= 1


@app.post("/practice/reset", tags=["Practice helpers"])
async def reset() -> dict:
    """Forget everything created since start-up and restore the seeded data."""
    settings = STATE.settings
    STATE.__init__(settings=settings)
    _seed(STATE)
    return {"reset": True}


# ---------------------------------------------------------------- shop pages (page speed practice)
_PAGE_STYLE = (
    "body{font:16px/1.5 system-ui,sans-serif;margin:0;color:#1d2433;background:#f6f7fb}"
    "header{background:#1f2a44;color:#fff;padding:16px 24px}main{padding:24px;max-width:960px;margin:auto}"
    "ul{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:12px;padding:0;list-style:none}"
    "li{background:#fff;border:1px solid #dde1ea;border-radius:8px;padding:12px}a{color:#1f5fbf}"
    "form.panel{display:grid;gap:12px;max-width:360px}label{display:grid;gap:4px;font-weight:600}"
    "input{font:inherit;padding:8px;border:1px solid #b9c0cf;border-radius:6px}"
    "button{font:inherit;padding:8px 16px;border:0;border-radius:6px;background:#1f5fbf;color:#fff;cursor:pointer}"
    ".error{color:#a12a2a}"
)
SESSION_COOKIE = "practice_session"


def _page(title: str, body: str) -> HTMLResponse:
    return HTMLResponse(
        f"<!doctype html><html lang='en'><head><meta charset='utf-8'><title>{xml_escape(title)}</title>"
        f"<meta name='viewport' content='width=device-width,initial-scale=1'><style>{_PAGE_STYLE}</style></head>"
        f"<body><header>Practice shop</header><main>{body}</main></body></html>"
    )


@app.get("/shop", response_class=HTMLResponse, include_in_schema=False)
async def shop_page() -> HTMLResponse:
    """A product list page, for page speed checks in a browser."""
    items = "".join(
        f"<li><a href='/shop/{p['id']}'>{xml_escape(p['name'])}</a><br>{xml_escape(p['category'])}</li>"
        for p in list(STATE.products.values())[:24]
    )
    return _page("Practice shop", f"<h1>Products</h1><ul>{items}</ul>")


# A browser journey to practise on: sign in, search, add to cart, check out (cookie session).
def _web_session(request: Request) -> dict | None:
    return STATE.web_sessions.get(request.cookies.get(SESSION_COOKIE, ""))


def _to(path: str) -> Response:
    return Response(status_code=303, headers={"Location": path})


def _login_form(error: str = "") -> str:
    note = f"<p class='error' role='alert'>{xml_escape(error)}</p>" if error else ""
    return (
        f"<h1>Sign in</h1>{note}<form class='panel' method='post' action='/shop/login'>"
        "<label for='email'>Email<input id='email' name='email' type='email' autocomplete='username' required></label>"
        "<label for='password'>Password<input id='password' name='password' type='password' "
        "autocomplete='current-password' required></label>"
        "<button type='submit'>Sign in</button></form>"
    )


@app.get("/shop/login", response_class=HTMLResponse, include_in_schema=False)
async def shop_login_page() -> HTMLResponse:
    """The sign-in page of the practice browser journey."""
    return _page("Sign in", _login_form())


@app.post("/shop/login", include_in_schema=False)
async def shop_login(email: str = Form(max_length=120), password: str = Form(max_length=64)) -> Response:
    user = STATE.users.get(email.strip().lower())
    if not user or user["password"] != password:
        page = _page("Sign in", _login_form("Email or password is wrong."))
        page.status_code = 401
        return page
    token = secrets.token_urlsafe(24)
    STATE.web_sessions[token] = {"email": user["email"], "cart": {}}
    STATE.accounts_signed_in.add(user["email"])
    _count("browser_logins")
    response = _to("/shop/search")
    response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax", path="/shop")
    return response


@app.get("/shop/search", response_class=HTMLResponse, include_in_schema=False)
async def shop_search(request: Request, q: str = Query(default="", max_length=50)) -> Response:
    """Search products by name or category; signed-in shoppers only."""
    if _web_session(request) is None:
        return _to("/shop/login")
    term = q.strip().lower()
    found = [p for p in STATE.products.values() if term and (term in p["name"].lower() or term in p["category"])]
    items = "".join(
        f"<li><a href='/shop/{p['id']}'>{xml_escape(p['name'])}</a><br>{p['price']:.2f}"
        f"<form method='post' action='/shop/cart'><input type='hidden' name='product_id' value='{p['id']}'>"
        f"<button type='submit' class='add-to-cart'>Add to cart</button></form></li>"
        for p in found[:12]
    )
    heading = f"Results for {xml_escape(q.strip())}" if term else "Search"
    results = f"<p>{len(found)} found</p><ul>{items}</ul>" if term else ""
    return _page(
        "Search",
        f"<h1>{heading}</h1><form role='search' method='get' action='/shop/search'>"
        f"<label for='q'>Search products<input id='q' name='q' value='{xml_escape(q, {chr(39): '&#39;'})}'></label>"
        "<button type='submit'>Search</button></form>"
        f"{results}<p><a href='/shop/cart' id='cart-link'>Cart</a></p>",
    )


@app.post("/shop/cart", include_in_schema=False)
async def shop_add_to_cart(request: Request, product_id: int = Form(ge=1)) -> Response:
    session = _web_session(request)
    if session is None:
        return _to("/shop/login")
    if product_id not in STATE.products:
        raise HTTPException(404, "No product with this ID.")
    session["cart"][product_id] = min(10, session["cart"].get(product_id, 0) + 1)
    return _to("/shop/cart")


@app.get("/shop/cart", response_class=HTMLResponse, include_in_schema=False)
async def shop_cart(request: Request) -> Response:
    session = _web_session(request)
    if session is None:
        return _to("/shop/login")
    lines = [(STATE.products[pid], qty) for pid, qty in session["cart"].items()]
    total = sum(product["price"] * qty for product, qty in lines)
    items = "".join(f"<li>{xml_escape(product['name'])} × {qty}</li>" for product, qty in lines)
    checkout = (
        "<form method='post' action='/shop/checkout'><button type='submit' id='checkout'>Place order</button></form>"
        if lines
        else "<p>Your cart is empty.</p>"
    )
    return _page("Cart", f"<h1>Cart</h1><ul>{items}</ul><p id='total'>Total {total:.2f}</p>{checkout}")


@app.post("/shop/checkout", include_in_schema=False)
async def shop_checkout(request: Request) -> Response:
    session = _web_session(request)
    if session is None:
        return _to("/shop/login")
    if not session["cart"]:
        return _to("/shop/cart")
    order_id = "o" + secrets.token_hex(4)
    items = [{"product_id": pid, "quantity": qty} for pid, qty in session["cart"].items()]
    STATE.web_orders[order_id] = {"id": order_id, "owner": session["email"], "items": items}
    session["cart"] = {}
    _count("browser_orders")
    return _to(f"/shop/orders/{order_id}")


@app.get("/shop/orders/{order_id}", response_class=HTMLResponse, include_in_schema=False)
async def shop_order(request: Request, order_id: str) -> Response:
    session = _web_session(request)
    order = STATE.web_orders.get(order_id)
    if session is None or not order or order["owner"] != session["email"]:
        raise HTTPException(404, "No order with this ID for your account.")
    return _page("Order placed", f"<h1>Order placed</h1><p id='order-id'>Order {xml_escape(order_id)}</p>")


@app.get("/shop/{product_id}", response_class=HTMLResponse, include_in_schema=False)
async def product_page(product_id: int) -> HTMLResponse:
    """One product's page, for page speed checks in a browser."""
    found = STATE.products.get(product_id)
    if not found:
        raise HTTPException(404, "No product with this ID.")
    stock = "In stock" if found["stock"] > 0 else "Out of stock"
    return _page(
        found["name"],
        f"<h1>{xml_escape(found['name'])}</h1><p>{xml_escape(found['category'])} · {stock}</p>"
        "<p><a href='/shop'>All products</a></p>",
    )


@app.get("/health", tags=["Practice helpers"])
async def health() -> dict:
    return {"ok": True}

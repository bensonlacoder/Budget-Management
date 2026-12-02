"""The web API the desktop app calls. Every reply is JSON with a "result" field holding a
LocalAccounts::Result name, plus any data.

Routes under /me need `Authorization: Bearer <token>` from sign-in. The account always
comes from that token, so one user can never read or change another user's data by
sending a different ID.
"""

import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Annotated, List, Optional

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import accounts, codes, config, db, friends, money, rules, security
from .results import STORAGE_ERROR, SUCCESS, TOO_MANY_ATTEMPTS

log = logging.getLogger(__name__)

# Generous limits that only stop absurd requests; the real rules are in rules.py.
Text = Annotated[Optional[str], Field(default=None, max_length=2000)]


class BodySizeLimit:
    """Refuses request bodies over config.MAX_BODY_BYTES, even without a Content-Length."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        for name, value in scope.get("headers", []):
            if name == b"content-length" and value.isdigit() \
                    and int(value) > config.MAX_BODY_BYTES:
                return await _too_large(send)
        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > config.MAX_BODY_BYTES:
                    raise HTTPException(status_code=413)
            return message

        return await self.app(scope, limited_receive, send)


async def _too_large(send):
    await send({"type": "http.response.start", "status": 413,
                "headers": [(b"content-type", b"application/json")]})
    await send({"type": "http.response.body", "body": b'{"result":"StorageError"}'})


@asynccontextmanager
async def _lifespan(_app):
    if db._engine is None:  # Tests connect their own database first.
        db.init(config.DATABASE_URL)
    yield


app = FastAPI(title="Dining Points Budget server", version="1.0", lifespan=_lifespan)
app.add_middleware(BodySizeLimit)


@app.exception_handler(RequestValidationError)
async def _bad_request(_request, _error):
    return JSONResponse({"result": STORAGE_ERROR}, status_code=400)


@app.exception_handler(HTTPException)
async def _http_error(_request, error: HTTPException):
    return JSONResponse({"result": STORAGE_ERROR}, status_code=error.status_code)


@app.exception_handler(Exception)
async def _server_error(_request, error: Exception):
    # Logged for the team; the reply never includes details.
    log.exception("Unhandled error", exc_info=error)
    return JSONResponse({"result": STORAGE_ERROR}, status_code=500)


def reply(result: str, **data) -> JSONResponse:
    return JSONResponse({"result": result, **data})


def too_many() -> JSONResponse:
    return JSONResponse({"result": TOO_MANY_ATTEMPTS}, status_code=429)


def client_ip(request: Request) -> str:
    """The caller's address, for per-address rate limits. On Render every request comes
    through Render's proxy, which adds the real address as the last X-Forwarded-For
    entry. Earlier entries come from the caller and could be faked, so only the last one
    is trusted, and only when TRUST_PROXY is set."""
    if config.TRUST_PROXY:
        forwarded = request.headers.get("x-forwarded-for", "")
        last = forwarded.split(",")[-1].strip()
        if last:
            return last
    return request.client.host if request.client else "unknown"


def today(request: Request):
    return rules.today_for(request.headers.get("x-local-date"))


@dataclass
class Session:
    account: str
    token: str


def signed_in(request: Request) -> Session:
    header = request.headers.get("authorization", "")
    if not header.startswith("Bearer "):
        raise HTTPException(status_code=401)
    token = header[len("Bearer "):].strip()
    if not token or len(token) > 200:
        raise HTTPException(status_code=401)
    account = db.reading(lambda conn: security.account_for_token(conn, token))
    if account is None:
        raise HTTPException(status_code=401)
    return Session(account, token)


SignedIn = Annotated[Session, Depends(signed_in)]


@app.get("/health")
def health():
    return {"ok": True}


# ---- Accounts and sign-in ----

class CreateBody(BaseModel):
    email: Text
    password: Text
    displayName: Text
    diningPlanId: Text


@app.post("/accounts")
def create(body: CreateBody, request: Request):
    if not security.SIGNUPS_PER_IP.allow(client_ip(request)):
        return too_many()
    result, profile = accounts.create(body.email, body.password, body.displayName,
                                      body.diningPlanId, today(request))
    return reply(result, profile=profile)


class Credentials(BaseModel):
    email: Text
    password: Text


def password_attempt_allowed(request: Request, email: Optional[str]) -> bool:
    return security.PASSWORD_PER_IP.allow(client_ip(request)) and \
        security.PASSWORD_PER_EMAIL.allow(rules.normalized_email(email))


@app.post("/sessions")
def sign_in(body: Credentials, request: Request):
    if not password_attempt_allowed(request, body.email):
        return too_many()
    result, session = accounts.sign_in(body.email, body.password)
    return reply(result, **(session or {}))


@app.post("/sessions/code")
def send_sign_in_code(body: Credentials, request: Request):
    if not password_attempt_allowed(request, body.email) \
            or not security.CODES_PER_IP.allow(client_ip(request)):
        return too_many()
    return reply(codes.send_sign_in_code(body.email, body.password))


class FinishSignInBody(Credentials):
    code: Text


@app.post("/sessions/finish")
def finish_sign_in(body: FinishSignInBody, request: Request):
    if not password_attempt_allowed(request, body.email) \
            or not security.CODE_CHECKS_PER_IP.allow(client_ip(request)):
        return too_many()
    result, session = codes.finish_sign_in(body.email, body.password, body.code)
    return reply(result, **(session or {}))


@app.delete("/sessions/current")
def sign_out(session: SignedIn):
    def work(conn):
        security.end_session(conn, session.token)
        return SUCCESS, None

    return reply(db.in_transaction(work)[0])


# ---- Email codes ----

class EmailBody(BaseModel):
    email: Text


class CodeBody(EmailBody):
    code: Text


class ResetBody(CodeBody):
    newPassword: Text


@app.post("/codes/verify/send")
def send_verification_code(body: EmailBody, request: Request):
    if not security.CODES_PER_IP.allow(client_ip(request)):
        return too_many()
    return reply(codes.send_verification_code(body.email))


@app.post("/codes/verify")
def verify_email(body: CodeBody, request: Request):
    if not security.CODE_CHECKS_PER_IP.allow(client_ip(request)):
        return too_many()
    return reply(codes.verify_email(body.email, body.code))


@app.post("/codes/verify/cancel")
def cancel_sign_up(body: EmailBody, request: Request):
    if not security.SIGNUPS_PER_IP.allow(client_ip(request)):
        return too_many()
    codes.cancel_sign_up(body.email)
    return reply(SUCCESS)


@app.post("/codes/reset/send")
def send_password_reset_code(body: EmailBody, request: Request):
    if not security.CODES_PER_IP.allow(client_ip(request)):
        return too_many()
    return reply(codes.send_password_reset_code(body.email))


@app.post("/codes/reset")
def reset_password(body: ResetBody, request: Request):
    if not security.CODE_CHECKS_PER_IP.allow(client_ip(request)):
        return too_many()
    return reply(codes.reset_password(body.email, body.code, body.newPassword))


# ---- Profile ----

@app.get("/me")
def load_profile(session: SignedIn):
    profile = accounts.load_profile(session.account)
    return reply(SUCCESS if profile else STORAGE_ERROR, profile=profile)


class ProfileBody(BaseModel):
    displayName: Text
    email: Text


@app.put("/me")
def update_profile(body: ProfileBody, session: SignedIn):
    return reply(accounts.update_profile(session.account, body.displayName, body.email))


class PasswordBody(BaseModel):
    currentPassword: Text
    newPassword: Text


@app.post("/me/password")
def change_password(body: PasswordBody, session: SignedIn, request: Request):
    if not password_attempt_allowed(request, session.account):
        return too_many()
    return reply(accounts.change_password(session.account, body.currentPassword,
                                          body.newPassword, session.token))


class DeleteAccountBody(BaseModel):
    password: Text


@app.post("/me/delete")
def delete_account(body: DeleteAccountBody, session: SignedIn, request: Request):
    # POST, not DELETE, because the app's DELETE requests carry no body.
    if not password_attempt_allowed(request, session.account):
        return too_many()
    return reply(accounts.delete_account(session.account, body.password))


class TwoStepBody(BaseModel):
    enabled: bool = False


@app.put("/me/two-step")
def set_two_step(body: TwoStepBody, session: SignedIn):
    return reply(accounts.set_two_step(session.account, body.enabled))


# ---- Balance and days left ----

class SaveBalanceBody(BaseModel):
    previous: Optional[float] = None
    next: Optional[float] = None


@app.post("/me/balance")
def save_balance(body: SaveBalanceBody, session: SignedIn):
    saved = money.save_balance(session.account, body.previous, body.next)
    return reply(SUCCESS if saved else STORAGE_ERROR)


class CorrectionBody(BaseModel):
    mode: Text
    amount: Optional[float] = None


@app.post("/me/balance/corrections")
def correct_balance(body: CorrectionBody, session: SignedIn, request: Request):
    result, balance = money.correct_balance(session.account, body.mode, body.amount,
                                            today(request))
    return reply(result, newBalance=balance)


class DaysBody(BaseModel):
    days: Optional[int] = None
    countedOn: Text


@app.put("/me/days")
def save_remaining_days(body: DaysBody, session: SignedIn):
    saved = money.save_remaining_days(session.account, body.days, body.countedOn)
    return reply(SUCCESS if saved else STORAGE_ERROR)


@app.delete("/me/days")
def clear_days_correction(session: SignedIn, request: Request):
    return reply(money.clear_days_correction(session.account, today(request)))


# ---- Purchases, refunds and history ----

class PurchaseBody(BaseModel):
    date: Text
    location: Text
    item: Text
    points: Optional[float] = None


@app.get("/me/purchases")
def load_purchases(session: SignedIn):
    return reply(SUCCESS, purchases=money.load_purchases(session.account))


@app.post("/me/purchases")
def record_purchase(body: PurchaseBody, session: SignedIn, request: Request):
    result, balance = money.record_purchase(session.account, body.date, body.location,
                                            body.item, body.points, today(request))
    return reply(result, newBalance=balance)


@app.put("/me/purchases/{purchase_id}")
def edit_purchase(purchase_id: str, body: PurchaseBody, session: SignedIn, request: Request):
    result, balance = money.edit_purchase(session.account, purchase_id, body.date,
                                          body.location, body.item, body.points, today(request))
    return reply(result, newBalance=balance)


@app.delete("/me/purchases/{purchase_id}")
def remove_purchase(purchase_id: str, session: SignedIn):
    result, balance = money.remove_purchase(session.account, purchase_id)
    return reply(result, newBalance=balance)


class RefundBody(BaseModel):
    date: Text
    points: Optional[float] = None
    purchaseId: Text
    note: Text


@app.post("/me/refunds")
def record_refund(body: RefundBody, session: SignedIn, request: Request):
    result, balance = money.record_refund(session.account, body.date, body.points,
                                          body.purchaseId, body.note, today(request))
    return reply(result, newBalance=balance)


@app.put("/me/refunds/{refund_id}")
def edit_refund(refund_id: str, body: RefundBody, session: SignedIn, request: Request):
    result, balance = money.edit_refund(session.account, refund_id, body.date, body.points,
                                        body.purchaseId, body.note, today(request))
    return reply(result, newBalance=balance)


@app.delete("/me/refunds/{refund_id}")
def remove_refund(refund_id: str, session: SignedIn):
    result, balance = money.remove_refund(session.account, refund_id)
    return reply(result, newBalance=balance)


@app.get("/me/history")
def load_history(session: SignedIn):
    return reply(SUCCESS, history=money.load_history(session.account))


@app.get("/me/last-updated")
def load_last_updated(session: SignedIn):
    last_updated = money.load_last_updated(session.account)
    return reply(STORAGE_ERROR if last_updated is None else SUCCESS,
                 lastUpdated=last_updated or "")


# ---- Plan tab ----

class PlanBody(BaseModel):
    reserveGoal: Optional[float] = None
    habits: Optional[List[int]] = Field(default=None, max_length=7)
    alertOverDailyBudget: bool = False
    alertRunOutBeforeQuarterEnd: bool = False


@app.get("/me/plan")
def load_plan_settings(session: SignedIn):
    settings = money.load_plan_settings(session.account)
    return reply(SUCCESS if settings else STORAGE_ERROR, settings=settings)


@app.put("/me/plan")
def save_plan_settings(body: PlanBody, session: SignedIn):
    return reply(money.save_plan_settings(session.account, body.reserveGoal, body.habits,
                                          body.alertOverDailyBudget,
                                          body.alertRunOutBeforeQuarterEnd))


# ---- Friends ----

class FriendBody(BaseModel):
    friendId: Text


class AnswerBody(FriendBody):
    accept: bool = False


@app.get("/me/friends")
def load_friends(session: SignedIn):
    found = friends.load_friends(session.account)
    return reply(SUCCESS if found is not None else STORAGE_ERROR, friends=found)


@app.post("/me/friends/requests")
def send_request(body: FriendBody, session: SignedIn):
    return reply(friends.send_request(session.account, body.friendId))


@app.post("/me/friends/answers")
def respond_to_request(body: AnswerBody, session: SignedIn):
    return reply(friends.respond_to_request(session.account, body.friendId, body.accept))


@app.post("/me/friends/remove")
def remove_friend(body: FriendBody, session: SignedIn):
    return reply(friends.remove_friend(session.account, body.friendId))

"""Comptes et connexions partagés entre les instances de l'orchestrateur."""

import hashlib
import hmac
import secrets
import time
from typing import Literal

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from sqlalchemy import Boolean, Column, ForeignKey, Integer, MetaData, String, Table, delete, inspect, select, text, update
from sqlalchemy.exc import IntegrityError

from ..config import Settings
from ..storage.db import make_engine
from . import account_mail

COOKIE = "sciforecast_session"
LIFETIME = 8 * 3600
metadata = MetaData()
accounts = Table(
    "sf_accounts", metadata,
    Column("id", String(32), primary_key=True),
    Column("email", String(254), unique=True, nullable=False),
    Column("first_name", String(80), nullable=False, server_default=""),
    Column("last_name", String(80), nullable=False, server_default=""),
    Column("password_hash", String(128), nullable=False),
    Column("active", Boolean, nullable=False, default=True),
    Column("failures", Integer, nullable=False, default=0),
    Column("retry_at", Integer, nullable=False, default=0),
)
sessions = Table(
    "sf_logins", metadata,
    Column("digest", String(64), primary_key=True),
    Column("account_id", ForeignKey("sf_accounts.id"), nullable=False),
    Column("expires", Integer, nullable=False),
)


codes = Table(
    "sf_verification_codes", metadata,
    Column("account_id", ForeignKey("sf_accounts.id"), primary_key=True),
    Column("purpose", String(16), primary_key=True),
    Column("target", String(254), nullable=False),
    Column("digest", String(64), nullable=False),
    Column("created", Integer, nullable=False),
    Column("attempts", Integer, nullable=False, default=0),
)
CODE_TTL = 15 * 60
CODE_RETRY = 60
MAX_ATTEMPTS = 5


class EmailInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

    @field_validator("email")
    @classmethod
    def single_address(cls, value: str) -> str:
        if any(c in value for c in ',;<>:()[]"') or any(ord(c) < 32 for c in value):
            raise ValueError("Adresse incorrecte")
        return value.lower()


class Credentials(EmailInput):
    password: SecretStr = Field(min_length=12, max_length=256)


class Names(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    first_name: str = Field(max_length=80, pattern=r"^[^\p{Cc}]*$")
    last_name: str = Field(max_length=80, pattern=r"^[^\p{Cc}]*$")


class Verification(EmailInput):
    code: str = Field(pattern=r"^[0-9]{8}$")


class ResetPassword(Verification):
    replacement: SecretStr = Field(min_length=12, max_length=256)


class User(BaseModel):
    email: str
    role: Literal["admin", "client"]


class Profile(User):
    first_name: str = ""
    last_name: str = ""
    account_id: str = Field("", exclude=True)


def profile(row) -> Profile:
    return Profile(account_id=row.id, email=row.email, role="admin" if row.id == "admin" else "client",
                   first_name=row.first_name, last_name=row.last_name)


class PasswordChange(BaseModel):
    current: SecretStr = Field(min_length=12, max_length=256)
    replacement: SecretStr = Field(min_length=12, max_length=256)


class Access(BaseModel):
    active: bool


def password_hash(password: SecretStr, salt: str) -> str:
    key = hashlib.pbkdf2_hmac("sha256", password.get_secret_value().encode(), bytes.fromhex(salt), 600_000)
    return f"{salt}:{key.hex()}"


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def bearer(request: Request) -> bool:
    token = request.app.state.api_token
    scheme, _, value = request.headers.get("authorization", "").partition(" ")
    return bool(token and scheme.lower() == "bearer" and hmac.compare_digest(value.encode(), token.encode()))


def current_user(request: Request) -> Profile:
    if bearer(request):
        return Profile(email="API", role="admin")
    token = request.cookies.get(COOKIE)
    if token:
        with request.app.state.auth_engine.connect() as conn:
            row = conn.execute(select(accounts.c.id, accounts.c.email, accounts.c.first_name,
                                      accounts.c.last_name).join(sessions).where(
                sessions.c.digest == digest(token), sessions.c.expires > time.time(), accounts.c.active
            )).first()
            if row:
                return profile(row)
    raise HTTPException(401, "Veuillez vous connecter.")


def admin(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Action réservée à l’administrateur.")
    return user


def install_auth(app: FastAPI, settings: Settings) -> None:
    app.state.api_token = settings.api_token.get_secret_value() if settings.api_token else None
    if settings.database_url:
        engine = make_engine(settings.database_url.get_secret_value())
    else:
        settings.sciforecast_data_dir.mkdir(parents=True, exist_ok=True)
        engine = make_engine(f"sqlite:///{settings.sciforecast_data_dir / 'accounts.sqlite3'}")
    app.state.auth_engine = engine
    with engine.begin() as conn:
        if engine.dialect.name == "postgresql":
            conn.execute(text("SELECT pg_advisory_xact_lock(1545547757)"))
        metadata.create_all(conn)
        # Les bases déjà installées conservent tous les comptes et leurs connexions.
        existing = {column["name"] for column in inspect(conn).get_columns(accounts.name)}
        for name in ("first_name", "last_name"):
            if name not in existing:
                conn.execute(text(f"ALTER TABLE sf_accounts ADD COLUMN {name} VARCHAR(80) NOT NULL DEFAULT ''"))

    @app.middleware("http")
    async def protect_browser(request: Request, call_next):
        # Les formulaires tiers ne peuvent pas fournir cet en-tête sans autorisation CORS.
        from fastapi.responses import JSONResponse

        if (request.method not in ("GET", "HEAD", "OPTIONS") and
                (request.cookies.get(COOKIE) or request.url.path.startswith("/auth/")) and
                request.headers.get("X-SciForecast") != "1" and not bearer(request)):
            return JSONResponse({"detail": "Requête refusée."}, status_code=403)
        response = await call_next(request)
        if request.url.path.startswith("/auth/") or request.cookies.get(COOKIE):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/auth/status")
    def status() -> dict:
        with engine.connect() as conn:
            ready = conn.scalar(select(accounts.c.id).where(accounts.c.id == "admin"))
        return {"setup_required": not ready, "setup_enabled": bool(app.state.api_token)}

    def create_account(data: Credentials, account_id: str) -> User:
        email = data.email.lower()
        encoded = password_hash(data.password, secrets.token_hex(16))
        try:
            with engine.begin() as conn:
                conn.execute(accounts.insert().values(id=account_id, email=email, password_hash=encoded))
        except IntegrityError:
            raise HTTPException(409, "Ce compte existe déjà.")
        return User(email=email, role="admin" if account_id == "admin" else "client")

    @app.post("/auth/setup", status_code=201)
    def setup(request: Request, data: Credentials) -> User:
        if not bearer(request):
            raise HTTPException(401, "Clé d’installation incorrecte.")
        # La clé primaire unique protège aussi contre deux initialisations simultanées.
        return create_account(data, "admin")

    @app.post("/auth/register", status_code=201)
    def register(data: Credentials) -> User:
        if status()["setup_required"]:
            raise HTTPException(403, "L’installation doit être terminée avant les inscriptions.")
        return create_account(data, secrets.token_hex(16))

    def verify(email: str, password: SecretStr):
        now = int(time.time())
        with engine.connect() as conn:
            row = conn.execute(select(accounts).where(accounts.c.email == email)).first()
        if row and row.retry_at > now:
            raise HTTPException(429, "Trop de tentatives. Réessayez dans cinq minutes.")
        salt = row.password_hash.split(":")[0] if row else secrets.token_hex(16)
        given = password_hash(password, salt)
        if not row or not row.active or not hmac.compare_digest(given, row.password_hash):
            if row:
                with engine.begin() as conn:
                    conn.execute(update(accounts).where(accounts.c.id == row.id).values(
                        failures=accounts.c.failures + 1))
                    conn.execute(update(accounts).where(accounts.c.id == row.id, accounts.c.failures >= 5)
                                 .values(failures=0, retry_at=now + 300))
            raise HTTPException(401, "Adresse e-mail ou mot de passe incorrect.")
        return row

    @app.post("/auth/login")
    def login(request: Request, response: Response, data: Credentials) -> Profile:
        email = data.email.lower()
        row = verify(email, data.password)
        now = int(time.time())
        token = secrets.token_urlsafe(32)
        with engine.begin() as conn:
            updated = conn.execute(update(accounts).where(
                accounts.c.id == row.id, accounts.c.active, accounts.c.email == row.email,
                accounts.c.password_hash == row.password_hash
            ).values(failures=0, retry_at=0))
            if not updated.rowcount:
                raise HTTPException(401, "Compte indisponible.")
            conn.execute(delete(sessions).where((sessions.c.expires <= now) |
                         (sessions.c.digest == digest(request.cookies.get(COOKIE, "")))))
            conn.execute(sessions.insert().values(digest=digest(token), account_id=row.id, expires=now + LIFETIME))
        response.set_cookie(COOKIE, token, max_age=LIFETIME, httponly=True, samesite="strict",
                            secure=request.url.scheme == "https" or settings.secure_cookie)
        return profile(row)

    def revoke(conn, account_id: str):
        conn.execute(delete(sessions).where(sessions.c.account_id == account_id))
        conn.execute(delete(codes).where(codes.c.account_id == account_id))

    @app.patch("/auth/profile")
    def save_profile(data: Names, user: Profile = Depends(current_user)) -> Profile:
        with engine.begin() as conn:
            result = conn.execute(update(accounts).where(
                accounts.c.id == user.account_id, accounts.c.email == user.email, accounts.c.active
            ).values(**data.model_dump()))
            if not result.rowcount:
                raise HTTPException(409, "Compte modifié. Reconnectez-vous.")
        return user.model_copy(update=data.model_dump())

    def code_digest(account_id, purpose, target, created, code):
        value = f"{account_id}|{purpose}|{target}|{created}|{code}"
        return hmac.new(app.state.api_token.encode(), value.encode(), hashlib.sha256).hexdigest()

    def issue_code(email: str, purpose: str, target: str, verified=None):
        now = int(time.time())
        code = f"{secrets.randbelow(100_000_000):08d}"
        with engine.begin() as conn:
            row = conn.execute(select(accounts).where(
                accounts.c.email == email, accounts.c.active).with_for_update()).first()
            if verified and (not row or row.id != verified.id or row.password_hash != verified.password_hash):
                raise HTTPException(409, "Compte modifié. Reconnectez-vous.")
            if not row:
                return
            match = (codes.c.account_id == row.id) & (codes.c.purpose == purpose)
            previous = conn.scalar(select(codes.c.created).where(match))
            if previous is not None and now - previous < CODE_RETRY:
                if purpose == "reset":
                    return
                raise HTTPException(429, "Patientez une minute entre deux demandes de code.")
            signature = code_digest(row.id, purpose, target, now, code)
            conn.execute(delete(codes).where(match))
            conn.execute(codes.insert().values(account_id=row.id, purpose=purpose, target=target,
                                               digest=signature, created=now))
        if not account_mail.send_code(settings, target, purpose, code):
            with engine.begin() as conn:
                conn.execute(delete(codes).where(match, codes.c.digest == signature))
            if purpose == "email":
                raise HTTPException(503, "Envoi du code impossible. Vérifiez l’adresse ou réessayez plus tard.")

    def apply_code(data: Verification, user: Profile | None = None):
        purpose = "reset" if isinstance(data, ResetPassword) else "email"
        # Le compteur doit être validé même en cas de code incorrect.
        with engine.begin() as conn:
            owner = accounts.c.id == user.account_id if user else accounts.c.email == data.email
            row = conn.execute(select(accounts).where(owner, accounts.c.active).with_for_update()).first()
            if row and (not user or user.email == row.email):
                key = (codes.c.account_id == row.id) & (codes.c.purpose == purpose)
                attempt = conn.execute(update(codes).where(
                    key, codes.c.target == data.email, codes.c.attempts < MAX_ATTEMPTS,
                    codes.c.created > int(time.time()) - CODE_TTL
                ).values(attempts=codes.c.attempts + 1).returning(codes.c.created, codes.c.digest)).first()
                if attempt and hmac.compare_digest(attempt.digest, code_digest(
                        row.id, purpose, data.email, attempt.created, data.code)):
                    if isinstance(data, ResetPassword):
                        changes = {"password_hash": password_hash(data.replacement, secrets.token_hex(16))}
                    else:
                        changes = {"email": data.email}
                    conn.execute(update(accounts).where(accounts.c.id == row.id)
                                 .values(**changes, failures=0, retry_at=0))
                    revoke(conn, row.id)
                    return
        raise HTTPException(400, "Code incorrect ou expiré. Vérifiez le code ou demandez-en un nouveau.")

    @app.post("/auth/reset/request", status_code=202)
    def request_reset(data: EmailInput, background: BackgroundTasks) -> dict:
        account_mail.require_mail(settings)
        # Même réponse pour toute adresse, y compris inconnue ou suspendue.
        background.add_task(issue_code, data.email, "reset", data.email)
        return {"ok": True}

    @app.post("/auth/reset/confirm")
    def reset_password(data: ResetPassword, response: Response) -> dict:
        account_mail.require_mail(settings)
        apply_code(data)
        response.delete_cookie(COOKIE)
        return {"ok": True}

    @app.post("/auth/email/request")
    def request_email(data: Credentials, user: Profile = Depends(current_user)) -> dict:
        account_mail.require_mail(settings)
        if data.email == user.email:
            raise HTTPException(422, "Saisissez une nouvelle adresse e-mail.")
        row = verify(user.email, data.password)
        if row.id != user.account_id:
            raise HTTPException(409, "Compte modifié. Reconnectez-vous.")
        with engine.connect() as conn:
            if conn.scalar(select(accounts.c.id).where(accounts.c.email == data.email)):
                raise HTTPException(409, "Cette adresse est déjà utilisée.")
        issue_code(user.email, "email", data.email, row)
        return {"ok": True}

    @app.post("/auth/email/confirm")
    def confirm_email(data: Verification, response: Response, background: BackgroundTasks,
                      user: Profile = Depends(current_user)) -> dict:
        account_mail.require_mail(settings)
        try:
            apply_code(data, user)
        except IntegrityError:
            raise HTTPException(409, "Cette adresse est déjà utilisée.")
        response.delete_cookie(COOKIE)
        background.add_task(account_mail.send, settings, user.email, "Votre adresse SciForecast AI a changé",
                            "Votre adresse de connexion a changé. Si vous n’êtes pas à l’origine de cette "
                            "modification, contactez immédiatement votre administrateur.")
        return {"ok": True}

    @app.post("/auth/password")
    def change_password(data: PasswordChange, response: Response, user: Profile = Depends(current_user)) -> dict:
        row = verify(user.email, data.current)
        if row.id != user.account_id:
            raise HTTPException(409, "Compte modifié. Reconnectez-vous.")
        if data.current == data.replacement:
            raise HTTPException(422, "Choisissez un mot de passe différent.")
        encoded = password_hash(data.replacement, secrets.token_hex(16))
        with engine.begin() as conn:
            result = conn.execute(update(accounts).where(
                accounts.c.id == row.id, accounts.c.active, accounts.c.email == row.email,
                accounts.c.password_hash == row.password_hash
            ).values(password_hash=encoded, failures=0, retry_at=0))
            if not result.rowcount:
                raise HTTPException(409, "Compte modifié. Reconnectez-vous.")
            revoke(conn, row.id)
        response.delete_cookie(COOKIE)
        return {"ok": True}

    @app.get("/auth/me")
    def me(user: Profile = Depends(current_user)) -> Profile:
        return user

    @app.post("/auth/logout")
    def logout(request: Request, response: Response) -> dict:
        with engine.begin() as conn:
            conn.execute(delete(sessions).where(sessions.c.digest == digest(request.cookies.get(COOKIE, ""))))
        response.delete_cookie(COOKIE)
        return {"ok": True}

    @app.get("/auth/clients", dependencies=[Depends(admin)])
    def clients() -> list[dict]:
        with engine.connect() as conn:
            rows = conn.execute(select(accounts.c.id, accounts.c.email, accounts.c.active,
                                      accounts.c.first_name, accounts.c.last_name)
                                .where(accounts.c.id != "admin").order_by(accounts.c.email))
            return [dict(row) for row in rows.mappings()]

    @app.post("/auth/clients", dependencies=[Depends(admin)], status_code=201)
    def add_client(data: Credentials) -> User:
        return create_account(data, secrets.token_hex(16))

    @app.patch("/auth/clients/{client_id}", dependencies=[Depends(admin)])
    def change_access(client_id: str, data: Access) -> dict:
        with engine.begin() as conn:
            result = conn.execute(update(accounts).where(accounts.c.id == client_id, accounts.c.id != "admin")
                                  .values(active=data.active))
            if not result.rowcount:
                raise HTTPException(404, "Client introuvable.")
            if not data.active:
                revoke(conn, client_id)
        return {"active": data.active}

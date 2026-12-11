"""HTTP API + static UI, wired together at startup."""
from __future__ import annotations

import asyncio
import hashlib
import logging
import mimetypes
import time
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.auth.service import AuthError, AuthService, LoginResult
from app.auth.store import AuthStore, Session, User
from app.avatar import parse_avatar
from app.alerts import PriceAlerts
from app.backup import Backups, pick_dir
from app.cache import ApiCache, stale_used
from app.config import Settings
from app.context import current_is_admin, current_user
from app.dates import date_matrix
from app.db import Database, Repository
from app.filters import cheapest_per_destination
from app.i18n import get_lang, set_lang, tr, using
from app.models import Profile, SavedStayIn, SearchParams, StaySearchIn, TourParams, Watch, WatchIn
from app.push import PushNotifier, load_or_create_key, public_key
from app.notify import EmailNotifier, Notifier, TelegramNotifier, deliver
from app.places import load_directory
from app.presenter import deal_view, money, offer_view, short_date
from app.quota import SerpApiQuota
from app.report import Report, build
from app.scheduler import DailyReporter
from app.service import FlightService, SearchTooBroad, WatchResult
from app.sources import SourceError, SourceQuery
from app.sources.combined import CombinedSource
from app.sources.demo import DemoSource
from app.sources.demo_google import DemoGoogle
from app.sources.fx import FrankfurterRates
from app.sources.google import NoGoogle, SerpApiProvider
from app.sources.lowcost import RyanairSource, WizzSource
from app.sources.selftransfer import SelfTransferSource
from app.sources.sunwing import SunwingDestinations
from app.sources.travelpayouts import TravelpayoutsSource
from app.journal import record_outcome, stats_for
from app.sources.transit import Place, TransitousRouter
from app.stats import find_option, option_key
from app.stays import StayService, saved_view
from app.telegram_bot import TelegramBot
from app.tours import OPERATORS, TourService
from app.trips import TripService
from app.visadata import KINDS, load_visa_table
from app.visas import hint as visa_hint

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
# httpx logs full URLs at INFO, and SerpApi keys and bot tokens travel in URLs.
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("f4c")
STATIC = Path(__file__).parent / "static"
# Slim images lack a woff2 entry; without it the flag font goes out as text/plain.
mimetypes.add_type("font/woff2", ".woff2")
COOKIE = "f4c_session"
PUBLIC_API = ("/api/health", "/api/auth/")


class NoSource:
    name = "none"

    async def fetch(self, query: SourceQuery):
        raise SourceError(tr("Не задан TRAVELPAYOUTS_TOKEN. Добавь его в .env или включи DEMO_MODE=1."))


def low_cost(ryanair: RyanairSource, wizz: WizzSource, places) -> list:
    # One instance per airline, shared, so Wizz's one-request-at-a-time limit covers the connections too.
    return [ryanair, wizz, SelfTransferSource([ryanair, wizz], places)]


WEEKEND_OUT, WEEKEND_BACK = (3, 4), (6, 0)  # Thursday or Friday out, Sunday or Monday back


def is_weekend_trip(o) -> bool:
    return bool(o.return_at) and o.depart_at.weekday() in WEEKEND_OUT and o.return_at.weekday() in WEEKEND_BACK


async def with_staleness(work) -> dict:
    """Run an endpoint's work; when an API failed and older cached prices stood in, say since when."""
    marks: list[float] = []
    token = stale_used.set(marks)
    try:
        out = await work
    finally:
        stale_used.reset(token)
    if marks and isinstance(out, dict):
        out["stale_since"] = datetime.fromtimestamp(min(marks), timezone.utc).isoformat()
    return out


def push_contact(s: Settings) -> str:
    """Push services want a way to reach whoever runs the server: the site's address will do."""
    return s.public_url if s.public_url.startswith("https://") else "mailto:admin@localhost"


def notifiers_factory(s: Settings, client: httpx.AsyncClient, repo: Repository | None = None, vapid=None):
    def notifiers_for(user: User, profile: Profile) -> list[Notifier]:
        out: list[Notifier] = []
        if "push" in profile.channels and vapid and repo and repo.push_subscriptions(user.id):
            out.append(PushNotifier(vapid, push_contact(s), repo, user.id, f"{s.public_url.rstrip('/')}/#/reports"))
        chat = profile.telegram_chat_id or (s.telegram_chat_id if user.is_admin else "")
        if "telegram" in profile.channels and s.telegram_enabled and chat:
            out.append(TelegramNotifier(s.telegram_bot_token, chat, client))
        if "email" in profile.channels and s.email_enabled and user.email:
            out.append(EmailNotifier(s.smtp_host, s.smtp_port, s.smtp_user, s.smtp_password, s.email_from, [user.email]))
        return out
    return notifiers_for


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    legacy = s.data_dir / "ffv.db"
    if legacy.exists() and not (s.data_dir / "f4c.db").exists():
        legacy.rename(s.data_dir / "f4c.db")
    db = Database(s.data_dir / "f4c.db")
    repo, store = Repository(db), AuthStore(db)
    places = await asyncio.to_thread(load_directory, s.data_dir)
    vapid = load_or_create_key(s.data_dir / "vapid_private.pem")
    visa_table = await asyncio.to_thread(load_visa_table, s.data_dir)
    client = httpx.AsyncClient(timeout=httpx.Timeout(30, connect=10))
    quota = SerpApiQuota(repo, s.serpapi_daily_limit)
    api_cache = ApiCache(repo)

    fx = FrankfurterRates(client, api_cache)
    source = DemoSource() if s.demo_mode else CombinedSource(
        TravelpayoutsSource(s.travelpayouts_token, client, s.travelpayouts_market, cache=api_cache,
                            ttl=s.travelpayouts_cache_hours * 3600) if s.travelpayouts_token else NoSource(),
        # Ryanair and Wizz Air are rarely in the Travelpayouts cache; ask them directly.
        low_cost(RyanairSource(client, api_cache, places, fx), WizzSource(client, api_cache, places, fx), places))
    google = DemoGoogle() if s.demo_mode else (
        SerpApiProvider(s.serpapi_key, client, api_cache, spend=quota.spend, flights_ttl=s.flights_cache_hours * 3600,
                        hotels_ttl=s.hotels_cache_hours * 3600) if s.serpapi_key else NoGoogle())
    trips = TripService(google, places, repo)
    trips.visa_table = visa_table
    if not s.demo_mode:
        trips.router = TransitousRouter(client, api_cache)
        trips.fx = fx
    service = FlightService(source, places, repo, trips=trips)
    trips.flights = service
    service.fx = trips.fx
    service.tours = TourService(service, google, places)
    if not s.demo_mode:
        service.tours.sunwing = SunwingDestinations(client, api_cache)

    def on_new_user(user: User) -> None:
        if user.is_admin and store.count_users() == 1:
            repo.adopt_orphans(user.id)

    auth = AuthService(store, s, client, on_new_user=on_new_user)
    reporter = DailyReporter(service, repo, store, notifiers_factory(s, client, repo, vapid), s.public_url, fx=trips.fx)
    bot = TelegramBot(s.telegram_bot_token, client, store, repo, places) if s.telegram_enabled else None
    if bot:
        bot.flights, bot.trips, bot.public_url = service, trips, s.public_url
    for key, value in dict(settings=s, repo=repo, store=store, auth=auth, service=service, trips=trips, stays=StayService(google),
                           reporter=reporter,
                           bot=bot, quota=quota, credits=(0.0, None), visa_table=visa_table, api_cache=api_cache,
                           vapid=vapid).items():
        setattr(app.state, key, value)
    auth.bootstrap()
    alerts = PriceAlerts(service, repo, store, notifiers_factory(s, client, repo, vapid), s.public_url)
    backups = Backups(s.data_dir / "f4c.db", pick_dir(s.backup_dir, s.data_dir / "backups"), s.backup_keep)
    app.state.backups = backups
    tasks = [asyncio.create_task(reporter.loop()), asyncio.create_task(alerts.loop()), asyncio.create_task(backups.loop())]
    if bot:
        await bot.init()
        tasks.append(asyncio.create_task(bot.poll()))
        tasks.append(asyncio.create_task(bot.ask_loop()))
    log.info("prices=%s, google=%s, telegram bot=@%s", source.name, google.name, bot.username if bot else "-")
    try:
        yield
    finally:
        for t in tasks:
            t.cancel()
        await client.aclose()


app = FastAPI(title="F4C", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def client_ip(request: Request) -> str:
    s: Settings = request.app.state.settings
    if s.trust_proxy:
        fwd = request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        if fwd:
            return fwd
    return request.client.host if request.client else "?"


def _same_origin(request: Request) -> bool:
    """Unsafe requests must come from our own pages (cheap CSRF guard on top of SameSite=Lax)."""
    origin = request.headers.get("origin")
    if not origin:
        return True  # non-browser clients; browsers always send Origin on POST/PUT/DELETE
    allowed = {urlparse(request.app.state.settings.public_url).netloc, request.headers.get("host", "")}
    return urlparse(origin).netloc in allowed


@app.middleware("http")
async def authenticate(request: Request, call_next):
    set_lang(request.headers.get("x-lang", "ru"))
    path = request.url.path
    if not hasattr(request.app.state, "store"):
        return await call_next(request)
    if request.method not in ("GET", "HEAD", "OPTIONS") and not _same_origin(request):
        return JSONResponse(status_code=403, content={"detail": "bad origin"})
    sess: Session | None = request.app.state.store.session(request.cookies.get(COOKIE, ""))
    request.state.session = sess
    needs_auth = (path.startswith("/api/") and not path.startswith(PUBLIC_API)) or path.startswith("/reports/")
    if needs_auth:
        if not sess or not sess.mfa_ok:
            return JSONResponse(status_code=401, content={"detail": tr("Нужно войти")})
        current_user.set(sess.user.id)
        current_is_admin.set(sess.user.is_admin)
    return await call_next(request)


def me(request: Request) -> User:
    sess: Session | None = request.state.session
    if not sess or not sess.mfa_ok:
        raise HTTPException(401, tr("Нужно войти"))
    return sess.user


def admin(user: User = Depends(me)) -> User:
    if not user.is_admin:
        raise HTTPException(403, tr("Только для админа"))
    return user


def _svc(request: Request) -> FlightService:
    return request.app.state.service


def _repo(request: Request) -> Repository:
    return request.app.state.repo


def _auth(request: Request) -> AuthService:
    return request.app.state.auth


def _trips(request: Request) -> TripService:
    return request.app.state.trips


def _watch_or_404(request: Request, watch_id: int, user: User) -> Watch:
    w = _repo(request).get_watch(watch_id, user.id)
    if not w:
        raise HTTPException(404, tr("Подписка не найдена"))
    return w


@app.exception_handler(SourceError)
async def _source_error(_: Request, exc: SourceError):
    return JSONResponse(status_code=502, content={"detail": str(exc)})


@app.exception_handler(SearchTooBroad)
async def _too_broad(_: Request, exc: SearchTooBroad):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(AuthError)
async def _auth_error(_: Request, exc: AuthError):
    return JSONResponse(status_code=exc.status, content={"detail": str(exc)})


@app.exception_handler(RequestValidationError)
async def _invalid_request(_: Request, exc: RequestValidationError):
    """422 with where and why, but never the submitted values: FastAPI's default echoes them back, which
    returns passwords to the sender's logs and crashes (500) on binary bodies it can't turn into text."""
    errors = [{"loc": [str(x) for x in e.get("loc", ())], "msg": str(e.get("msg", "")), "type": str(e.get("type", ""))}
              for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


# --- auth ------------------------------------------------------------------------
class LoginIn(BaseModel):
    email: str = Field(..., max_length=200)
    password: str = Field(..., max_length=200)


class RegisterIn(LoginIn):
    invite: str = Field(..., max_length=100)
    name: str = Field("", max_length=80)


class CodeIn(BaseModel):
    code: str = Field(..., max_length=20)


def _set_session(resp: Response, request: Request, token: str) -> None:
    s: Settings = request.app.state.settings
    resp.set_cookie(COOKIE, token, max_age=30 * 86400, httponly=True, samesite="lax", secure=s.secure_cookies, path="/")


def _login_response(request: Request, result: LoginResult) -> JSONResponse:
    resp = JSONResponse({"mfa_required": result.mfa_required})
    _set_session(resp, request, result.token)
    return resp


def _user_view(request: Request, u: User) -> dict:
    return {"id": u.id, "email": u.email, "name": u.name, "is_admin": u.is_admin, "totp_enabled": u.totp_enabled,
            "has_password": u.has_password, "avatar": _repo(request).avatar_version(u.id)}


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/auth/me")
def auth_me(request: Request):
    sess: Session | None = request.state.session
    if not sess:
        raise HTTPException(401, tr("Нужно войти"))
    repo = _repo(request)
    if sess.mfa_ok and not repo.has_profile(sess.user.id):
        # A new account: start with the welcome steps (accounts from before them have a profile already).
        repo.save_profile(sess.user.id, Profile(onboarded=False))
    return {"user": _user_view(request, sess.user), "mfa_pending": not sess.mfa_ok,
            "profile": repo.get_profile(sess.user.id) if sess.mfa_ok else None}


@app.get("/api/auth/providers")
def auth_providers(request: Request):
    return _auth(request).providers()


@app.get("/api/auth/invite")
def auth_invite(request: Request, code: str = ""):
    inv = request.app.state.store.check_invite(code)
    return {"valid": bool(inv), "note": inv["note"] if inv else ""}


@app.post("/api/auth/register")
def auth_register(request: Request, body: RegisterIn):
    result = _auth(request).register(body.invite, body.email, body.password, body.name, client_ip(request),
                                     request.headers.get("user-agent", ""))
    return _login_response(request, result)


@app.post("/api/auth/login")
def auth_login(request: Request, body: LoginIn):
    result = _auth(request).login(body.email, body.password, client_ip(request), request.headers.get("user-agent", ""))
    return _login_response(request, result)


@app.post("/api/auth/2fa")
def auth_2fa(request: Request, body: CodeIn):
    _auth(request).verify_mfa(request.cookies.get(COOKIE, ""), body.code)
    return {"ok": True}


@app.post("/api/auth/logout")
def auth_logout(request: Request):
    request.app.state.store.delete_session(request.cookies.get(COOKIE, ""))
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(COOKIE, path="/")
    return resp


@app.get("/auth/{provider}/start")
def oauth_start(request: Request, provider: str, invite: str = "", link: bool = False):
    sess: Session | None = request.state.session
    link_user = sess.user if link and sess and sess.mfa_ok else None
    try:
        return RedirectResponse(_auth(request).oauth_start(provider, invite or None, link_user), status_code=302)
    except AuthError as exc:
        return RedirectResponse(f"/#/login?error={exc}", status_code=302)


@app.get("/auth/{provider}/callback")
async def oauth_callback(request: Request, provider: str, code: str = "", state: str = "", error: str = ""):
    if error or not code:
        return RedirectResponse(f"/#/login?error={tr('Вход отменён')}", status_code=302)
    try:
        result, what = await _auth(request).oauth_finish(provider, code, state, client_ip(request),
                                                         request.headers.get("user-agent", ""))
    except AuthError as exc:
        return RedirectResponse(f"/#/login?error={exc}", status_code=302)
    if result is None:
        return RedirectResponse("/#/account?linked=1", status_code=302)
    resp = RedirectResponse("/#/login?mfa=1" if result.mfa_required else ("/#/profile?welcome=1" if what == "registered" else "/#/search"),
                            status_code=302)
    _set_session(resp, request, result.token)
    return resp


# --- account ---------------------------------------------------------------------
class PasswordIn(BaseModel):
    current: str = Field("", max_length=200)
    new: str = Field(..., max_length=200)


class NameIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)


@app.get("/api/account")
def account(request: Request, user: User = Depends(me)):
    s: Settings = request.app.state.settings
    return {"user": _user_view(request, user), "identities": request.app.state.store.identities(user.id),
            "providers": _auth(request).providers(),
            "serpapi_used": request.app.state.quota.used_today(user.id),
            "serpapi_limit": 0 if user.is_admin else s.serpapi_daily_limit}


@app.post("/api/account/name")
def account_name(request: Request, body: NameIn, user: User = Depends(me)):
    request.app.state.store.set_name(user.id, body.name)
    return {"ok": True}


@app.post("/api/account/password")
def account_password(request: Request, body: PasswordIn, user: User = Depends(me)):
    _auth(request).change_password(user, body.current, body.new)
    request.app.state.store.delete_other_sessions(user.id, request.cookies.get(COOKIE, ""))
    return {"ok": True}


@app.post("/api/account/2fa/begin")
def account_2fa_begin(request: Request, user: User = Depends(me)):
    if user.totp_enabled:
        raise HTTPException(400, tr("Двухфакторная защита уже включена"))
    return _auth(request).totp_begin(user)


@app.post("/api/account/2fa/confirm")
def account_2fa_confirm(request: Request, body: CodeIn, user: User = Depends(me)):
    return {"recovery_codes": _auth(request).totp_confirm(user, body.code)}


@app.post("/api/account/2fa/disable")
def account_2fa_disable(request: Request, body: CodeIn, user: User = Depends(me)):
    _auth(request).totp_disable(user, body.code)
    return {"ok": True}


@app.delete("/api/account/identities/{provider}", status_code=204)
def account_unlink(request: Request, provider: str, user: User = Depends(me)):
    store: AuthStore = request.app.state.store
    if len(store.identities(user.id)) <= 1 and not user.has_password:
        raise HTTPException(400, tr("Это единственный способ входа. Сначала задай пароль."))
    store.unlink_identity(user.id, provider)


@app.post("/api/telegram/link")
def telegram_link(request: Request, user: User = Depends(me)):
    bot: TelegramBot | None = request.app.state.bot
    if not bot or not bot.username:
        raise HTTPException(400, tr("Telegram-бот не настроен"))
    return {"url": bot.link_url(user.id), "bot": bot.username}


@app.post("/api/notify/test")
async def notify_test(request: Request, user: User = Depends(me)):
    profile = _repo(request).get_profile(user.id)
    notifiers = request.app.state.reporter.notifiers_for(user, profile)
    if not notifiers:
        raise HTTPException(400, tr("Подключи Telegram или включи email в профиле"))
    with using(profile.lang):
        report = build([], _svc(request).places, datetime.now(), request.app.state.settings.public_url)
        report.telegram = [tr("✅ <b>F4C</b> на связи. Ежедневный отчёт будет приходить сюда.")]
        delivered, errors = await deliver(report, notifiers)
    return {"delivered": delivered, "errors": errors}


# --- admin -----------------------------------------------------------------------
class InviteIn(BaseModel):
    note: str = Field("", max_length=80)
    is_admin: bool = False


class DisableIn(BaseModel):
    disabled: bool


@app.get("/api/admin/backup")
def backup_status(request: Request, _: User = Depends(admin)):
    return request.app.state.backups.status()


@app.post("/api/admin/backup")
async def backup_now(request: Request, _: User = Depends(admin)):
    await request.app.state.backups.run()
    return request.app.state.backups.status()


@app.get("/api/admin/users")
def admin_users(request: Request, _: User = Depends(admin)):
    quota: SerpApiQuota = request.app.state.quota
    repo = _repo(request)
    out = []
    for u in request.app.state.store.list_users():
        pr = repo.get_profile(u.id)
        out.append({**_user_view(request, u), "disabled": u.disabled, "created_at": u.created_at,
                    "home": pr.home, "timezone": pr.timezone, "telegram": bool(pr.telegram_chat_id),
                    "watches": len(repo.list_watches(u.id)), "serpapi_today": quota.used_today(u.id)})
    return out


@app.post("/api/admin/users/{user_id}/disable")
def admin_disable(request: Request, user_id: int, body: DisableIn, current: User = Depends(admin)):
    if user_id == current.id:
        raise HTTPException(400, tr("Нельзя отключить самого себя"))
    request.app.state.store.set_disabled(user_id, body.disabled)
    return {"ok": True}


@app.get("/api/admin/stats")
async def admin_stats(request: Request, _: User = Depends(admin)):
    s: Settings = request.app.state.settings
    trips: TripService = request.app.state.trips
    return {"cache": request.app.state.api_cache.summary(), "stored": _repo(request).cache_stats(),
            "ttl_hours": {"travelpayouts": s.travelpayouts_cache_hours, "google_flights": s.flights_cache_hours,
                          "google_hotels": s.hotels_cache_hours},
            "serpapi_credits_left": await trips.google.credits_left()}


@app.get("/api/admin/invites")
def admin_invites(request: Request, _: User = Depends(admin)):
    return request.app.state.store.list_invites()


@app.post("/api/admin/invites")
def admin_invite_create(request: Request, body: InviteIn, current: User = Depends(admin)):
    code = request.app.state.store.create_invite(current.id, body.note, body.is_admin)
    return {"code": code, "url": f"{request.app.state.settings.public_url}/#/register?invite={code}"}


@app.delete("/api/admin/invites/{invite_id}", status_code=204)
def admin_invite_revoke(request: Request, invite_id: int, _: User = Depends(admin)):
    request.app.state.store.revoke_invite(invite_id)


# --- app ---------------------------------------------------------------------------
@app.get("/api/status")
async def status(request: Request, user: User = Depends(me)):
    s: Settings = request.app.state.settings
    trips: TripService = request.app.state.trips
    checked_at, credits = request.app.state.credits
    if user.is_admin and time.time() - checked_at > 600:
        credits = await trips.google.credits_left()
        request.app.state.credits = (time.time(), credits)
    pr = _repo(request).get_profile(user.id)
    bot: TelegramBot | None = request.app.state.bot
    src = _svc(request).source
    return {
        # The main fare cache, and the airlines asked directly next to it.
        "source": src.main.name if isinstance(src, CombinedSource) else src.name,
        "extra_sources": [e.name for e in src.extras] if isinstance(src, CombinedSource) else [],
        "google": trips.google.name,
        "google_credits": credits if user.is_admin else None,
        "telegram": bool(bot and (pr.telegram_chat_id or (user.is_admin and s.telegram_chat_id))),
        "telegram_bot": bot.username if bot else "",
        "email": s.email_enabled,
        "report_time": pr.report_time,
        "timezone": pr.timezone,
    }


@app.get("/api/places")
def places(request: Request, q: str = ""):
    p, lang = _svc(request).places, get_lang()
    cities = p.search(q, 8)
    out = []
    for c in cities:
        n = len([a for a in p.airports_of(c.code) if p.airport(a)])
        out.append({"code": c.code, "name": p.city_name(c.code, lang), "country": p.country_name(c.country_code, lang),
                    "country_code": c.country_code, "type": "city", "airports": n})
    seen = {o["code"] for o in out}
    for a in p.search_airports(q, 6):
        if a.code in seen and a.city_code == a.code and len(p.airports_of(a.code)) == 1:
            continue  # the city entry already stands for its only airport
        city = p.city(a.city_code)
        out.append({"code": a.code, "name": a.name, "country": p.country_name(a.country_code, lang), "country_code": a.country_code,
                    "type": "airport", "city": p.city_name(a.city_code, lang) if city else a.city_code})
    return out[:12]


@app.get("/api/countries")
def countries(request: Request):
    return [{"code": code, "name": name, "en": en} for code, name, en in _svc(request).places.countries_in(get_lang())]


@app.post("/api/search")
async def search(request: Request, params: SearchParams, group: bool = False):
    svc = _svc(request)

    async def work():
        offers = await svc.search(params)
        if group:
            offers = cheapest_per_destination(offers)
        return {"count": len(offers),
                "offers": [offer_view(o, svc.places, params.passengers) for o in offers[:300]]}
    return await with_staleness(work())


@app.get("/api/watches")
def list_watches(request: Request, user: User = Depends(me)):
    return _repo(request).list_watches(user.id)


@app.post("/api/watches", status_code=201)
def create_watch(request: Request, body: WatchIn, user: User = Depends(me)):
    return _repo(request).create_watch(user.id, body)


@app.get("/api/watches/{watch_id}")
def get_watch(request: Request, watch_id: int, user: User = Depends(me)):
    return _watch_or_404(request, watch_id, user)


@app.put("/api/watches/{watch_id}")
def update_watch(request: Request, watch_id: int, body: WatchIn, user: User = Depends(me)):
    w = _repo(request).update_watch(watch_id, user.id, body)
    if not w:
        raise HTTPException(404, tr("Подписка не найдена"))
    return w


@app.delete("/api/watches/{watch_id}", status_code=204)
def delete_watch(request: Request, watch_id: int, user: User = Depends(me)):
    if not _repo(request).delete_watch(watch_id, user.id):
        raise HTTPException(404, tr("Подписка не найдена"))


@app.get("/api/watches/{watch_id}/history")
def watch_history(request: Request, watch_id: int, days: int = 90, user: User = Depends(me)):
    _watch_or_404(request, watch_id, user)
    places = _svc(request).places
    out = []
    for dest, points in _repo(request).history(watch_id, days).items():
        city = places.city(dest)
        out.append({"destination": dest, "city": city.name if city else dest,
                    "country_code": city.country_code if city else "", "points": points})
    return sorted(out, key=lambda s: s["points"][-1]["price"])


@app.post("/api/watches/{watch_id}/preview")
async def preview_watch(request: Request, watch_id: int, user: User = Depends(me)):
    """Evaluate the watch now without recording history or sending anything."""
    w = _watch_or_404(request, watch_id, user)
    res: WatchResult = await _svc(request).run_watch(w, record=False)
    if res.error:
        raise HTTPException(502, res.error)
    return {"destinations": res.destinations,
            "deals": [deal_view(d, _svc(request).places, w.params.passengers) for d in res.deals]}


@app.post("/api/reports/run")
async def run_report(request: Request, user: User = Depends(me)):
    return await request.app.state.reporter.run_for(user.id, force_send=True)


class CheckIn(BaseModel):
    origin: str = "YWG"
    destinations: list[str] = Field(..., min_length=1, max_length=7)
    depart: date
    return_date: date | None = None
    adults: int = Field(1, ge=1, le=9)
    currency: str = "cad"
    max_stops: int | None = Field(None, ge=0, le=3)
    departure_token: str = ""
    return_from: str = Field("", max_length=4)  # open jaw: fly back from another city


class PlaceIn(BaseModel):
    name: str = Field(..., max_length=120)
    lat: float = Field(..., ge=-90, le=90)
    lon: float = Field(..., ge=-180, le=180)


class PlanIn(BaseModel):
    origin: str = "YWG"
    city: str | None = Field(None, min_length=3, max_length=3)
    place: PlaceIn | None = None  # any address or town, from /api/geocode
    depart: date
    return_date: date | None = None
    adults: int = Field(1, ge=1, le=9)
    currency: str = "cad"
    radius_km: float = Field(400, ge=50, le=800)
    max_stops: int | None = Field(None, ge=0, le=3)


@app.get("/api/profile")
def get_profile(request: Request, user: User = Depends(me)):
    return _repo(request).get_profile(user.id)


@app.put("/api/profile")
def put_profile(request: Request, body: Profile, user: User = Depends(me)):
    return _repo(request).save_profile(user.id, body)


TRANSIT_HINT_COUNTRIES = ["US", "CA", "GB", "IE", "IS", "NL", "DE", "FR", "AT", "PL", "PT", "TR", "MX", "AE", "QA"]


@app.get("/api/profile/hints")
def profile_hints(request: Request, user: User = Depends(me)):
    """What the passport and held visas mean: common connection hubs, plus entry rules for every country."""
    pr = _repo(request).get_profile(user.id)
    table = request.app.state.visa_table
    names = dict(_svc(request).places.countries())

    def row(code: str, transit: bool) -> dict:
        h = visa_hint(code, pr.passport, pr.visas, transit=transit, table=table)
        return {"code": code, "name": names.get(code, code), "status": h.status, "note": h.note, "kind": h.kind, "days": h.days}

    hubs = [row(c, True) for c in TRANSIT_HINT_COUNTRIES]
    codes = set(table.destinations(pr.passport)) if table else set()
    countries = sorted((row(c, False) for c in codes if c != pr.passport.upper()), key=lambda r: r["name"])
    summary = {k: 0 for k in (*KINDS, "visa_held")}
    for r in countries:
        if r["kind"] in summary:
            summary[r["kind"]] += 1
    return {"hubs": hubs, "countries": countries, "summary": summary, "updated": table.updated if table else "",
            "source": "Passport Index (passportindex.org), MIT"}


class NearbyIn(BaseModel):
    origin: str
    destinations: list[str] = Field(..., min_length=1, max_length=3)
    depart: date
    return_date: date | None = None
    adults: int = Field(1, ge=1, le=9)
    currency: str = Field("cad", pattern=r"^[a-zA-Z]{3}$")
    google: bool = False  # one Google Flights query per airport; otherwise only the free sources


@app.post("/api/nearby")
async def nearby_airports(request: Request, body: NearbyIn, user: User = Depends(me)):
    if body.return_date and body.return_date <= body.depart:
        raise HTTPException(400, tr("Дата возврата раньше вылета"))
    return await with_staleness(_trips(request).nearby(
        body.origin.upper(), [d.upper() for d in body.destinations], body.depart, body.return_date,
        body.adults, body.currency.lower(), body.google))


@app.post("/api/flights/check")
async def check_flights(request: Request, body: CheckIn, user: User = Depends(me)):
    if body.return_date and body.return_date < body.depart:
        raise HTTPException(400, tr("Дата возврата раньше вылета"))
    return await with_staleness(_trips(request).check_flights(
        body.origin.upper(), [d.upper() for d in body.destinations], body.depart, body.return_date,
        body.adults, body.currency, body.max_stops, body.departure_token, body.return_from.upper()))


async def _run_plan(request: Request, body: PlanIn) -> dict:
    if body.return_date and body.return_date < body.depart:
        raise HTTPException(400, tr("Дата возврата раньше вылета"))
    if not body.city and not body.place:
        raise HTTPException(400, tr("Укажи, куда едем"))
    place = Place(body.place.name, body.place.lat, body.place.lon) if body.place else None
    return await _trips(request).plan(body.origin.upper(), body.depart, body.return_date, body.adults, body.currency,
                                      body.radius_km, body.max_stops, city=body.city.upper() if body.city else None, place=place)


@app.post("/api/plan")
async def plan(request: Request, body: PlanIn, user: User = Depends(me)):
    return await _run_plan(request, body)


class SavedPlanIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    request: PlanIn
    ui: dict = Field(default_factory=dict)  # the form state, so the page can be restored as it was
    chosen_airport: str | None = Field(None, max_length=4)  # save one specific variant, not just the search


def _chosen_snapshot(result: dict, airport: str, previous: dict | None = None) -> dict | None:
    opt = find_option(result, airport)
    if not opt:
        # The variant vanished on refresh (sold out, schedule change): keep the last known one, flagged.
        return {**previous, "missing": True} if previous else None
    snap = {"airport": airport, "key": option_key(opt), "option": opt, "missing": False}
    if previous and previous.get("option", {}).get("price") is not None and opt.get("price") is not None:
        snap["price_change"] = round(opt["price"] - previous["option"]["price"])
    return snap


def _saved_view(request: Request, p: dict, with_result: bool) -> dict:
    s: Settings = request.app.state.settings
    age_h = (datetime.now() - datetime.fromisoformat(p["refreshed_at"])).total_seconds() / 3600
    res = p["result"]
    best = (res.get("options") or [{}])[0]
    out = {k: p[k] for k in ("id", "name", "ui", "created_at", "refreshed_at")}
    chosen = p.get("chosen")
    if chosen:
        o = chosen["option"]
        out["chosen"] = {"airport": chosen["airport"], "airport_name": o.get("airport_name"), "price_text": o.get("price_text"),
                         "via": [l["airport"] for l in (o.get("flight") or {}).get("layovers", [])],
                         "price_change": chosen.get("price_change"), "missing": chosen.get("missing", False)}
    out["outcome"] = p.get("outcome")
    out.update({
        "city": res.get("city"), "flag": res.get("flag"), "depart": p["request"]["depart"], "return_date": p["request"].get("return_date"),
        "best_price_text": best.get("price_text"), "best_airport": best.get("airport"),
        "age_hours": round(age_h, 1),
        # Past the flights cache window, refreshing will hit the APIs again (and spend searches).
        "stale": age_h > s.flights_cache_hours,
        "past": p["request"]["depart"] < date.today().isoformat(),
    })
    if with_result:
        out["result"] = res
    return out


@app.get("/api/plans/saved")
def saved_plans(request: Request, user: User = Depends(me)):
    return [_saved_view(request, p, False) for p in _repo(request).list_plans(user.id)]


@app.post("/api/plans/saved", status_code=201)
async def save_plan(request: Request, body: SavedPlanIn, user: User = Depends(me)):
    result = await _run_plan(request, body.request)  # just searched, so this comes from the cache
    chosen = _chosen_snapshot(result, body.chosen_airport) if body.chosen_airport else None
    if body.chosen_airport and not chosen:
        raise HTTPException(404, tr("Маршрут не найден"))
    pid = _repo(request).save_plan(user.id, body.name.strip(), body.request.model_dump(mode="json"), body.ui, result, chosen)
    return _saved_view(request, _repo(request).get_plan(pid, user.id), True)


@app.get("/api/plans/saved/{plan_id}")
def saved_plan(request: Request, plan_id: int, user: User = Depends(me)):
    p = _repo(request).get_plan(plan_id, user.id)
    if not p:
        raise HTTPException(404, tr("Маршрут не найден"))
    return _saved_view(request, p, True)


@app.post("/api/plans/saved/{plan_id}/refresh")
async def refresh_saved_plan(request: Request, plan_id: int, user: User = Depends(me)):
    p = _repo(request).get_plan(plan_id, user.id)
    if not p:
        raise HTTPException(404, tr("Маршрут не найден"))
    result = await _run_plan(request, PlanIn.model_validate(p["request"]))
    _repo(request).update_plan_result(plan_id, user.id, result)
    if p.get("chosen"):
        _repo(request).set_plan_chosen(plan_id, user.id, _chosen_snapshot(result, p["chosen"]["airport"], p["chosen"]))
    return _saved_view(request, _repo(request).get_plan(plan_id, user.id), True)


class OutcomeIn(BaseModel):
    taken: bool
    airport: str | None = Field(None, max_length=4)


@app.get("/api/trips/pending")
def pending_trips(request: Request, user: User = Depends(me)):
    """Saved routes whose dates are over and that still need a "did you go?" answer."""
    return [_saved_view(request, p, True) for p in _repo(request).plans_awaiting_answer(user.id)]


@app.post("/api/plans/saved/{plan_id}/outcome")
def plan_outcome(request: Request, plan_id: int, body: OutcomeIn, user: User = Depends(me)):
    p = _repo(request).get_plan(plan_id, user.id)
    if not p:
        raise HTTPException(404, tr("Маршрут не найден"))
    trip_id = record_outcome(_repo(request), _svc(request).places, p, body.taken, body.airport)
    return {"trip_id": trip_id}


@app.get("/api/stats")
def stats(request: Request, user: User = Depends(me)):
    return stats_for(_repo(request), _svc(request).places, user.id)


class VisitedIn(BaseModel):
    visited: bool


@app.put("/api/stats/countries/{iso2}")
def set_country(request: Request, iso2: str, body: VisitedIn, user: User = Depends(me)):
    code = iso2.upper()
    if len(code) != 2 or not code.isalpha():
        raise HTTPException(400, "iso2")
    _repo(request).set_visited(user.id, code, body.visited)
    return stats_for(_repo(request), _svc(request).places, user.id)


class AvatarIn(BaseModel):
    image: str = Field(max_length=500_000)


@app.put("/api/account/avatar")
def put_avatar(request: Request, body: AvatarIn, user: User = Depends(me)):
    try:
        mime, data = parse_avatar(body.image)
    except ValueError:
        raise HTTPException(400, tr("Нужна картинка PNG, JPEG или WebP до 300 КБ")) from None
    return {"avatar": _repo(request).set_avatar(user.id, mime, data)}


@app.delete("/api/account/avatar", status_code=204)
def delete_avatar(request: Request, user: User = Depends(me)):
    _repo(request).delete_avatar(user.id)


@app.get("/api/account/avatar")
def get_avatar(request: Request, user: User = Depends(me)):
    got = _repo(request).avatar(user.id)
    if not got:
        raise HTTPException(404)
    mime, data, _ = got
    # The URL carries ?v=<updated_at>, so a cached copy is never stale. nosniff keeps browsers from
    # treating the uploaded bytes as anything but the image type we checked.
    return Response(data, media_type=mime, headers={"Cache-Control": "private, max-age=31536000, immutable",
                                                     "X-Content-Type-Options": "nosniff"})


@app.get("/api/cities")
def search_cities(request: Request, q: str = ""):
    """Any town in the directory, not only ones with an airport: for marking where you've been."""
    p, lang = _svc(request).places, get_lang()
    return [{"code": c.code, "name": p.city_name(c.code, lang), "country": p.country_name(c.country_code, lang),
             "country_code": c.country_code} for c in p.search(q, 10, airports_only=False)]


@app.put("/api/stats/cities/{code}")
def add_city(request: Request, code: str, user: User = Depends(me)):
    places = _svc(request).places
    c = places.city(code)
    if not c or c.code != code.upper():  # city() also resolves airport codes; store cities only
        raise HTTPException(404, tr("Город не найден"))
    _repo(request).add_visited_city(user.id, c.code, c.name, c.country_code, c.lat, c.lon)
    return stats_for(_repo(request), places, user.id)


@app.delete("/api/stats/cities/{code}")
def remove_city(request: Request, code: str, user: User = Depends(me)):
    _repo(request).remove_visited_city(user.id, code.upper())
    return stats_for(_repo(request), _svc(request).places, user.id)


@app.delete("/api/trips/{trip_id}", status_code=204)
def delete_trip(request: Request, trip_id: int, user: User = Depends(me)):
    if not _repo(request).delete_trip(trip_id, user.id):
        raise HTTPException(404, tr("Маршрут не найден"))


@app.delete("/api/plans/saved/{plan_id}", status_code=204)
def delete_saved_plan(request: Request, plan_id: int, user: User = Depends(me)):
    if not _repo(request).delete_plan(plan_id, user.id):
        raise HTTPException(404, tr("Маршрут не найден"))


@app.get("/api/geocode")
async def geocode(request: Request, q: str = "", user: User = Depends(me)):
    if len(q.strip()) < 3:
        return []
    return await _trips(request).geocode(q[:120])


@app.get("/api/hotels")
async def hotels(request: Request, airport: str, check_in: date, nights: int = 1, adults: int = 1, currency: str = "cad",
                 user: User = Depends(me)):
    if not 1 <= nights <= 7:
        raise HTTPException(400, tr("Ночей: от 1 до 7"))
    return await _trips(request).hotels(airport.upper(), check_in, nights, adults, currency)


@app.get("/api/hotels/route")
async def hotel_route(request: Request, airport: str, lat: float, lon: float, arrive: datetime, depart: datetime,
                      user: User = Depends(me)):
    if not timedelta(0) < depart - arrive <= timedelta(days=7):
        raise HTTPException(400, tr("Вылет должен быть позже прилёта, но не больше чем через неделю"))
    try:
        return await _trips(request).hotel_route(airport.upper(), lat, lon, arrive.replace(tzinfo=None),
                                                 depart.replace(tzinfo=None))
    except SourceError as exc:
        raise HTTPException(400, str(exc)) from None


# --- places to stay ----------------------------------------------------------------
@app.post("/api/stays/search")
async def stays_search(request: Request, body: StaySearchIn, user: User = Depends(me)):
    return await request.app.state.stays.search(body)


class StayPricesIn(StaySearchIn):
    token: str = Field(..., min_length=1, max_length=300, pattern=r"^[A-Za-z0-9_\-=]+$")


@app.post("/api/stays/prices")
async def stay_prices(request: Request, body: StayPricesIn, user: User = Depends(me)):
    return await request.app.state.stays.prices(body, body.token)


@app.get("/api/stays/saved")
def saved_stays(request: Request, user: User = Depends(me)):
    return [saved_view(s) for s in _repo(request).list_stays(user.id)]


@app.post("/api/stays/saved", status_code=201)
def save_stay(request: Request, body: SavedStayIn, user: User = Depends(me)):
    sid = _repo(request).save_stay(user.id, body.model_dump(mode="json"))
    return next(saved_view(s) for s in _repo(request).list_stays(user.id) if s["id"] == sid)


@app.delete("/api/stays/saved/{stay_id}", status_code=204)
def delete_saved_stay(request: Request, stay_id: int, user: User = Depends(me)):
    if not _repo(request).delete_stay(stay_id, user.id):
        raise HTTPException(404, tr("Жильё не найдено"))


class DatesIn(BaseModel):
    origin: str = "YWG"
    destinations: list[str] = Field(..., min_length=1, max_length=3)
    depart_from: date
    depart_to: date
    nights: list[int] = Field(default_factory=lambda: [7], min_length=1, max_length=3)
    currency: str = Field("cad", pattern=r"^[a-zA-Z]{3}$")
    passengers: int = Field(1, ge=1, le=9)
    weekends: bool = False  # only Thu/Fri out, Sun/Mon back: 2-3 nights


@app.post("/api/dates")
async def best_dates(request: Request, body: DatesIn, user: User = Depends(me)):
    return await with_staleness(_best_dates(request, body))


async def _best_dates(request: Request, body: DatesIn) -> dict:
    if body.depart_to < body.depart_from:
        raise HTTPException(400, tr("Конец окна вылета раньше начала"))
    if (body.depart_to - body.depart_from).days > 180:
        raise HTTPException(400, tr("Окно вылета для календаря: не больше 180 дней"))
    nights = [2, 3] if body.weekends else sorted({n for n in body.nights if 1 <= n <= 30})
    if not nights:
        raise HTTPException(400, tr("Выбери длительность поездки"))
    svc, trips = _svc(request), _trips(request)
    cur = body.currency.lower()
    dests = [d.upper() for d in body.destinations]
    start = max(body.depart_from, date.today())
    if trips.google.name != "none":
        offers = await trips.calendar_offers(body.origin.upper(), dests, start, body.depart_to, nights, cur)
        source = "google"
    else:
        # Without SerpApi fall back to Travelpayouts' cache, which is sparse for small airports.
        params = SearchParams(origins=[body.origin], destinations=dests, depart_from=start, depart_to=body.depart_to,
                              min_nights=nights[0], max_nights=nights[-1], currency=cur, passengers=body.passengers)
        offers = [o for o in await svc.search(params) if o.nights in nights]
        source = "travelpayouts"
    if body.weekends:
        offers = [o for o in offers if is_weekend_trip(o)]
    m = date_matrix(offers)
    calendar: dict[str, list] = {}
    for (d, n), o in sorted(m["cells"].items()):
        calendar.setdefault(str(n), []).append({"date": d.isoformat(), "price": o.price, "price_text": money(o.price, cur),
                                                "destination": o.destination})
    return {
        "source": source,
        "calendar": calendar,
        "days": [{"date": d.isoformat(), "label": short_date(d)} for d in m["days"]],
        "nights": m["nights"],
        "cells": [{"date": d.isoformat(), "nights": n, "price": o.price, "price_text": money(o.price, cur)}
                  for (d, n), o in m["cells"].items()],
        "depart_weekdays": m["depart_weekdays"],
        "return_weekdays": m["return_weekdays"],
        "top": [offer_view(o, svc.places, body.passengers) for o in m["top"]],
    }


@app.post("/api/tours")
async def tours(request: Request, body: TourParams):
    t = _svc(request).tours
    packages = await t.find(body)
    return {"packages": [t.view(p, body.stars) for p in packages[:30]],
            "operators": [{"name": n, "url": u} for n, u in OPERATORS]}


@app.get("/api/reports")
def list_reports(request: Request, user: User = Depends(me)):
    return _repo(request).list_reports(user.id)


@app.get("/reports/{report_id}", response_class=HTMLResponse)
def report_page(request: Request, report_id: int, user: User = Depends(me)):
    page = _repo(request).report_html(report_id, user.id)
    if page is None:
        raise HTTPException(404, tr("Отчёт не найден"))
    return page


class PushSubscriptionIn(BaseModel):
    endpoint: str = Field(..., pattern=r"^https://", max_length=1000)
    keys: dict[str, str]
    expirationTime: float | None = None  # noqa: N815 (the browser's own field name)


@app.get("/api/push/key")
def push_key(request: Request, user: User = Depends(me)):
    return {"key": public_key(request.app.state.vapid)}


@app.post("/api/push/subscribe", status_code=204)
def push_subscribe(request: Request, body: PushSubscriptionIn, user: User = Depends(me)):
    if not {"p256dh", "auth"} <= set(body.keys):
        raise HTTPException(400, tr("Неполная подписка браузера"))
    _repo(request).add_push_subscription(user.id, body.model_dump(exclude_none=True))


@app.post("/api/push/unsubscribe", status_code=204)
def push_unsubscribe(request: Request, body: dict, user: User = Depends(me)):
    _repo(request).remove_push_subscription(user.id, str(body.get("endpoint", "")))


@app.post("/api/push/test")
async def push_test(request: Request, user: User = Depends(me)):
    s: Settings = request.app.state.settings
    repo = _repo(request)
    if not repo.push_subscriptions(user.id):
        raise HTTPException(400, tr("На этом аккаунте нет устройств с уведомлениями"))
    n = PushNotifier(request.app.state.vapid, push_contact(s), repo, user.id, f"{s.public_url.rstrip('/')}/#/search")
    await n.send(Report(title="F4C", html="", telegram=["✈️ F4C\n" + tr("Уведомления работают")], summary={}, worth_sending=True))
    return {"ok": True}


# The service worker must be served from the root to control the whole app, not just /static.
@app.get("/sw.js", include_in_schema=False)
def service_worker():
    return FileResponse(STATIC / "sw.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return FileResponse(STATIC / "manifest.webmanifest", media_type="application/manifest+json")


app.mount("/static", StaticFiles(directory=STATIC), name="static")


def _asset_version() -> str:
    """Content hash of the front-end files: a new deploy gets new asset URLs, so no CDN or browser keeps old ones."""
    h = hashlib.sha256()
    for f in sorted(STATIC.rglob("*")):
        if f.is_file() and f.name != "index.html":
            h.update(f.name.encode())
            h.update(f.read_bytes())
    return h.hexdigest()[:12]


ASSET_VERSION = _asset_version()


@app.middleware("http")
async def cache_headers(request: Request, call_next):
    resp = await call_next(request)
    if request.url.path.startswith("/static/"):
        # Versioned URLs never change; unversioned ones (fonts referenced from CSS) may, so keep those short.
        resp.headers["Cache-Control"] = ("public, max-age=31536000, immutable" if request.query_params.get("v")
                                         else "public, max-age=3600")
    return resp


@app.get("/", include_in_schema=False)
def index():
    html = (STATIC / "index.html").read_text()
    for asset in ("/static/style.css", "/static/app.js"):
        html = html.replace(f'"{asset}"', f'"{asset}?v={ASSET_VERSION}"')
    html = html.replace("</head>", f'<script>window.F4C_V = "{ASSET_VERSION}";</script>\n</head>', 1)
    # The page itself must always be fresh, otherwise it keeps pointing at old assets.
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})

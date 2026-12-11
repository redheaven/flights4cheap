"""Domain types: what a watch asks for and what a price source returns."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.i18n import tr
from pydantic import BaseModel, Field, field_validator, model_validator

TripType = Literal["round_trip", "one_way"]


def _codes(values: list[str]) -> list[str]:
    return sorted({v.strip().upper() for v in values if v and v.strip()})


class SearchParams(BaseModel):
    """Everything a search or a saved watch can be narrowed by."""

    origins: list[str] = Field(default_factory=lambda: ["YWG"], min_length=1, max_length=5)
    destinations: list[str] = Field(default_factory=list, max_length=30)  # empty = anywhere
    exclude_destinations: list[str] = Field(default_factory=list)
    countries: list[str] = Field(default_factory=list)
    exclude_countries: list[str] = Field(default_factory=list)

    trip_type: TripType = "round_trip"
    depart_from: date = Field(default_factory=lambda: date.today() + timedelta(days=7))
    depart_to: date = Field(default_factory=lambda: date.today() + timedelta(days=90))
    min_nights: int = Field(3, ge=0, le=60)
    max_nights: int = Field(14, ge=0, le=60)
    depart_weekdays: list[int] = Field(default_factory=list)  # 0 = Monday
    return_weekdays: list[int] = Field(default_factory=list)

    max_stops: int | None = Field(None, ge=0, le=3)
    max_duration_hours: float | None = Field(None, gt=0, le=72)
    max_price: float | None = Field(None, gt=0)
    airlines_include: list[str] = Field(default_factory=list)
    airlines_exclude: list[str] = Field(default_factory=list)
    currency: str = Field("cad", pattern=r"^[a-zA-Z]{3}$")
    passengers: int = Field(1, ge=1, le=9)
    origin_radius_km: int = Field(0, ge=0, le=500)  # also fly from nearby airports, cheapest wins
    dest_radius_km: int = Field(0, ge=0, le=500)
    bags: Literal["none", "cabin", "checked"] = "none"  # low-cost fares get the airline's bag fee added

    @field_validator(
        "origins", "destinations", "exclude_destinations", "countries",
        "exclude_countries", "airlines_include", "airlines_exclude",
    )
    @classmethod
    def _normalize_codes(cls, v: list[str]) -> list[str]:
        return _codes(v)

    @field_validator("depart_weekdays", "return_weekdays")
    @classmethod
    def _weekdays(cls, v: list[int]) -> list[int]:
        if any(d < 0 or d > 6 for d in v):
            raise ValueError(tr("Дни недели: от 0 (пн) до 6 (вс)"))
        return sorted(set(v))

    @field_validator("currency")
    @classmethod
    def _currency(cls, v: str) -> str:
        return v.lower()

    @model_validator(mode="after")
    def _ranges(self) -> "SearchParams":
        if self.depart_to < self.depart_from:
            raise ValueError(tr("Конец окна вылета раньше начала"))
        if (self.depart_to - self.depart_from).days > 366:
            raise ValueError(tr("Окно вылета больше года"))
        if self.max_nights < self.min_nights:
            raise ValueError(tr("Максимум ночей меньше минимума"))
        return self


SUN_DESTINATIONS = ["CUN", "PVR", "SJD", "PUJ", "VRA", "MBJ"]


class TourParams(BaseModel):
    """A package holiday: return flight plus a resort for the same dates."""

    origin: str = "YWG"
    destinations: list[str] = Field(default_factory=lambda: list(SUN_DESTINATIONS), min_length=1, max_length=10)
    depart_from: date = Field(default_factory=lambda: date.today() + timedelta(days=14))
    depart_to: date = Field(default_factory=lambda: date.today() + timedelta(days=120))
    nights: int = Field(7, ge=2, le=21)
    nights_flex: int = Field(1, ge=0, le=3)
    adults: int = Field(2, ge=1, le=6)
    min_stars: int = Field(0, ge=0, le=5)  # legacy "N stars and up"; kept so older saved watches still load
    stars: list[int] = Field(default_factory=lambda: [3, 4, 5], max_length=4)  # exact star ratings; empty = any
    all_inclusive: bool = True
    max_price_pp: float | None = Field(None, gt=0)
    max_stops: int | None = Field(1, ge=0, le=3)
    currency: str = Field("cad", pattern=r"^[a-zA-Z]{3}$")

    @field_validator("destinations")
    @classmethod
    def _dests(cls, v: list[str]) -> list[str]:
        return _codes(v)

    @field_validator("stars")
    @classmethod
    def _stars(cls, v: list[int]) -> list[int]:
        if any(s < 2 or s > 5 for s in v):
            raise ValueError("stars: 2..5")
        return sorted(set(v))

    @model_validator(mode="before")
    @classmethod
    def _legacy_min_stars(cls, data):
        # Watches saved before exact star choice had only min_stars.
        if isinstance(data, dict) and "stars" not in data and data.get("min_stars"):
            data = {**data, "stars": list(range(max(2, int(data["min_stars"])), 6))}
        return data

    @field_validator("origin")
    @classmethod
    def _origin(cls, v: str) -> str:
        return v.upper()

    @field_validator("currency")
    @classmethod
    def _currency(cls, v: str) -> str:
        return v.lower()

    @model_validator(mode="after")
    def _window(self) -> "TourParams":
        if self.depart_to < self.depart_from:
            raise ValueError(tr("Конец окна вылета раньше начала"))
        if (self.depart_to - self.depart_from).days > 366:
            raise ValueError(tr("Окно вылета больше года"))
        return self

    def as_search(self) -> SearchParams:
        return SearchParams(
            origins=[self.origin], destinations=self.destinations, trip_type="round_trip",
            depart_from=self.depart_from, depart_to=self.depart_to,
            min_nights=max(1, self.nights - self.nights_flex), max_nights=self.nights + self.nights_flex,
            max_stops=self.max_stops, currency=self.currency, passengers=self.adults,
        )


class WatchIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    active: bool = True
    kind: Literal["flights", "tours"] = "flights"
    params: SearchParams = Field(default_factory=SearchParams)
    tour: TourParams = Field(default_factory=TourParams)
    top_n: int = Field(10, ge=1, le=50)
    alert_drop_pct: float = Field(10, ge=0, le=90)
    report_always: bool = True  # False: only report when there is a drop or a new low
    verify_top: int = Field(0, ge=0, le=5)  # re-check the N cheapest in Google Flights; costs API credits
    target_price: float | None = Field(None, gt=0)  # message right away when the best fare reaches it


class Watch(WatchIn):
    id: int
    created_at: datetime


@dataclass(frozen=True)
class Leg:
    """One separately booked flight of a self-transfer itinerary."""

    origin_airport: str
    destination_airport: str
    depart_at: datetime
    arrive_at: datetime  # estimated when the airline doesn't say
    airline: str
    price: float
    link: str = ""


@dataclass(frozen=True)
class Offer:
    origin: str
    destination: str
    depart_at: datetime
    return_at: datetime | None
    price: float
    currency: str
    airline: str = ""
    flight_number: str = ""
    stops: int = 0
    return_stops: int = 0
    duration_minutes: int = 0
    return_duration_minutes: int = 0
    origin_airport: str = ""
    destination_airport: str = ""
    link: str = ""
    source: str = ""
    legs: tuple[Leg, ...] = ()  # set for self-transfer: every flight to book, outbound then return
    bag_fee: float = 0  # per passenger, already in price: the low-cost airline's typical bag fee

    @property
    def airlines(self) -> set[str]:
        return {leg.airline for leg in self.legs} or ({self.airline} if self.airline else set())

    @property
    def nights(self) -> int | None:
        if self.return_at is None:
            return None
        return (self.return_at.date() - self.depart_at.date()).days


@dataclass(frozen=True)
class PriceStats:
    """What earlier runs of the same watch saw for one destination."""

    previous: float | None = None
    lowest: float | None = None
    median: float | None = None
    samples: int = 0


@dataclass(frozen=True)
class Deal:
    offer: Offer
    stats: PriceStats = field(default_factory=PriceStats)
    change_pct: float | None = None
    new_low: bool = False
    big_drop: bool = False
    verified: dict | None = None
    package: dict | None = None  # set for tour watches: hotel and price breakdown

    @property
    def flagged(self) -> bool:
        return self.new_low or self.big_drop


class Profile(BaseModel):
    """The traveller: drives layover, baggage and visa checks, and when and where reports go."""

    lang: Literal["ru", "uk", "en"] = "ru"
    home: str = "YWG"  # city code: reports and new searches cover all of its airports
    timezone: str = "America/Winnipeg"
    timezone_auto: bool = True  # follow the browser's timezone
    report_time: str = Field("08:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    channels: list[Literal["telegram", "email", "push"]] = Field(default_factory=lambda: ["telegram"])
    telegram_chat_id: str = Field("", pattern=r"^-?\d{0,20}$")
    passport: str = Field("UA", pattern=r"^[A-Za-z]{2}$")
    visas: list[str] = Field(default_factory=lambda: ["CA", "US"])
    min_layover_minutes: int = Field(120, ge=30, le=720)
    max_layover_minutes: int = Field(1440, ge=60, le=2880)
    self_transfer_minutes: int = Field(240, ge=60, le=1440)
    carry_on_bags: int = Field(1, ge=0, le=2)
    currency: Literal["cad", "usd", "eur", "nok"] = "cad"  # default for new searches, routes and tours
    hotel_after_hours: float = Field(6, ge=2, le=24)
    avoid_visa_transits: bool = True
    onboarded: bool = True  # False only for a brand-new account until the welcome steps are done

    @field_validator("visas")
    @classmethod
    def _visas(cls, v: list[str]) -> list[str]:
        return _codes(v)

    @field_validator("passport", "home")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(tr("Неизвестный часовой пояс")) from None
        return v

    @field_validator("channels")
    @classmethod
    def _channels(cls, v: list[str]) -> list[str]:
        return sorted(set(v))


@dataclass(frozen=True)
class Segment:
    from_code: str
    to_code: str
    depart_at: datetime
    arrive_at: datetime
    airline: str = ""
    flight_number: str = ""
    minutes: int = 0
    from_name: str = ""
    to_name: str = ""
    airplane: str = ""
    airline_logo: str = ""
    overnight: bool = False


@dataclass(frozen=True)
class Layover:
    airport: str
    minutes: int
    name: str = ""
    overnight: bool = False
    next_airport: str = ""  # differs from airport when you must change airports

    @property
    def changes_airport(self) -> bool:
        return bool(self.next_airport) and self.next_airport != self.airport


@dataclass(frozen=True)
class Itinerary:
    segments: tuple[Segment, ...]
    layovers: tuple[Layover, ...]
    price: float | None
    currency: str
    total_minutes: int = 0
    departure_token: str = ""
    extensions: tuple[str, ...] = ()

    @property
    def origin(self) -> str:
        return self.segments[0].from_code

    @property
    def destination(self) -> str:
        return self.segments[-1].to_code


@dataclass(frozen=True)
class FlightResults:
    itineraries: list[Itinerary]
    google_url: str = ""
    price_level: str = ""  # low / typical / high, from Google's price insights
    typical_low: float | None = None
    typical_high: float | None = None


@dataclass(frozen=True)
class Hotel:
    name: str
    price: float | None
    currency: str
    rating: float | None = None
    reviews: int = 0
    stars: int | None = None
    lat: float | None = None
    lon: float | None = None
    link: str = ""
    thumbnail: str = ""
    amenities: tuple[str, ...] = ()
    total: float | None = None  # whole stay, when Google gives it
    token: str = ""  # Google's property id, for per-site prices
    kind: str = ""  # "hotel" or "vacation rental"


class StaySearchIn(BaseModel):
    """Places to stay in a city for exact dates."""

    city: str = Field(..., min_length=2, max_length=80)
    check_in: date
    check_out: date
    adults: int = Field(2, ge=1, le=8)
    rentals: bool = False  # whole flats and houses instead of hotels
    currency: str = Field("cad", pattern=r"^[a-zA-Z]{3}$")

    @field_validator("city")
    @classmethod
    def _city(cls, v: str) -> str:
        return " ".join(v.split())

    @field_validator("currency")
    @classmethod
    def _currency(cls, v: str) -> str:
        return v.lower()

    @model_validator(mode="after")
    def _dates(self) -> "StaySearchIn":
        if self.check_out <= self.check_in:
            raise ValueError(tr("Выезд должен быть позже заезда"))
        if (self.check_out - self.check_in).days > 30:
            raise ValueError(tr("Не больше 30 ночей"))
        return self

    @property
    def nights(self) -> int:
        return (self.check_out - self.check_in).days


class SavedStayIn(StaySearchIn):
    """A stay kept in favourites: found here, or an Airbnb listing added by hand."""

    name: str = Field(..., min_length=1, max_length=120)
    source: str = Field("", max_length=40)
    url: str = Field("", max_length=1000)
    total: float | None = Field(None, gt=0)  # whole stay
    thumbnail: str = Field("", max_length=1000)
    rating: float | None = Field(None, ge=0, le=5)

    @field_validator("url", "thumbnail")
    @classmethod
    def _http(cls, v: str) -> str:
        # Shown as links and images, so only plain web addresses (no javascript: or data:).
        v = v.strip()
        if v and not v.lower().startswith(("https://", "http://")):
            raise ValueError(tr("Ссылка должна начинаться с https://"))
        return v

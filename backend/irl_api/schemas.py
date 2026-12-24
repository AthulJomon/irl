"""Request and response shapes. These follow the "API contract" section of the spec exactly."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .clock import IST


def ist(dt: datetime | None) -> datetime | None:
    """Times go out in Asia/Kolkata with whole seconds, e.g. 2026-12-24T20:30:00+05:30."""
    if dt is None:
        return None
    return dt.astimezone(IST).replace(microsecond=0)


class Category(StrEnum):
    Music = "Music"
    Food = "Food"
    Outdoors = "Outdoors"
    Art = "Art"
    Meetups = "Meetups"


class Platform(StrEnum):
    instagram = "instagram"
    x = "x"
    reddit = "reddit"
    meetup = "meetup"
    listing = "listing"
    telegram = "telegram"
    whatsapp = "whatsapp"
    user = "user"


class ErrorOut(BaseModel):
    error: str = Field(examples=["not_found"])
    message: str = Field(examples=["Event not found."])


class Location(BaseModel):
    lng: float = Field(ge=-180, le=180, examples=[77.6408])
    lat: float = Field(ge=-90, le=90, examples=[12.9784])


# ---- events ---------------------------------------------------------------------------------


class MeListItem(BaseModel):
    going: bool
    saved: bool


class MeDetail(BaseModel):
    going: bool
    saved: bool
    confirmed: bool
    flagged: bool


class EventListItem(BaseModel):
    model_config = ConfigDict(json_schema_extra={"description": "One pin on the map."})

    id: str = Field(examples=["evt_01JFZ6Q3J5Y2W9C1N7XKQ4T8RB"])
    title: str
    category: Category
    vibe: str | None = Field(examples=["Buzzing"])
    starts_at: datetime
    ends_at: datetime | None
    location: Location
    locality: str
    going_count: int
    trust_score: float
    rank: float
    source_summary: str = Field(examples=["Found on Instagram · matched 3 posts"])
    me: MeListItem | None = Field(default=None, description="Present only on signed-in calls.")


class Window(BaseModel):
    from_: datetime = Field(alias="from", serialization_alias="from")
    to: datetime

    model_config = ConfigDict(populate_by_name=True)


class EventList(BaseModel):
    events: list[EventListItem]
    window: Window


class VenueOut(BaseModel):
    id: str = Field(examples=["ven_01JFZ6Q3J5Y2W9C1N7XKQ4T8RB"])
    name: str
    address: str | None
    locality: str
    verified_host: bool


class SourceGroup(BaseModel):
    platform: Platform
    count: int
    summary: str = Field(examples=["3 Instagram posts from 2 accounts"])
    urls: list[str]
    last_seen_at: datetime


class Verification(BaseModel):
    by: str = Field(examples=["venue"])
    at: datetime


class EventDetail(EventListItem):
    price_inr: int | None = Field(description="0 for free, null for unknown.")
    crowd: str = Field(examples=["Packed"])
    distance_km: float | None = Field(default=None, description="Only when `near` is sent.")
    status: str = Field(examples=["live"])
    venue: VenueOut
    sources: list[SourceGroup]
    verification: Verification | None
    me: MeDetail | None = Field(default=None, description="Present only on signed-in calls.")


# ---- signals and flags ------------------------------------------------------------------------


class SignalType(StrEnum):
    going = "going"
    saved = "saved"
    confirm = "confirm"


class SignalOut(BaseModel):
    going_count: int
    me: MeDetail


class FlagReason(StrEnum):
    not_happening = "not_happening"
    wrong_details = "wrong_details"
    not_an_event = "not_an_event"
    unsafe = "unsafe"


class FlagIn(BaseModel):
    reason: FlagReason
    note: str | None = Field(default=None, max_length=280)


class FlagOut(BaseModel):
    event_id: str
    reason: FlagReason


class SavedList(BaseModel):
    events: list[EventListItem]


# ---- venues ---------------------------------------------------------------------------------


class VenueSearchItem(BaseModel):
    venue_id: str | None = Field(default=None, description="Set for venues already in irl.")
    name: str
    address: str | None
    locality: str | None
    location: Location
    source: str = Field(examples=["irl"], description="irl or geocoder")


class VenueSearch(BaseModel):
    venues: list[VenueSearchItem]


# ---- drops ----------------------------------------------------------------------------------


class PreviewIn(BaseModel):
    url: str = Field(examples=["https://www.instagram.com/p/..."])

    @field_validator("url")
    @classmethod
    def _http(cls, v: str) -> str:
        v = v.strip()
        if not (v.startswith("https://") or v.startswith("http://")) or len(v) > 2000:
            raise ValueError("must be an http(s) link")
        return v


class Draft(BaseModel):
    title: str | None
    category: Category | None
    starts_at: datetime | None
    ends_at: datetime | None
    venue_name: str | None
    locality: str | None
    location: Location | None
    price_inr: int | None


class PreviewOut(BaseModel):
    draft: Draft
    confidence: float = Field(ge=0, le=1)
    existing_event_id: str | None


class NewVenue(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    location: Location
    locality: str = Field(min_length=1, max_length=100)
    address: str | None = Field(default=None, max_length=300)


class DropIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    category: Category
    starts_at: datetime
    ends_at: datetime | None = None
    venue_id: str | None = None
    venue: NewVenue | None = None
    price_inr: int | None = Field(default=None, ge=0, le=1_000_000)
    source_url: str | None = Field(default=None, max_length=2000)


class DropOut(BaseModel):
    event_id: str
    status: str = Field(examples=["pending"])


# ---- auth -----------------------------------------------------------------------------------


class OtpRequestIn(BaseModel):
    phone: str = Field(examples=["+919876543210"])


class OtpRequestOut(BaseModel):
    expires_in: int = Field(description="Seconds until the code expires.")


class OtpVerifyIn(BaseModel):
    phone: str
    code: str = Field(min_length=4, max_length=8)


class GoogleIn(BaseModel):
    id_token: str = Field(min_length=10)


class UserOut(BaseModel):
    id: str = Field(examples=["usr_01JFZ6Q3J5Y2W9C1N7XKQ4T8RB"])
    display_name: str | None
    scout_points: int


class TokenOut(BaseModel):
    token: str
    user: UserOut


class Health(BaseModel):
    status: str = "ok"
    database: str
    redis: str

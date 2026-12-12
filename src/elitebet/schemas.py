"""Pydantic models for decrypted Elitebet www API payloads."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ErrorObj(BaseModel):
    ERRORCODE: int = 0
    ERRORDESC: str = ""


class TeamSide(BaseModel):
    teamname: str
    teamcode: str | None = None


class BetProduct(BaseModel):
    btype: str = ""
    price: float | None = None
    mod1: float | int | None = None
    mod2: float | int | None = None


class ProductMenuSection(BaseModel):
    status: bool = False
    betproducts: dict[str, BetProduct] = Field(default_factory=dict)
    label: str | None = None


class SubmarketRef(BaseModel):
    eventid: int
    desc: str = ""
    sgm: bool = False


class SubmarketGroup(BaseModel):
    submarkets: list[SubmarketRef] = Field(default_factory=list)
    sgm: bool = False
    grouplabel: str | None = None


class SportEvent(BaseModel):
    eventid: int
    teama: TeamSide
    teamb: TeamSide
    outcometime: str
    sport: str = "Basketball"
    eventdesc: str = "NBA"
    productmenu: dict[str, ProductMenuSection] = Field(default_factory=dict)
    totalover: float | None = None
    submarketgroup: list[SubmarketGroup] = Field(default_factory=list)
    submarkets: list[SubmarketRef] = Field(default_factory=list)


class Competitor(BaseModel):
    compname: str
    fixedwin: float
    compid: int | None = None
    teamcode: str | None = None


class SportMarket(BaseModel):
    eventid: int
    parenteventid: int | None = None
    eventdesc: str = ""
    marketdesc: str | None = None
    desc: str | None = None
    competitors: list[Competitor] = Field(default_factory=list)
    selections: list[dict[str, Any]] = Field(default_factory=list)
    runners: list[dict[str, Any]] = Field(default_factory=list)

    @property
    def market_label(self) -> str:
        return self.eventdesc or self.marketdesc or self.desc or "special"


class GetEventMatchData(BaseModel):
    sportevent: SportEvent | None = None
    ERROBJ: ErrorObj | None = None


class GetEventCompData(BaseModel):
    sportmarket: SportMarket | None = None
    ERROBJ: ErrorObj | None = None


class GetEventMatchEnvelope(BaseModel):
    error: bool = False
    desc: str = ""
    data: GetEventMatchData | None = None


class GetEventCompEnvelope(BaseModel):
    error: bool = False
    desc: str = ""
    data: GetEventCompData | None = None


def parse_get_event_match(payload: dict[str, Any]) -> GetEventMatchEnvelope:
    """Validate a decrypted ``GetEventMatch`` response."""
    return GetEventMatchEnvelope.model_validate(payload)


def parse_get_event_comp(payload: dict[str, Any]) -> GetEventCompEnvelope:
    """Validate a decrypted ``GetEventComp`` response."""
    return GetEventCompEnvelope.model_validate(payload)


def errobj_message(errobj: ErrorObj | None) -> str | None:
    if errobj and errobj.ERRORCODE != 0:
        return errobj.ERRORDESC or f"error {errobj.ERRORCODE}"
    return None


def envelope_error(
    envelope: GetEventMatchEnvelope | GetEventCompEnvelope,
) -> str | None:
    if envelope.error and envelope.desc:
        return envelope.desc
    if envelope.data:
        return errobj_message(envelope.data.ERROBJ)
    return None
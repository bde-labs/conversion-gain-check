import datetime
import json
import string
from fractions import Fraction
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

MAX_BYTES = 1000000
KINDS = ("casualty", "theft", "condemnation")
USES = ("main_home", "personal", "business_or_investment_realty", "other_business")
TAXPAYERS = ("individual", "c_corp", "partnership_c_controlled", "other")
PAID_TO = ("owner", "lienholder", "taxes")
CATEGORIES = ("award", "interest", "relocation", "unscheduled_contents", "other")


class InputError(Exception):
    pass


class Finding(NamedTuple):
    check: str
    severity: str
    message: str

    def line(self, name: str) -> str:
        return "%s %s %s: %s" % (name, self.check, self.severity, self.message)


class Payment(NamedTuple):
    date: datetime.date
    amount: Fraction
    paid_to: str
    category: str


class Replacement(NamedTuple):
    id: str
    acquired: datetime.date
    cost: Fraction
    completed: Optional[datetime.date]
    related: bool
    unrelated_on: Optional[datetime.date]


class Stated(NamedTuple):
    gain: Optional[Fraction]
    recognized: Optional[Fraction]
    postponed: Optional[Fraction]
    deadline: Optional[datetime.date]
    bases: Dict[str, Fraction]


class Worksheet(NamedTuple):
    kind: str
    use: str
    disaster: bool
    taxpayer: str
    year_end: Tuple[int, int]
    event: datetime.date
    threat: Optional[datetime.date]
    basis: Fraction
    payments: List[Payment]
    expenses: Fraction
    assessment: Fraction
    excluded: Fraction
    others: List[Fraction]
    replacements: List[Replacement]
    extended: Optional[datetime.date]
    stated: Stated


def _no_float(text: str) -> Any:
    raise InputError("a float literal is not allowed; use a decimal string")


def _no_const(text: str) -> Any:
    raise InputError("invalid JSON constant " + text)


def show(text: str) -> str:
    return "".join(c if 32 <= ord(c) < 127 else "?" for c in text)[:40]


def obj(x: Any, what: str, req: List[str], opt: List[str]) -> Dict[str, Any]:
    if not isinstance(x, dict):
        raise InputError("%s must be an object" % what)
    for k in x:
        if k not in req and k not in opt:
            raise InputError("%s: unknown key %s" % (what, show(str(k))))
    for k in req:
        if k not in x:
            raise InputError("%s: missing key %s" % (what, k))
    return x


def flag(x: Any, what: str) -> bool:
    if not isinstance(x, bool):
        raise InputError("%s must be true or false" % what)
    return x


def text(x: Any, what: str, allowed: Tuple[str, ...]) -> str:
    if not isinstance(x, str) or x not in allowed:
        raise InputError("%s must be one of %s" % (what, ", ".join(allowed)))
    return x


def money(x: Any, what: str, zero: bool = True) -> Fraction:
    if not isinstance(x, str):
        raise InputError("%s must be a decimal string" % what)
    parts = x.split(".")
    ok = 1 <= len(parts) <= 2 and all(p != "" and all(c in string.digits for c in p) for p in parts)
    if not ok or len(parts[0]) > 12 or (len(parts) == 2 and len(parts[1]) > 2):
        raise InputError("%s must be a non-negative decimal string with at most 2 decimals" % what)
    value = Fraction(x)
    if value == 0 and not zero:
        raise InputError("%s must be greater than 0" % what)
    return value


def day(x: Any, what: str) -> datetime.date:
    ok = isinstance(x, str) and len(x) == 10 and x[4] == "-" and x[7] == "-"
    ok = ok and all(c in string.digits for c in x[:4] + x[5:7] + x[8:])
    if not ok:
        raise InputError("%s must be a date written YYYY-MM-DD" % what)
    try:
        d = datetime.date(int(x[:4]), int(x[5:7]), int(x[8:]))
    except ValueError:
        raise InputError("%s is not a real date" % what)
    if not 2000 <= d.year <= 2090:
        raise InputError("%s must be in the years 2000 to 2090" % what)
    return d


def opt_day(o: Dict[str, Any], key: str, what: str) -> Optional[datetime.date]:
    return day(o[key], what + "." + key) if key in o else None


def year_end(x: Any) -> Tuple[int, int]:
    ok = isinstance(x, str) and len(x) == 5 and x[2] == "-" and all(c in string.digits for c in x[:2] + x[3:])
    if not ok:
        raise InputError("tax_year_end_month_day must be written MM-DD")
    try:
        datetime.date(2001, int(x[:2]), int(x[3:]))
    except ValueError:
        raise InputError("tax_year_end_month_day is not a real month and day")
    return (int(x[:2]), int(x[3:]))


def rows(x: Any, what: str, low: int, high: int) -> List[Any]:
    if not isinstance(x, list) or not low <= len(x) <= high:
        raise InputError("%s must list %d to %d entries" % (what, low, high))
    return x


def parse_payment(x: Any, what: str) -> Payment:
    o = obj(x, what, ["date", "amount", "paid_to", "category"], [])
    return Payment(day(o["date"], what + ".date"), money(o["amount"], what + ".amount", False), text(o["paid_to"], what + ".paid_to", PAID_TO),
                   text(o["category"], what + ".category", CATEGORIES))


def parse_replacement(x: Any, what: str) -> Replacement:
    o = obj(x, what, ["id", "acquired_on", "cost", "from_related_person"], ["completed_on", "related_seller_bought_from_unrelated_on"])
    rid = o["id"]
    if not isinstance(rid, str) or not 1 <= len(rid) <= 20 or not all(c in string.ascii_letters + string.digits + "_-" for c in rid):
        raise InputError("%s.id must be 1 to 20 letters, digits, - or _" % what)
    return Replacement(rid, day(o["acquired_on"], what + ".acquired_on"), money(o["cost"], what + ".cost", False), opt_day(o, "completed_on", what),
                       flag(o["from_related_person"], what + ".from_related_person"), opt_day(o, "related_seller_bought_from_unrelated_on", what))


def parse_stated(x: Any, ids: List[str]) -> Stated:
    o = obj(x, "stated", [], ["gain", "recognized", "postponed", "deadline", "bases"])
    bases = o.get("bases", {})
    if not isinstance(bases, dict):
        raise InputError("stated.bases must be an object keyed by replacement id")
    for k in bases:
        if k not in ids:
            raise InputError("stated.bases: unknown replacement %s" % show(str(k)))
    return Stated(money(o["gain"], "stated.gain") if "gain" in o else None, money(o["recognized"], "stated.recognized") if "recognized" in o else None,
                  money(o["postponed"], "stated.postponed") if "postponed" in o else None, opt_day(o, "deadline", "stated"),
                  {k: money(v, "stated.bases." + k) for k, v in bases.items()})


def parse_worksheet(raw: Any) -> Worksheet:
    o = obj(raw, "worksheet", ["kind", "property_use", "federally_declared_disaster", "taxpayer_type", "tax_year_end_month_day", "event_date", "adjusted_basis",
                               "payments", "expenses", "special_assessment_retained", "excluded_121_gain", "other_realized_gains_this_year", "replacements"],
            ["threat_date", "extended_deadline", "stated"])
    payments = [parse_payment(r, "payments[%d]" % i) for i, r in enumerate(rows(o["payments"], "payments", 1, 100))]
    reps = [parse_replacement(r, "replacements[%d]" % i) for i, r in enumerate(rows(o["replacements"], "replacements", 0, 20))]
    ids = [r.id for r in reps]
    if len(set(ids)) != len(ids):
        raise InputError("replacement ids must be unique")
    return Worksheet(text(o["kind"], "kind", KINDS), text(o["property_use"], "property_use", USES), flag(o["federally_declared_disaster"], "federally_declared_disaster"),
                     text(o["taxpayer_type"], "taxpayer_type", TAXPAYERS), year_end(o["tax_year_end_month_day"]), day(o["event_date"], "event_date"),
                     opt_day(o, "threat_date", "worksheet"), money(o["adjusted_basis"], "adjusted_basis"), payments, money(o["expenses"], "expenses"),
                     money(o["special_assessment_retained"], "special_assessment_retained"), money(o["excluded_121_gain"], "excluded_121_gain"),
                     [money(v, "other_realized_gains_this_year entry") for v in rows(o["other_realized_gains_this_year"], "other_realized_gains_this_year", 0, 20)],
                     reps, opt_day(o, "extended_deadline", "worksheet"), parse_stated(o.get("stated", {}), ids))


def load_worksheet(data: bytes) -> Worksheet:
    if len(data) > MAX_BYTES:
        raise InputError("file is larger than %d bytes" % MAX_BYTES)
    try:
        raw = json.loads(data.decode("utf-8"), parse_float=_no_float, parse_constant=_no_const)
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise InputError("not valid UTF-8 JSON")
    return parse_worksheet(raw)

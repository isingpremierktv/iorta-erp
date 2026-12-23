"""Room rate engine: turns a room visit into charge lines.

Pure calculation, no database: give it the rules, the check-in and
check-out times and the food and drink spend, and it returns the bill
lines. That keeps it easy to test and lets the rate simulator use the
exact same code as the real checkout.

How a bill is built:
1. Every minute of the visit is matched to the winning rule: the rule
   whose days, dates, holiday setting and time band fit, with the highest
   priority (a single-room rule beats a room-type rule, which beats an
   all-rooms rule when priorities tie). Time bands that run past midnight
   belong to the business day they started on.
2. Consecutive minutes under the same rule form a segment, charged per
   minute or per block (with grace minutes and rounding), optionally with
   an hourly price ladder.
3. The rule in force at check-in applies its minimum charge.
4. Each segment's consumable minimum (per room or per person, per hour)
   is added up, and whatever the guests did not spend on eligible food
   and drinks is charged as "unconsumed".
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
CENT = Decimal("0.01")


def money(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class Rule:
    id: int
    name: str
    band_start: time
    band_end: time
    priority: int = 100
    room_type_id: int | None = None
    room_id: int | None = None
    weekdays: frozenset[str] = frozenset(WEEKDAYS)
    date_from: date | None = None
    date_to: date | None = None
    holiday_mode: str = "any"            # any | holiday_only | not_holiday | eve_of_holiday
    charge_mode: str = "per_block"       # per_minute | per_block | none
    block_minutes: int | None = 60
    price_per_block: Decimal | None = None
    price_per_minute: Decimal | None = None
    rounding: str = "up"                 # up | nearest | down
    grace_minutes: int = 0
    min_charge_minutes: int | None = None
    min_charge_amount: Decimal | None = None
    consumable_per_hour: Decimal | None = None
    consumable_basis: str = "room"       # room | person
    min_persons: int | None = None
    hour_count_mode: str = "started_hour"  # started_hour | after_grace
    hour_grace_minutes: int = 0
    fixed_room_fee: Decimal = Decimal("0")
    discount_pct: Decimal = Decimal("0")
    ladder: dict[int, Decimal] = field(default_factory=dict)  # from_hour -> price per hour


@dataclass
class Visit:
    check_in: datetime
    check_out: datetime
    room_id: int
    room_type_id: int
    pax: int = 1
    eligible_spend: Decimal = Decimal("0")  # food and drinks that count toward the consumable


@dataclass
class ChargeLine:
    kind: str            # time | minimum_charge | consumable_balance | fixed_fee | discount
    rule_id: int | None
    start_at: datetime | None
    end_at: datetime | None
    minutes: int | None
    description: str
    amount: Decimal


@dataclass
class Bill:
    lines: list[ChargeLine]
    consumable_required: Decimal
    consumable_spent: Decimal

    @property
    def total(self) -> Decimal:
        return money(sum((l.amount for l in self.lines), Decimal("0")))


class NoRuleError(Exception):
    pass


def business_date(t: datetime, day_start: time) -> date:
    """06:00 day start: 1:30 AM Saturday still belongs to Friday."""
    start = datetime.combine(t.date(), day_start)
    return t.date() if t >= start else t.date() - timedelta(days=1)


def _in_band(rule: Rule, t: datetime, bdate: date, day_start: time) -> bool:
    """Is minute t inside the rule's band on business date bdate?"""
    start = datetime.combine(bdate, rule.band_start)
    if rule.band_start < day_start:
        start += timedelta(days=1)  # a band starting after midnight, e.g. 01:00
    end = datetime.combine(start.date(), rule.band_end)
    if end <= start:
        end += timedelta(days=1)    # runs past midnight
    return start <= t < end


def _rule_applies(rule: Rule, visit: Visit, t: datetime, holidays: set[date], day_start: time) -> bool:
    if rule.room_id is not None and rule.room_id != visit.room_id:
        return False
    if rule.room_type_id is not None and rule.room_type_id != visit.room_type_id:
        return False
    bdate = business_date(t, day_start)
    if WEEKDAYS[bdate.weekday()] not in rule.weekdays:
        return False
    if rule.date_from and bdate < rule.date_from:
        return False
    if rule.date_to and bdate > rule.date_to:
        return False
    is_holiday = bdate in holidays
    if rule.holiday_mode == "holiday_only" and not is_holiday:
        return False
    if rule.holiday_mode == "not_holiday" and is_holiday:
        return False
    if rule.holiday_mode == "eve_of_holiday" and (bdate + timedelta(days=1)) not in holidays:
        return False
    return _in_band(rule, t, bdate, day_start)


def _specificity(rule: Rule) -> int:
    return 2 if rule.room_id is not None else 1 if rule.room_type_id is not None else 0


def winning_rule(rules: list[Rule], visit: Visit, t: datetime, holidays: set[date], day_start: time) -> Rule:
    fits = [r for r in rules if _rule_applies(r, visit, t, holidays, day_start)]
    if not fits:
        raise NoRuleError(f"No rate rule covers {t:%a %Y-%m-%d %H:%M}")
    return max(fits, key=lambda r: (r.priority, _specificity(r), -r.id))


def _segments(rules, visit, holidays, day_start):
    segs: list[tuple[Rule, datetime, datetime]] = []
    t = visit.check_in.replace(second=0, microsecond=0)
    end = visit.check_out
    while t < end:
        rule = winning_rule(rules, visit, t, holidays, day_start)
        if segs and segs[-1][0].id == rule.id:
            segs[-1] = (rule, segs[-1][1], t + timedelta(minutes=1))
        else:
            segs.append((rule, t, t + timedelta(minutes=1)))
        t += timedelta(minutes=1)
    if segs:  # the last minute may be partial; end the bill at check-out
        rule, s, _ = segs[-1]
        segs[-1] = (rule, s, max(end, s))
    return segs


def _minutes(a: datetime, b: datetime) -> int:
    return max(0, math.ceil((b - a).total_seconds() / 60))


def _blocks(minutes: int, block: int, grace: int, rounding: str) -> int:
    full, rem = divmod(minutes, block)
    if rem == 0:
        return full
    if rounding == "down":
        return full
    if rounding == "nearest":
        return full + (1 if rem * 2 >= block else 0)
    return full + (1 if rem > grace else 0)  # up, after grace minutes


def _billable_hours(minutes: int, rule: Rule) -> int:
    if minutes <= 0:
        return 0
    full, rem = divmod(minutes, 60)
    if rem and (rule.hour_count_mode == "started_hour" or rem > rule.hour_grace_minutes):
        full += 1
    return max(full, 1)


def _time_charge(rule: Rule, minutes: int, hour_offset: int) -> tuple[Decimal, str]:
    """Charge for one segment. hour_offset = whole hours already used before it (for ladders)."""
    if rule.charge_mode == "none" or minutes == 0:
        return Decimal("0"), "room through consumable"
    if rule.charge_mode == "per_minute":
        return rule.price_per_minute * minutes, f"{minutes} min x P{rule.price_per_minute}"
    block = rule.block_minutes or 60
    n = _blocks(minutes, block, rule.grace_minutes, rule.rounding)
    if not rule.ladder:
        return rule.price_per_block * n, f"{n} x {block} min x P{rule.price_per_block}"
    total = Decimal("0")
    for i in range(n):  # price per block from the ladder step of the hour it falls in
        hour_no = hour_offset + (i * block) // 60 + 1
        step = max((h for h in rule.ladder if h <= hour_no), default=None)
        per_hour = rule.ladder[step] if step is not None else rule.price_per_block * Decimal(60) / block
        total += per_hour * Decimal(block) / Decimal(60)
    return total, f"{n} x {block} min (hourly ladder)"


def compute_bill(rules: list[Rule], visit: Visit, holidays: set[date] | None = None,
                 day_start: time = time(6, 0)) -> Bill:
    holidays = holidays or set()
    rules = [r for r in rules]
    lines: list[ChargeLine] = []
    segs = _segments(rules, visit, holidays, day_start)
    used_minutes = 0
    required = Decimal("0")
    seen_fee: set[int] = set()

    for idx, (rule, start, end) in enumerate(segs):
        mins = _minutes(start, end)
        amount, desc = _time_charge(rule, mins, used_minutes // 60)
        if idx == 0:
            minimum = Decimal("0")
            if rule.min_charge_minutes:
                minimum, _ = _time_charge(rule, max(mins, rule.min_charge_minutes), 0)
            if rule.min_charge_amount:
                minimum = max(minimum, rule.min_charge_amount)
            if minimum > amount:
                lines.append(ChargeLine("minimum_charge", rule.id, start, end, mins,
                                        f"{rule.name}: minimum charge", money(minimum)))
                amount = Decimal("-1")  # replaced by the minimum
        if amount >= 0:
            lines.append(ChargeLine("time", rule.id, start, end, mins, f"{rule.name}: {desc}", money(amount)))
            if rule.discount_pct:
                lines.append(ChargeLine("discount", rule.id, start, end, None,
                                        f"{rule.name}: {rule.discount_pct}% promo",
                                        -money(amount * rule.discount_pct / 100)))
        if rule.fixed_room_fee and rule.id not in seen_fee:
            seen_fee.add(rule.id)
            lines.append(ChargeLine("fixed_fee", rule.id, None, None, None, f"{rule.name}: room fee",
                                    money(rule.fixed_room_fee)))
        if rule.consumable_per_hour:
            heads = max(visit.pax, rule.min_persons or 1) if rule.consumable_basis == "person" else 1
            required += rule.consumable_per_hour * _billable_hours(mins, rule) * heads
        used_minutes += mins

    required = money(required)
    spent = money(visit.eligible_spend)
    if required > spent:
        lines.append(ChargeLine("consumable_balance", None, None, None, None,
                                f"Unconsumed minimum: required P{required}, ordered P{spent}",
                                required - spent))
    return Bill(lines=lines, consumable_required=required, consumable_spent=spent)

"""Rate engine tests. No database needed."""
from datetime import date, datetime, time
from decimal import Decimal as D

import pytest

from app.rates.engine import NoRuleError, Rule, Visit, business_date, compute_bill

FRI = date(2026, 12, 18)  # a Friday


def day_and_night(**night_extra):
    day = Rule(id=1, name="Day promo", band_start=time(9), band_end=time(17), block_minutes=60,
               price_per_block=D("300"))
    night = Rule(id=2, name="Night", band_start=time(17), band_end=time(3), block_minutes=60,
                 price_per_block=D("500"), **night_extra)
    return [day, night]


def visit(start, end, **kw):
    kw.setdefault("room_id", 1)
    kw.setdefault("room_type_id", 1)
    return Visit(check_in=start, check_out=end, **kw)


def test_after_midnight_belongs_to_previous_business_day():
    assert business_date(datetime(2026, 12, 19, 1, 30), time(6)) == FRI


def test_visit_crossing_day_and_night_bands():
    # 4 PM to 7 PM: 1 hour day rate + 2 hours night rate (Mel's example)
    bill = compute_bill(day_and_night(), visit(datetime(2026, 12, 18, 16), datetime(2026, 12, 18, 19)))
    assert [l.amount for l in bill.lines] == [D("300.00"), D("1000.00")]
    assert bill.total == D("1300.00")


def test_grace_minutes_before_next_block():
    rules = day_and_night()
    rules[1].grace_minutes = 10
    b1 = compute_bill(rules, visit(datetime(2026, 12, 18, 20), datetime(2026, 12, 18, 22, 8)))
    b2 = compute_bill(rules, visit(datetime(2026, 12, 18, 20), datetime(2026, 12, 18, 22, 11)))
    assert b1.total == D("1000.00") and b2.total == D("1500.00")


def test_first_hour_minimum_charge():
    rules = day_and_night(min_charge_minutes=60)
    rules[1].block_minutes, rules[1].price_per_block = 15, D("125")
    bill = compute_bill(rules, visit(datetime(2026, 12, 18, 20), datetime(2026, 12, 18, 20, 20)))
    assert bill.total == D("500.00")
    assert bill.lines[0].kind == "minimum_charge"


def test_per_minute_charging():
    r = Rule(id=3, name="Per minute", band_start=time(6), band_end=time(6), charge_mode="per_minute",
             price_per_minute=D("8.50"), block_minutes=None)
    bill = compute_bill([r], visit(datetime(2026, 12, 18, 13), datetime(2026, 12, 18, 13, 47)))
    assert bill.total == D("399.50")


def test_consumable_minimum_charges_only_the_shortfall():
    # P500/hour consumable, 3 hours: ordered 1,200 -> pay 300 unconsumed; ordered 1,800 -> nothing extra
    r = Rule(id=4, name="Consumable night", band_start=time(17), band_end=time(3), charge_mode="none",
             block_minutes=None, consumable_per_hour=D("500"))
    low = compute_bill([r], visit(datetime(2026, 12, 18, 20), datetime(2026, 12, 18, 23), eligible_spend=D("1200")))
    high = compute_bill([r], visit(datetime(2026, 12, 18, 20), datetime(2026, 12, 18, 23), eligible_spend=D("1800")))
    assert low.total == D("300.00") and low.consumable_required == D("1500.00")
    assert high.total == D("0.00")


@pytest.mark.parametrize("mode,grace,expected", [("started_hour", 0, D("2000.00")), ("after_grace", 15, D("1500.00"))])
def test_hour_counting_is_configurable(mode, grace, expected):
    # 3 h 10 min: started-hour counts 4 hours, after-15-grace counts 3
    r = Rule(id=5, name="C", band_start=time(17), band_end=time(3), charge_mode="none", block_minutes=None,
             consumable_per_hour=D("500"), hour_count_mode=mode, hour_grace_minutes=grace)
    bill = compute_bill([r], visit(datetime(2026, 12, 18, 20), datetime(2026, 12, 18, 23, 10)))
    assert bill.consumable_required == expected


def test_consumable_per_person_uses_minimum_headcount():
    r = Rule(id=6, name="Per head", band_start=time(17), band_end=time(3), charge_mode="none", block_minutes=None,
             consumable_per_hour=D("150"), consumable_basis="person", min_persons=4)
    bill = compute_bill([r], visit(datetime(2026, 12, 18, 20), datetime(2026, 12, 18, 22), pax=2))
    assert bill.consumable_required == D("1200.00")  # 150 x 2 hours x 4 persons


def test_holiday_rule_overrides_by_priority():
    rules = day_and_night()
    rules.append(Rule(id=7, name="Holiday", band_start=time(6), band_end=time(6), priority=200,
                      holiday_mode="holiday_only", block_minutes=60, price_per_block=D("700")))
    bill = compute_bill(rules, visit(datetime(2026, 12, 25, 20), datetime(2026, 12, 25, 22)),
                        holidays={date(2026, 12, 25)})
    assert bill.total == D("1400.00")


def test_weekend_rule_only_on_weekend_nights():
    rules = day_and_night()
    rules.append(Rule(id=8, name="Weekend night", band_start=time(17), band_end=time(3), priority=150,
                      weekdays=frozenset({"fri", "sat"}), block_minutes=60, price_per_block=D("600")))
    fri = compute_bill(rules, visit(datetime(2026, 12, 19, 0), datetime(2026, 12, 19, 2)))   # Fri night after midnight
    thu = compute_bill(rules, visit(datetime(2026, 12, 17, 20), datetime(2026, 12, 17, 22)))
    assert fri.total == D("1200.00") and thu.total == D("1000.00")


def test_single_room_exception_beats_room_type_rule():
    rules = day_and_night()
    rules.append(Rule(id=9, name="Room 13 VIP", band_start=time(17), band_end=time(3), room_id=13,
                      block_minutes=60, price_per_block=D("900")))
    bill = compute_bill(rules, visit(datetime(2026, 12, 18, 20), datetime(2026, 12, 18, 21), room_id=13))
    assert bill.total == D("900.00")


def test_hourly_ladder_cheaper_from_third_hour():
    r = Rule(id=10, name="Ladder", band_start=time(6), band_end=time(6), block_minutes=60,
             price_per_block=D("500"), ladder={1: D("500"), 3: D("400")})
    bill = compute_bill([r], visit(datetime(2026, 12, 18, 18), datetime(2026, 12, 18, 22)))
    assert bill.total == D("1800.00")  # 500 + 500 + 400 + 400


def test_gap_in_rules_is_reported():
    with pytest.raises(NoRuleError):
        compute_bill(day_and_night(), visit(datetime(2026, 12, 18, 4), datetime(2026, 12, 18, 5)))

from datetime import date

from app.delivery_details import parse_delivery_request


TODAY = date(2026, 12, 25)


def test_hinglish_tomorrow_evening():
    result = parse_delivery_request("Kal shaam", TODAY)
    assert result.valid is True
    assert result.delivery_date == date(2026, 12, 26)
    assert result.slot == "evening"


def test_sunday_is_rejected():
    result = parse_delivery_request("Parso subah", TODAY)
    assert result.valid is False
    assert result.reason == "sunday_not_available"
    assert result.suggested_date == date(2026, 12, 28)


def test_english_afternoon():
    result = parse_delivery_request("Tomorrow afternoon", TODAY)
    assert result.valid is True
    assert result.slot == "afternoon"


def test_weekday_parsing():
    result = parse_delivery_request("Monday evening", TODAY)
    assert result.valid is True
    assert result.delivery_date == date(2026, 12, 28)


def test_missing_slot():
    result = parse_delivery_request("Tomorrow", TODAY)
    assert result.valid is False
    assert result.reason == "slot_not_recognised"


def test_missing_date():
    result = parse_delivery_request("Evening please", TODAY)
    assert result.valid is False
    assert result.reason == "date_not_recognised"


def test_empty_message():
    result = parse_delivery_request("", TODAY)
    assert result.valid is False


def test_date_outside_allowed_window():
    result = parse_delivery_request("30-12-2026 morning", TODAY)
    assert result.valid is False
    assert result.reason == "date_out_of_range"
import pytest
from app.address_details import parse_address_details


def test_valid_address_is_parsed():
    result = parse_address_details(
        "12 MG Road | Near Metro Station | Bengaluru | 560001"
    )
    assert result == {
        "line1": "12 MG Road",
        "landmark": "Near Metro Station",
        "city": "Bengaluru",
        "pincode": "560001",
    }


@pytest.mark.parametrize(
    "message",
    [
        "",
        "12 MG Road",
        "12 MG Road | Bengaluru | 560001",
        "12 MG Road | Landmark | Bengaluru | 560001 | Extra",
        "12 MG Road | | Bengaluru | 560001",
        "12 MG Road | Landmark | Bengaluru | 12345",
        "12 MG Road | Landmark | Bengaluru | abcdef",
        "12 MG Road | Landmark | Bengaluru | 000001",
    ],
)
def test_invalid_address_is_rejected(message):
    assert parse_address_details(message) is None


def test_address_fields_are_trimmed():
    result = parse_address_details(
        "  12 MG Road  |  Near Metro  |  Bengaluru  | 560001 "
    )
    assert result["line1"] == "12 MG Road"
    assert result["landmark"] == "Near Metro"
    assert result["city"] == "Bengaluru"
    assert result["pincode"] == "560001"


def test_non_string_input_is_rejected():
    assert parse_address_details(None) is None
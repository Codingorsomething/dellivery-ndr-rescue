import re


PINCODE_PATTERN = re.compile(r"^[1-9][0-9]{5}$")


def parse_address_details(message: str) -> dict | None:
    """
    Expected customer format:
    House number and street | Landmark | City | Pincode

    Returns None if the address is incomplete or malformed.
    """

    if not isinstance(message, str):
        return None

    parts = [part.strip() for part in message.split("|")]

    if len(parts) != 4:
        return None

    line1, landmark, city, pincode = parts

    if not all((line1, landmark, city, pincode)):
        return None

    if len(line1) > 200 or len(landmark) > 200 or len(city) > 100:
        return None

    if not PINCODE_PATTERN.fullmatch(pincode):
        return None

    return {
        "line1": line1,
        "landmark": landmark,
        "city": city,
        "pincode": pincode,
    }

def parse_free_address(message: str) -> dict:
    """Pull whatever address parts a normal sentence contains. Runs locally."""
    found = {}
    pin = re.search(r"(?<!\d)[1-9]\d{5}(?!\d)", message)
    if pin:
        found["pincode"] = pin.group()
    mark = (re.search(r"\b(?:near|landmark)\s+([^,.।]+)", message, re.I)
            or re.search(r",\s*([^,]+?)\s*(?:ke paas|के पास|அருகில்)", message, re.I))
    if mark:
        found["landmark"] = mark.group(1).strip()
        line = message[:mark.start()]
        line = re.sub(r"^.*?full address:\s*", "", line, flags=re.I)
        line = re.sub(r"^.*?missing[^.।]*[.।]\s*", "", line, flags=re.I)
        line = re.sub(r"^.*?(wrong|galat|गलत|தவறு)[^.।,]*[.।]\s*", "", line, flags=re.I)
        line = re.sub(r"^\s*(it is|the correct address is)\s+", "", line, flags=re.I).strip(" ,")
        if line:
            found["line1"] = line
    return found

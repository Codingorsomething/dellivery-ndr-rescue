import re
import unicodedata

from app.conversation import Intent


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).strip().lower()
    text = re.sub(r"\s+", " ", text)
    return text


RULES = [
    (Intent.STOP, [
        r"\bstop\b", r"\bunsubscribe\b", r"\bdnd\b",
        r"बंद करो", r"मैसेज मत भेजो", r"संदेश बंद",
        r"நிறுத்து", r"செய்தி அனுப்பாதே",
    ]),
    (Intent.ABUSE, [
        r"\bshut up\b", r"\bidiot\b", r"\bstupid\b",
        r"முட்டாள்", r"மூடிட்டு போ",
        r"बेवकूफ", r"चुप रहो",
    ]),
    (Intent.NEVER_ORDERED, [
        r"\bnever ordered\b", r"\bdidn't order\b",
        r"\bdid not order\b", r"\bnot my order\b",
        r"\bmaine order nahi kiya\b",
        r"मैंने ऑर्डर नहीं किया", r"मेरा ऑर्डर नहीं है",
        r"நான் ஆர்டர் செய்யவில்லை",
    ]),
    (Intent.REFUSAL, [
        r"\brefuse\b", r"\bcancel the order\b",
        r"\bdon't want it\b", r"\breturn it\b",
        r"\bnahi chahiye\b", r"नहीं चाहिए",
        r"வேண்டாம் இந்த ஆர்டர்", r"\bdon't want\b",
        r"\bdont want\b",
    ]),

    (Intent.SLOT_REQUEST, [
        r"\breschedule\b",
        r"\bdelivery tomorrow\b",
        r"\btomorrow\b",
        r"\bdeliver later\b",
        r"\bchange slot\b",
        r"\bkal\b",
        r"\bparso\b",
        r"\baaj\b",
        r"\bsubah\b",
        r"\bshaam\b",
        r"\bsham\b",
        r"\bmorning\b",
        r"\bafternoon\b",
        r"\bevening\b",
        r"कल",
        r"परसों",
        r"आज",
        r"सुबह",
        r"शाम",
        r"நாளை",
        r"மீண்டும் அனுப்பு",
        r"நேரம் மாற்று",
        r"காலை",
        r"மாலை",
    ]),
    (Intent.ADDRESS_UPDATE, [
        r"\bwrong address\b", r"\bchange address\b",
        r"\bcorrect address\b", r"\baddress.*wrong\b",
        r"\bpincode\b", r"\bpin code\b",
        r"\baddress galat\b", r"\bpata badal\b",
        r"पता बदल", r"गलत पता", r"पिन कोड",
        r"முகவரி மாற்று", r"தவறான முகவரி", r"அஞ்சல் குறியீடு",
    ]),
    (Intent.PREPAID, [
        r"\bpay online\b", r"\bprepaid\b",
        r"\bonline payment\b", r"\bpayment link\b",
        r"\bupi\b", r"\bpay now\b",
        r"\bonline.*pay\b",
        r"ऑनलाइन पेमेंट", r"ऑनलाइन भुगतान",
        r"முன்பணம்", r"ஆன்லைனில் பணம்",
    ]),
    (Intent.CONFIRM, [
        r"\byes\b", r"\byep\b", r"\bconfirm\b", r"\bokay\b",
        r"\bok\b", r"\bsure\b",
        r"हाँ", r"हां", r"ठीक है", r"पक्का",
        r"ஆம்", r"சரி", r"நிச்சயமாக",
    ]),
    (Intent.DENY, [
        r"\bno\b", r"\bnope\b", r"\bdon't\b", r"\bdont\b",
        r"\bnahi\b", r"\bnhi\b", r"नहीं", r"मत करो",
        r"வேண்டாம்", r"இல்லை",
    ]),

]


def detect_intent(message: str) -> Intent:
    if not isinstance(message, str) or not message.strip():
        return Intent.UNKNOWN

    text = normalize(message)

    for intent, patterns in RULES:
        if any(re.search(pattern, text) for pattern in patterns):
            return intent

    return Intent.UNKNOWN
def detect_language(message: str) -> str:
    if not isinstance(message, str) or not message.strip():
        return "en"

    text = normalize(message)

    # Tamil Unicode block
    if re.search(r"[\u0B80-\u0BFF]", text):
        return "ta"

    # Hindi / Devanagari Unicode block
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"

    # Common Roman-script Hinglish words
    hinglish_words = {
        "haan", "han", "nahi", "nhi", "kal",
        "aaj", "bhejo", "chahiye", "pata",
        "badal", "subah", "shaam", "karna",
        "hai", "mera", "meri", "aapka",
    }

    words = set(re.findall(r"[a-z]+", text))

    if words & hinglish_words:
        return "hinglish"

    return "en"

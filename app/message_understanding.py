
import re
import unicodedata

from app.conversation import Intent


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).strip().lower()
    text = re.sub(r"\s+", " ", text)
    return text


RULES = [
    (Intent.STOP, [
        r"\bstop\b",
        r"\bunsubscribe\b",
        r"\bdnd\b",
        r"बंद करो",
        r"मैसेज मत भेजो",
        r"संदेश मत भेजो",
        r"நிறுத்து",
        r"செய்தி அனுப்பாதே",
    ]),

    (Intent.ABUSE, [
        r"\bshut up\b",
        r"\bidiot\b",
        r"\bstupid\b",
        r"मूर्ख",
        r"बेवकूफ",
        r"முட்டாள்",
        r"அறிவில்லாத",
    ]),

    (Intent.NEVER_ORDERED, [
        r"\bnever ordered\b",
        r"\bdidn't order\b",
        r"\bdid not order\b",
        r"\bnot my order\b",
        r"\bmaine order nahi kiya\b",
        r"मैंने (यह |इस )?ऑर्डर नहीं किया",
        r"मैंने ऑर्डर नहीं किया",
        r"நான் (இந்த )?ஆர்டர் செய்யவில்லை",
        r"நான் இதை ஆர்டர் செய்யவில்லை",
    ]),

    (Intent.REFUSAL, [
        r"\brefuse\b",
        r"\bcancel the order\b",
        r"\bdon't want it\b",
        r"\bdont want\b",
        r"\breturn it\b",
        r"\bnahi chahiye\b",
        r"मुझे यह नहीं चाहिए",
        r"मुझे नहीं चाहिए",
        r"ऑर्डर रद्द करो",
        r"எனக்கு இது வேண்டாம்",
        r"எனக்கு வேண்டாம்",
        r"ஆர்டரை ரத்து செய்",
        r"\bdon't want this order\b",
        r"\bdont want this order\b",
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
        r"कल भेजो",
        r"कल डिलीवरी",
        r"सुबह भेजो",
        r"शाम को भेजो",
        r"बाद में भेजो",
        r"நாளை அனுப்புங்கள்",
        r"நாளைக்கு அனுப்புங்கள்",
        r"நாளை டெலிவரி",
        r"காலையில் அனுப்புங்கள்",
        r"மாலையில் அனுப்புங்கள்",
        r"பிறகு அனுப்புங்கள்",
    ]),

    (Intent.ADDRESS_UPDATE, [
        r"\bwrong address\b",
        r"\bchange address\b",
        r"\bcorrect address\b",
        r"\baddress.*wrong\b",
        r"\bpincode\b",
        r"\bpin code\b",
        r"\baddress galat\b",
        r"\bpata badal\b",
        r"गलत पता",
        r"पता बदलो",
        r"मेरा पता बदलो",
        r"पता सही करो",
        r"முகவரி தவறு",
        r"தவறான முகவரி",
        r"முகவரியை மாற்று",
        r"என் முகவரியை மாற்றுங்கள்",
        r"पता बदलना है",
        r"முகவரி மாற்று",
    ]),

    (Intent.PREPAID, [
        r"\bpay online\b",
        r"\bprepaid\b",
        r"\bonline payment\b",
        r"\bpayment link\b",
        r"\bupi\b",
        r"\bpay now\b",
        r"\bonline.*pay\b",
        r"ऑनलाइन भुगतान",
        r"ऑनलाइन पेमेंट",
        r"यूपीआई से भुगतान",
        r"ऑनलाइन पैसे देना",
        r"ஆன்லைனில் பணம் செலுத்து",
        r"ஆன்லைன் பணம் செலுத்த",
        r"யுபிஐ மூலம் பணம் செலுத்து",
    ]),

    (Intent.CONFIRM, [
        r"\byes\b",
        r"\byep\b",
        r"\bconfirm\b",
        r"\bokay\b",
        r"\bok\b",
        r"\bsure\b",
        r"\bhaan\b",
        r"\bhan\b",
        r"हाँ",
        r"हां",
        r"சரி",
        r"ஆம்",
    ]),

    (Intent.DENY, [
        r"\bno\b",
        r"\bnope\b",
        r"\bdon't\b",
        r"\bdont\b",
        r"\bnahi\b",
        r"\bnhi\b",
        r"नहीं",
        r"नही",
        r"இல்லை",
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

    if re.search(r"[\u0B80-\u0BFF]", text):
        return "ta"

    if re.search(r"[\u0900-\u097F]", text):
        return "hi"

    hinglish_words = {
        "haan", "han", "nahi", "nhi", "kal",
        "aaj", "bhejo", "chahiye", "pata",
        "badal", "subah", "shaam", "karna",
        "hai", "mera", "meri", "aapka",
        "parso", "nahi", "bhejna",
    }

    words = set(re.findall(r"[a-z]+", text))

    if words & hinglish_words:
        return "hinglish"

    return "en"

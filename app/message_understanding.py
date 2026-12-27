
import re
import unicodedata

from app.conversation import Intent


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).strip().lower()
    text = re.sub(r"\s+", " ", text)
    return text


RULES = [
    (Intent.STOP, [r"^\W*(please |pls |plz )?stop( it| now| please)?\W*$",
        r"\bstop\b.*\b(messag\w*|msg|send\w*|text\w*|contact\w*|bhej\w*)", r"\bunsubscribe\b", r"\bdnd\b",
        r"message mat (bhej|karo)", r"(मैसेज|संदेश) ?(भेजना )?(बंद करो|मत भेजो)", r"செய்தி அனுப்பாதே", r"^\W*(நிறுத்து|बंद करो)\W*$"]),
    (Intent.ABUSE, [r"\b(idiots?|stupid|useless|shut up|pagal|bekaar|bekar|worst company)\b", r"go to hell",
        r"dimaag mat", r"मूर्ख", r"बेवकूफ", r"बेकार", r"परेशान मत", r"முட்டாள்", r"அறிவில்லாத", r"பயனற்ற", r"தொல்லை"]),
    (Intent.NEVER_ORDERED, [r"never (ordered|placed)", r"did(n't| not) (order|place)", r"not my order", r"order (hi )?nahi ki",
        r"ऑर्डर (ही )?नहीं किया", r"ஆர்டர் செய்யவில்லை"]),
    (Intent.REFUSAL, [r"\brefuse\b", r"\bcancel\b", r"(don't|dont|do not) want", r"return it", r"nahi chahiye", r"wapas le",
        r"नहीं चाहिए", r"वापस ले", r"रद्द", r"வேண்டாம்", r"ரத்து", r"திருப்பி அனுப்ப"]),
    (Intent.ADDRESS_UPDATE, [r"wrong address", r"full address", r"(house|ghar).*missing", r"\blandmark\b", r"(change|correct) address", r"address.*(wrong|galat)", r"pin ?code", r"pata (badal|galat)",
        r"(गलत पता|पता (गलत|बदल|सही))", r"पिन ?कोड", r"(முகவரி.*(தவறு|மாற்று)|தவறான முகவரி)", r"பின்கோடு"]),
    (Intent.PREPAID, [r"\b(online|prepaid|upi|pay now|payment link)\b", r"ऑनलाइन", r"यूपीआई", r"ஆன்லைன", r"யுபிஐ"]),
        (Intent.OFF_TOPIC, [
        r"\bscore\b",
        r"\bwho won\b",
        r"\bkaun jeeta\b",
        r"कौन जीता",
        r"யார்.*ஜெயித்தார்",
        r"யார்.*வென்றார்",
    ]),
    (Intent.SLOT_REQUEST, [r"\b(reschedule|tomorrow|today|deliver later|change slot|kal|parso|aaj|subah|dopahar|dupahar|shaam|sham|morning|afternoon|evening)\b",
        r"कल", r"परसों", r"आज", r"सुबह", r"दोपहर", r"शाम", r"बाद में", r"நாளை", r"இன்று", r"காலை", r"மதியம்", r"மாலை", r"பிறகு"]),
    (Intent.OFF_TOPIC, [r"\b(cricket|match|score)\b", r"\b(good|accha|acha) phone\b", r"मैच", r"क्रिकेट", r"மேட்ச்",r"கிரிக்கெட்"]),
    (Intent.CONFIRM, [r"\b(yes|yep|confirm|okay|ok|sure|haan|han)\b", r"हाँ", r"हां", r"சரி", r"ஆம்"]),
    (Intent.DENY, [r"\b(no|nope|don't|dont|nahi|nhi)\b", r"नहीं", r"नही", r"இல்லை"]),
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

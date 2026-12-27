REASONS = {
    "CUSTOMER_NOT_REACHABLE": ("we couldn't reach you. When should we deliver again?",
        "hum aap tak pahunch nahi paaye. Dobara delivery kab karein?",
        "हम आप तक पहुँच नहीं पाए। दोबारा डिलीवरी कब करें?",
        "உங்களைத் தொடர்பு கொள்ள முடியவில்லை. மீண்டும் எப்போது டெலிவரி செய்யலாம்?"),
    "ADDRESS_ISSUE": ("there is a problem with your address. Please send house/street, landmark and pincode.",
        "aapke address mein dikkat hai. House/street, landmark aur pincode bhejiye.",
        "आपके पते में दिक्कत है। मकान/गली, लैंडमार्क और पिनकोड भेजिए।",
        "உங்கள் முகவரியில் சிக்கல் உள்ளது. வீடு/தெரு, அடையாளம், பின்கோடு அனுப்புங்கள்."),
    "COD_NOT_READY": ("cash was not ready. Pay online, or choose another delivery day?",
        "cash ready nahi tha. Online pay karenge ya doosra din chunenge?",
        "नकद तैयार नहीं था। ऑनलाइन भुगतान करेंगे या दूसरा दिन चुनेंगे?",
        "பணம் தயாராக இல்லை. ஆன்லைனில் செலுத்துகிறீர்களா, அல்லது வேறு நாள் வேண்டுமா?"),
    "CUSTOMER_REFUSED": ("the parcel was not accepted. Should we deliver again or return it?",
        "parcel accept nahi hua. Dobara bhejein ya return karein?",
        "पार्सल स्वीकार नहीं हुआ। दोबारा भेजें या वापस करें?",
        "பார்சல் ஏற்கப்படவில்லை. மீண்டும் அனுப்பவா அல்லது திருப்பி அனுப்பவா?"),
    "FUTURE_DELIVERY_REQUESTED": ("you asked for a later delivery. Which day and time suits you?",
        "aapne baad mein delivery maangi thi. Kaunsa din aur time theek hai?",
        "आपने बाद में डिलीवरी माँगी थी। कौन सा दिन और समय ठीक है?",
        "பிறகு டெலிவரி கேட்டீர்கள். எந்த நாள், நேரம் வசதி?"),
}
FORMAL = ("Dear customer, ", "Aadarniya grahak, ", "आदरणीय ग्राहक, ", "அன்புள்ள வாடிக்கையாளரே, ")
LANGS = {"en": 0, "hinglish": 1, "hi": 2, "ta": 3}
HELLO = ("Hello, ", "Namaste, ", "नमस्ते, ", "வணக்கம், ")


def greeting_for(reason, language, settings=None):
    settings = settings or {}
    allowed = settings.get("languages")
    if allowed and language and language not in allowed:
        language = allowed[0]
    texts = REASONS.get(reason, REASONS["CUSTOMER_NOT_REACHABLE"])
    if language in LANGS:
        i = LANGS[language]
        hello = FORMAL[i] if settings.get("tone") == "formal" else HELLO[i]
        return hello + texts[i]
    return HELLO[0] + texts[0] + " / " + texts[1]

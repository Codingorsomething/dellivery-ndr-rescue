"""Customer replies in Hinglish, Hindi and Tamil. Fixed text only, no LLM."""
import re

# English: (Hinglish, Hindi, Tamil)
T = {
 "We understand. We'll end this conversation here. Thank you.": ("Theek hai, hum baat yahin khatam karte hain. Dhanyavaad.", "ठीक है, हम बातचीत यहीं समाप्त करते हैं। धन्यवाद।", "சரி, உரையாடலை இங்கே முடிக்கிறோம். நன்றி."),
 "Just checking in. Would you still like help with your delivery?": ("Kya aapko delivery mein abhi bhi madad chahiye?", "क्या आपको डिलीवरी में अभी भी मदद चाहिए?", "உங்கள் டெலிவரிக்கு இன்னும் உதவி வேண்டுமா?"),
 "I'm here to help with your delivery. Would you like to reschedule it?": ("Main aapki delivery mein madad ke liye hoon. Kya doosra din chunna hai?", "मैं आपकी डिलीवरी में मदद के लिए हूँ। क्या दूसरा दिन चुनना है?", "உங்கள் டெலிவரிக்கு உதவவே இருக்கிறேன். வேறு நாள் வேண்டுமா?"),
 "Thank you. We'll process your confirmed request.": ("Dhanyavaad. Aapki request process ki ja rahi hai.", "धन्यवाद। आपका अनुरोध पूरा किया जा रहा है।", "நன்றி. உங்கள் கோரிக்கை செயல்படுத்தப்படுகிறது."),
 "No problem. We won't make that change.": ("Koi baat nahi. Hum yeh badlav nahi karenge.", "कोई बात नहीं। हम यह बदलाव नहीं करेंगे।", "பரவாயில்லை. அந்த மாற்றத்தைச் செய்ய மாட்டோம்."),
 "Please confirm whether you'd like us to proceed.": ("Kya hum aage badhein? Haan ya nahi likhiye.", "क्या हम आगे बढ़ें? हाँ या नहीं लिखिए।", "தொடரலாமா? ஆம் அல்லது இல்லை என்று பதிலளிக்கவும்."),
 "Thanks. Please confirm these delivery details before we proceed.": ("Dhanyavaad. Yeh details confirm kijiye (haan/nahi).", "धन्यवाद। ये विवरण पक्के कीजिए (हाँ/नहीं)।", "நன்றி. இந்த விவரங்களை உறுதிப்படுத்துங்கள் (ஆம்/இல்லை)."),
 "Could you share the required delivery details?": ("Zaroori delivery details bhejiye.", "ज़रूरी डिलीवरी विवरण भेजिए।", "தேவையான டெலிவரி விவரங்களை அனுப்புங்கள்."),
 "I can help reschedule. Would morning, afternoon or evening work, and on which eligible date?": ("Kis din aur kab bhejein: subah, dopahar ya shaam?", "किस दिन और कब भेजें: सुबह, दोपहर या शाम?", "எந்த நாள், எப்போது அனுப்பலாம்: காலை, மதியம் அல்லது மாலை?"),
 "I can help correct the delivery address. Please share the corrected details.": ("Sahi address bhejiye: house/street, landmark aur pincode.", "सही पता भेजिए: मकान/गली, लैंडमार्क और पिनकोड।", "சரியான முகவரியை அனுப்புங்கள்: வீடு/தெரு, அடையாளம், பின்கோடு."),
 "Would you like to switch this COD shipment to online payment?": ("Kya aap cash ki jagah online payment karna chahenge?", "क्या आप नकद की जगह ऑनलाइन भुगतान करना चाहेंगे?", "பணத்திற்குப் பதிலாக ஆன்லைனில் செலுத்த விரும்புகிறீர்களா?"),
 "Understood. Would you like us to mark this shipment as refused and return it?": ("Samajh gaye. Kya parcel wapas bhej dein?", "समझ गए। क्या पार्सल वापस भेज दें?", "புரிந்தது. பார்சலைத் திருப்பி அனுப்பலாமா?"),
 "I can help reschedule delivery, correct the address or switch to online payment. What would you prefer?": ("Aap kya chahenge: nayi delivery date, address sudhaar ya online payment?", "आप क्या चाहेंगे: नई डिलीवरी तारीख, पता सुधार या ऑनलाइन भुगतान?", "என்ன வேண்டும்: புதிய தேதி, முகவரி திருத்தம் அல்லது ஆன்லைன் கட்டணம்?"),
 "That pincode looks incomplete. Please send the 6-digit pincode.": ("Pincode adhoora hai. 6 ank ka pincode bhejiye.", "पिनकोड अधूरा है। 6 अंकों का पिनकोड भेजिए।", "பின்கோடு முழுமையாக இல்லை. 6 இலக்க பின்கோடை அனுப்புங்கள்."),
 "Please send your house number and street, a nearby landmark and the 6-digit pincode.": ("House number aur street, landmark aur 6 ank ka pincode bhejiye.", "मकान नंबर और गली, लैंडमार्क और 6 अंकों का पिनकोड भेजिए।", "வீட்டு எண், தெரு, அருகிலுள்ள அடையாளம், 6 இலக்க பின்கோடு அனுப்புங்கள்."),
 "Address validation is temporarily unavailable. Please try again shortly.": ("Address abhi check nahi ho pa raha. Thodi der mein dobara bhejiye.", "पता अभी जाँचा नहीं जा सकता। थोड़ी देर में फिर भेजिए।", "முகவரியை இப்போது சரிபார்க்க முடியவில்லை. சிறிது நேரத்தில் மீண்டும் அனுப்புங்கள்."),
 "Sorry, we can't deliver to that pincode. Please check it and send it again.": ("Maaf kijiye, is pincode par delivery nahi hoti. Check karke dobara bhejiye.", "माफ़ कीजिए, इस पिनकोड पर डिलीवरी नहीं होती। जाँचकर फिर भेजिए।", "மன்னிக்கவும், இந்த பின்கோடுக்கு டெலிவரி இல்லை. சரிபார்த்து மீண்டும் அனுப்புங்கள்."),
 "I couldn't validate that pincode right now. Please send it again shortly.": ("Pincode abhi check nahi ho paya. Thodi der mein dobara bhejiye.", "पिनकोड अभी जाँचा नहीं जा सका। थोड़ी देर में फिर भेजिए।", "பின்கோடை இப்போது சரிபார்க்க முடியவில்லை. மீண்டும் அனுப்புங்கள்."),
 "Sunday delivery isn't available. ": ("Sunday ko delivery nahi hoti. ", "रविवार को डिलीवरी नहीं होती। ", "ஞாயிறு டெலிவரி இல்லை. "),
 "We can schedule delivery only within the next 3 days. Please choose another date.": ("Delivery agle 3 din mein hi ho sakti hai. Doosri date chuniye.", "डिलीवरी अगले 3 दिनों में ही हो सकती है। दूसरी तारीख चुनिए।", "அடுத்த 3 நாட்களுக்குள் மட்டுமே முடியும். வேறு தேதி தேர்வு செய்யுங்கள்."),
 "That date doesn't look valid. Please try again.": ("Date sahi nahi lag rahi. Dobara bhejiye.", "तारीख सही नहीं लगती। फिर से भेजिए।", "தேதி சரியாக இல்லை. மீண்டும் அனுப்புங்கள்."),
 "Which delivery slot would you prefer: morning, afternoon or evening?": ("Kaunsa time: subah, dopahar ya shaam?", "कौन सा समय: सुबह, दोपहर या शाम?", "எந்த நேரம்: காலை, மதியம் அல்லது மாலை?"),
 "Which eligible date would you prefer? Please choose today or a date within the next 3 days.": ("Kis din? Aaj se agle 3 din mein se chuniye.", "किस दिन? आज से अगले 3 दिनों में से चुनिए।", "எந்த நாள்? இன்று முதல் 3 நாட்களுக்குள் தேர்வு செய்யுங்கள்."),
 "Your delivery address has been updated successfully.": ("Aapka address update ho gaya hai.", "आपका पता अपडेट हो गया है।", "உங்கள் முகவரி புதுப்பிக்கப்பட்டது."),
 "We've switched your order to online payment. Please complete payment using the link sent by the delivery system. Your order is not marked as paid yet.": ("Order online payment par kar diya hai. Delivery system ke link se payment kijiye. Payment abhi hui nahi maani gayi hai.", "ऑर्डर ऑनलाइन भुगतान पर कर दिया है। डिलीवरी सिस्टम के लिंक से भुगतान कीजिए। भुगतान अभी हुआ नहीं माना गया है।", "ஆர்டர் ஆன்லைன் கட்டணத்துக்கு மாற்றப்பட்டது. டெலிவரி அமைப்பு அனுப்பும் இணைப்பில் செலுத்துங்கள். இன்னும் பணம் செலுத்தப்பட்டதாகக் குறிக்கப்படவில்லை."),
 "Your request has been processed. The shipment will be returned to the sender.": ("Ho gaya. Parcel sender ko wapas jayega.", "हो गया। पार्सल भेजने वाले को वापस जाएगा।", "முடிந்தது. பார்சல் அனுப்புநருக்குத் திரும்பும்."),
}
TEAM = ("Hamari team is par aapki madad karegi.", "हमारी टीम इसमें आपकी मदद करेगी।", "எங்கள் குழு இதில் உங்களுக்கு உதவும்.")
INDEX = {"hinglish": 0, "hi": 1, "ta": 2}
SLOTS = {"morning": ("subah", "सुबह", "காலை"), "afternoon": ("dopahar", "दोपहर", "மதியம்"), "evening": ("shaam", "शाम", "மாலை")}
DONE = ("Delivery {0} ko {1} ke liye book ho gayi hai.", "डिलीवरी {0} को {1} के लिए तय हो गई है।", "{0} அன்று {1} டெலிவரி பதிவு செய்யப்பட்டது.")


ASK_SLOT = (
    "Confirm kijiye: {0} ko {1} mein delivery karein? Haan ya nahi likhiye.",
    "पुष्टि कीजिए: {0} को {1} में डिलीवरी करें? हाँ या नहीं लिखिए।",
    "உறுதிப்படுத்துங்கள்: {0} அன்று {1} டெலிவரி செய்யலாமா? ஆம் அல்லது இல்லை.")
ASK_ADDRESS = (
    "Naya address confirm kijiye:\n{0}\nLandmark: {1}\nCity: {2}\nPincode: {3}\nHaan ya nahi likhiye.",
    "नया पता पक्का कीजिए:\n{0}\nलैंडमार्क: {1}\nशहर: {2}\nपिनकोड: {3}\nहाँ या नहीं लिखिए।",
    "புதிய முகவரியை உறுதிப்படுத்துங்கள்:\n{0}\nஅடையாளம்: {1}\nநகரம்: {2}\nபின்கோடு: {3}\nஆம் அல்லது இல்லை.")


def localize(text: str | None, language: str | None) -> str | None:
    i = INDEX.get(language or "")
    if not text or i is None:
        return text
    done = re.match(r"Your delivery has been scheduled for (\S+) during the (\w+) slot\.", text)
    if done:
        return DONE[i].format(done[1], SLOTS.get(done[2], (done[2],) * 3)[i])
    slot_q = re.search(r"Please confirm: should we reattempt delivery on (.+?) during the (\w+) slot\? Reply YES to confirm or NO to cancel\.", text)
    if slot_q:
        asked = ASK_SLOT[i].format(slot_q[1], SLOTS.get(slot_q[2], (slot_q[2],) * 3)[i])
        return localize(text[:slot_q.start()], language) + asked if slot_q.start() else asked
    address = re.search(r"Please confirm your corrected delivery address:\n(.*)\nLandmark: (.*)\nCity: (.*)\nPincode: (.*)\n", text)
    if address:
        return ASK_ADDRESS[i].format(*address.groups())
    if "operations team" in text or "Our team" in text:
        return TEAM[i]
    for english, others in T.items():
        text = text.replace(english, others[i])
    return text

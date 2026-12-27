"""Small, explicit vocabulary for known kirana brands and ASR spellings.

These are textual aliases, not model training or permission to guess amounts.
The catalog resolver still selects records from the configured shop.
"""
import re

PRODUCT_WORDS_HI = {
    "आशीर्वाद": "aashirvaad", "आशिर्वाद": "aashirvaad", "आशिरवाद": "aashirvaad",
    "आशीरवाद": "aashirvaad", "आशीवाद": "aashirvaad",
    "सफोला": "saffola", "सफ़ोला": "saffola", "सैफोला": "saffola",
    "सेफोला": "saffola", "साफोला": "saffola",
    "रिफाइंड": "refined", "रिफाइन": "refined", "रिफिन": "refined",
    "रिफाइन्ड": "refined", "रिफाइंड तेल": "refined oil",
    "शक्ति": "shakti", "धारा": "dhara", "फॉर्च्यून": "fortune", "फॉर्चून": "fortune",
    "अमूल": "amul", "टाटा": "tata", "ब्रुक बॉन्ड": "brooke bond",
    "पारले जी": "parle g", "पार्ले जी": "parle g", "सर्फ एक्सेल": "surf excel",
    "किसान": "kissan", "लक्स": "lux", "तेल": "oil", "गेहूं का आटा": "wheat flour",
    "गेहूँ का आटा": "wheat flour",
}

# An exact observed mis-transcription is eligible only for read-only lookup.
# Never substitute an unintelligible fragment in a write request.
READ_ONLY_REPAIRS = {
    "saffola refined डोई": "saffola oil",
    "saffola refined दोई": "saffola oil",
    "saffola refined doi": "saffola oil",
}

BRAND_PHRASES = {
    "saffola refined oil": "saffola oil",
    "refined oil saffola": "saffola oil",
    "saffola refined": "saffola oil",
    "aashirvaad wheat flour": "aashirvaad atta",
    "wheat flour aashirvaad": "aashirvaad atta",
    "atta aashirvaad": "aashirvaad atta",
    "ashirvad atta": "aashirvaad atta",
    "ashirwad atta": "aashirvaad atta",
    "ashirvaad atta": "aashirvaad atta",
    "atta shakti": "shakti atta",
    "dhara mustard oil": "dhara tel",
    "mustard oil dhara": "dhara tel",
    "fortune sunflower oil": "fortune tel",
    "sunflower oil fortune": "fortune tel",
}


def product_query(text: str, *, read_only: bool = False) -> str:
    text = re.sub(r"[,;()]+", " ", text.casefold())
    for source, target in sorted(PRODUCT_WORDS_HI.items(), key=lambda pair: -len(pair[0])):
        text = re.sub(r"(?<![\w\u0900-\u097f])" + re.escape(source)
                      + r"(?![\w\u0900-\u097f])", target, text)
    text = " ".join(text.split())
    if read_only and text in READ_ONLY_REPAIRS:
        return READ_ONLY_REPAIRS[text]
    return BRAND_PHRASES.get(text, text)

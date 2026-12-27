"""Predictable, conservative retail command parser for the offline prototype.

No generative API, hidden tool execution, or inferred quantities. All changes
must still pass the existing database validation and dashboard approval.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import re
import unicodedata
from app.voice.retail_vocab import PRODUCT_WORDS_HI

HELP = (
    "Try: Stock of rice; Reorder mustard oil; Sell 2 kg rice to Ramesh Kumar; "
    "Repay 300 for Suresh Kumar; Balance of Rohit Sharma; Today's summary."
)

# Translate only vocabulary deliberately supported by this prototype; unknown
# names are left intact and handled by the resolver, never silently guessed.
HINDI = {
    **PRODUCT_WORDS_HI,
    "आज का हिसाब": "aaj ka hisaab", "आज की बिक्री": "aaj ki sale",
    "बकाया राशि": "balance", "कितना बचा हुआ है": "kitna bacha hai",
    "कितना बचा है": "kitna bacha hai", "कितना बचा": "kitna bacha",
    "कम स्टॉक": "low stock", "कितना उधार": "kitna udhaar",
    "बचा हुआ": "remaining", "स्टॉक चेक": "stock check", "स्टॉक": "stock", "चेक": "check",
    "चावल": "chawal", "आटा": "atta", "चीनी": "cheeni", "शक्कर": "cheeni",
    "राइस": "rice", "शुगर": "sugar", "फ्लोर": "flour", "व्हीट": "wheat",
    "मस्टर्ड ऑयल": "mustard oil", "सनफ्लावर ऑयल": "sunflower oil",
    "मस्टर्ड ऑइल": "mustard oil", "ऑयल": "oil", "ऑइल": "oil",
    "मैगी": "maggi", "नमक": "namak", "चाय पत्ती": "chai patti",
    "सरसों का तेल": "sarson tel", "सरसों तेल": "sarson tel",
    "सूरजमुखी का तेल": "sunflower oil", "चना दाल": "chana dal",
    "अरहर दाल": "arhar dal", "तूर दाल": "toor dal", "हल्दी": "haldi",
    "साबुन": "sabun", "दूध": "doodh", "बिस्कुट": "biscuit",
    "घी": "ghee", "पनीर": "paneer", "पोहा": "poha", "धनिया": "dhania",
    "रमेश": "ramesh", "सुरेश": "suresh", "रोहित": "rohit", "राकेश": "rakesh",
    "कुमार": "kumar", "यादव": "yadav", "शर्मा": "sharma", "गुप्ता": "gupta",
    "सिंह": "singh", "प्रिया": "priya", "देवी": "devi", "मुकेश": "mukesh",
    "वर्मा": "verma", "अंजलि": "anjali", "दीपक": "deepak", "जोशी": "joshi",
    "किलो": "kilo", "किलोग्राम": "kg", "केजी": "kg", "लीटर": "litre", "लिटर": "litre",
    "पैकेट": "packet", "पीस": "piece", "रुपये": "rupees", "रुपए": "rupees",
    "रुपया": "rupees", "उधार": "udhaar", "उधारी": "udhaar",
    "बाकी": "balance", "बकाया": "balance", "बैलेंस": "balance", "भुगतान": "repay", "वापस": "repay",
    "बिक्री": "sale", "सेल": "sale", "सेल्स": "sales", "बेच दो": "bech", "बेचो": "bech", "बेचा": "diya", "दिया": "diya", "दिए": "diye", "दिये": "diye",
    "दे दिए हैं": "de diye", "दे दिए": "de diye", "दोबारा मंगवाओ": "reorder",
    "मंगवाओ": "reorder", "रीऑर्डर": "reorder", "सुझाव": "suggest",
    "कितना": "kitna", "कितनी": "kitni", "कितने": "kitne", "बचा": "bacha", "बचे": "bache", "है": "hai", "हैं": "hain", "कुल": "total", "आज": "aaj",
    "हुई": "hui", "हुआ": "hua", "बताओ": "batao", "प्लीज": "please", "कृपया": "please",
    "को": "ko", "ने": "ne", "का": "ka", "की": "ki", "के": "ke",
    "और": "aur", "में": "mein", "जोड़ो": "add", "करो": "karo", "कर दो": "kar do",
    "एक": "ek", "दो": "do", "तीन": "teen", "चार": "char", "पाँच": "paanch",
    "पांच": "paanch", "छह": "chhe", "सात": "saat", "आठ": "aath", "नौ": "nau",
    "दस": "das", "सौ": "sau", "आधा": "aadha", "डेढ़": "dedh", "ढाई": "dhai",
    "बीस": "20", "तीस": "30", "चालीस": "40", "पचास": "50", "साठ": "60",
    "सत्तर": "70", "अस्सी": "80", "नब्बे": "90", "हजार": "hazaar", "हज़ार": "hazaar",
    "दो सौ पचास": "250", "एक सौ पचास": "150", "तीन सौ पचास": "350",
    "नहीं": "nahi", "नही": "nahi", "मत": "mat",
}
NUMBER_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "ek": "1", "do": "2", "teen": "3", "char": "4", "chaar": "4", "paanch": "5",
    "panch": "5", "chhe": "6", "saat": "7", "aath": "8", "nau": "9", "das": "10",
    "aadha": "0.5", "half": "0.5", "dedh": "1.5", "dhai": "2.5", "savaa": "1.25",
    "eleven": "11", "twelve": "12", "thirteen": "13", "fourteen": "14",
    "fifteen": "15", "sixteen": "16", "seventeen": "17", "eighteen": "18",
    "nineteen": "19", "twenty": "20", "thirty": "30", "forty": "40", "fifty": "50",
    "sixty": "60", "seventy": "70", "eighty": "80", "ninety": "90",
}
# Don't turn the approval phrase "kar do" into a quantity.
NUM = r"\d+(?:\.\d+)?"
UNIT = r"kgs?|kilo(?:gram)?s?|litres?|liters?|ltr|packets?|packs?|pkt|pieces?|pcs|bottles?"
MONEY = r"(?:rs\.?\s*|₹\s*)?"
FORBIDDEN = re.compile(r"\b(?:delete|remove|refund|change price|password|transfer|upi|payment link|cancel|not|never|don['’]t|nahi|nahin|mat|instead|without)\b")


@dataclass(frozen=True)
class Command:
    tool: str
    args: dict
    after_stock: str | None = None


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = "".join(str(unicodedata.decimal(ch)) if ch.isdecimal() else ch for ch in text)
    text = re.sub(r"[।!?;:]", " ", text)
    text = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", text)
    for source, dest in sorted(HINDI.items(), key=lambda item: -len(item[0])):
        text = re.sub(r"(?<!\S)" + re.escape(source) + r"(?=\s|,|$)", dest, text)
    text = re.sub(r"\bkar do\b", "karo", text)
    text = re.sub(r"\b(?:rupaye|rupay|rupya|rupee)\b", "rupees", text)
    # Preserve an English query phrase instead of converting its "do" to 2.
    text = re.sub(r"\bdo (?:we|you) have\b", "is in stock", text)
    for source, dest in NUMBER_WORDS.items():
        text = re.sub(r"\b" + re.escape(source) + r"\b", dest, text)
    # Match the entire decimal: e.g. "dhai sau" is 250, not 2.500.
    text = re.sub(r"(?<![\d.])\b(\d+(?:\.\d+)?)\s+(?:sau|hundred)\b",
                  lambda m: format(Decimal(m[1]) * 100, "f"), text)
    text = re.sub(r"(?<![\d.])\b(\d+(?:\.\d+)?)\s+(?:hazaar|thousand)\b",
                  lambda m: format(Decimal(m[1]) * 1000, "f"), text)
    return " ".join(text.split()).strip(" ,")


def entity(value: str) -> str:
    value = value.strip(" ,")
    if not value or len(value) > 120 or re.search(r"\d|\b(?:and|aur|karo|diya|diye|stock|sale|paid|reorder|credit|udhaar|please)\b", value):
        raise ValueError("Please provide one clear product or customer name.")
    return value


def numeric(value: str) -> float:
    num = float(value)
    if not 0 < num <= 50000:
        raise ValueError("Please enter a positive quantity or amount within the demo limits.")
    return num


def parse_items(value: str) -> list[dict]:
    lines = re.split(r"\s+(?:and|aur)\s+|,\s*", value)
    if not 1 <= len(lines) <= 10:
        raise ValueError("Use 1 to 10 items in a single sale.")
    items = []
    for line in lines:
        match = re.fullmatch(rf"({NUM})\s+(?:({UNIT})\s+(?:of\s+)?)?(.+)", line.strip())
        if not match:
            raise ValueError("Specify every quantity and product, for example 2 kg rice.")
        qty, unit, product = match.groups()
        if unit:
            unit = {"bottles": "bottle", "kilos": "kg", "kgs": "kg"}.get(unit, unit)
        items.append({"product": entity(product), "qty": numeric(qty), **({"unit": unit} if unit else {})})
    return items


def parse_command(raw: str) -> Command:
    text = normalize(raw)
    text = re.sub(r"^(?:please |kripya |aaj )+", "", text)
    if not text or FORBIDDEN.search(text):
        raise ValueError(HELP)

    # Explicit approval must use the authenticated dashboard button, never
    # speech or an untrusted transcript.
    if text in {"yes", "haan", "han", "confirm", "approve", "karo", "हाँ", "हां", "okay", "ok"}:
        raise ValueError("Use Approve on the pending card after checking the exact transaction.")
    if re.fullmatch(r"(?:show (?:me )?)?(?:today'?s? |daily )?(?:summary|sales summary|sale summary|hisaab|ka hisaab|ki sale|total sale|sales)(?: batao| show)?", text) or re.fullmatch(
        r"(?:kitni|kitna) (?:sale|sales)(?: hui| hua| hui hai| hua hai)?", text
    ) or (
        ("kitni sale" in text or "kitna sale" in text) and "udhaar" in text
    ):
        return Command("get_daily_summary", {})
    if text in {"low stock", "low stock items", "which products are low", "stock alerts"}:
        return Command("get_daily_summary", {})

    # Purchase-order approval only creates a pending proposal.
    m = re.fullmatch(rf"(?:approve|propose) (?:order|po)\s*#?(\d+)(?: (?:qty|quantity) ({NUM}))?", text)
    if m:
        if not 0 < int(m[1]) < 2**31:
            raise ValueError("Enter a valid positive draft order ID.")
        return Command("propose_purchase_order", {"draft_po_id": int(m[1]), **({"qty": numeric(m[2])} if m[2] else {})})

    # Repayment and outstanding balance.
    for pattern in (
        rf"(?:repay|repayment) {MONEY}({NUM})(?: rupees)? (?:for|from) (.+)",
        rf"(?:repay|repayment) (.+) {MONEY}({NUM})(?: rupees)?",
        rf"(.+?) (?:paid|repaid|ne) {MONEY}({NUM})(?: rupees)?(?: (?:de diye|diye|diya|repay|paid|repaid))?(?:,? (?:uska )?udhaar update karo)?",
    ):
        m = re.fullmatch(pattern, text)
        if m:
            first, second = m.groups()
            amount, customer = (first, second) if re.fullmatch(NUM, first) else (second, first)
            return Command("propose_repayment", {"customer": entity(customer), "amount_rupees": numeric(amount)})

    for pattern in (r"(?:balance|udhaar)(?: of| for)? (.+)", r"(.+?) (?:ka |ki )?(?:udhaar|balance)(?: kitna(?: hai)?| batao)?"):
        m = re.fullmatch(pattern, text)
        if m and not re.search(r"\d", m[1]):
            return Command("get_customer_balance", {"customer": entity(m[1])})

    # Optional sale credit and after-approval stock check. No extra write is
    # inferred from unrecognised clauses.
    sale = text
    after_stock = None
    m = re.search(r"(?:,\s*(?:(?:and|aur)\s+)?|\s+(?:and|aur)\s+)(?:check stock of ([^,]+)|([^,]+?) ka stock (?:bhi )?check(?: karo| karna)?)$", sale)
    if m:
        after_stock = entity(m[1] or m[2])
        sale = sale[:m.start()].strip(" ,")
    credit = None
    m = re.search(rf"(?:,?\s+)(?:credit {MONEY}({NUM})(?: rupees)?|{MONEY}({NUM})(?: rupees)? (?:udhaar|on credit)(?: mein add karo)?)$", sale)
    if m:
        credit = numeric(m[1] or m[2])
        sale = sale[:m.start()].strip(" ,")
    m = re.fullmatch(r"(?:sell|sale|bech) (.+?)(?: to (.+))?", sale)
    customer = None
    if m:
        items = parse_items(m[1])
        customer = entity(m[2]) if m[2] else None
    else:
        m = re.fullmatch(r"(.+?) ko (.+?) (?:diya|diye|de diya|de diye|bech)(?:,? sale update karo)?", sale)
        if m:
            customer, items = entity(m[1]), parse_items(m[2])
        else:
            m = re.fullmatch(r"(.+?) bech", sale)
            if m:
                items = parse_items(m[1])
    if m:
        if credit is not None and not customer:
            raise ValueError("A credit sale needs a named customer.")
        return Command("propose_sale", {"items": items, **({"customer": customer} if customer else {}), **({"credit_rupees": credit} if credit is not None else {})}, after_stock)

    # Query or reorder from a clear product name.
    for pattern in (r"(.+?) kitna bacha(?: hai)?(?:,? agar stock kam hai toh reorder suggest karo)",
                    r"(?:suggest )?reorder (.+)", r"(.+?) (?:ka )?reorder(?: suggest karo| suggest| karo)?"):
        m = re.fullmatch(pattern, text)
        if m:
            return Command("suggest_reorder", {"product": entity(m[1])})
    for pattern in (
        r"how much (.+?) (?:is left|is in stock|is available)",
        r"how many (.+?) (?:are left|are in stock|are available)",
        r"(?:(?:check|show(?: me)?) (?:the )?)?stock(?: of| for)? (.+)",
        r"(.+?) (?:ka )?stock(?: check| check karo| batao| kitna(?: hai)?| level)?",
        r"(.+?) (?:kitna|kitne) (?:bacha|bache)(?: hai| hain)?",
    ):
        m = re.fullmatch(pattern, text)
        if m:
            return Command("get_stock", {"product": entity(m[1])})
    raise ValueError(HELP)

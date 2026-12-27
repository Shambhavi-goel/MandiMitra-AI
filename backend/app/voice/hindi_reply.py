"""Hindi replies assembled only from structured, verified business data."""
from decimal import Decimal

PRODUCT_NAMES_HI = {
    "Rice (Basmati)": "बासमती चावल",
    "Wheat Flour (Aashirvaad)": "आशीर्वाद आटा",
    "Wheat Flour (Shakti)": "शक्ति आटा",
    "Mustard Oil (Dhara)": "धारा सरसों का तेल",
    "Sunflower Oil (Fortune)": "फॉर्च्यून सूरजमुखी का तेल",
    "Maggi Noodles": "मैगी नूडल्स", "Sugar": "चीनी", "Salt (Tata)": "टाटा नमक",
    "Tea Leaves (Brooke Bond)": "ब्रुक बॉन्ड चाय पत्ती",
    "Toor Dal": "अरहर दाल", "Chana Dal": "चना दाल", "Soap (Lux)": "लक्स साबुन",
    "Detergent (Surf Excel)": "सर्फ एक्सेल डिटर्जेंट", "Biscuit (Parle-G)": "पारले जी बिस्कुट",
    "Milk (Amul Full Cream)": "अमूल फुल क्रीम दूध", "Butter (Amul)": "अमूल मक्खन",
    "Red Chilli Powder": "लाल मिर्च पाउडर", "Turmeric (Haldi)": "हल्दी",
    "Coriander Powder": "धनिया पाउडर", "Garam Masala": "गरम मसाला",
    "Tomato Ketchup (Kissan)": "किसान टमाटर सॉस", "Paneer (Amul)": "अमूल पनीर",
    "Refined Oil (Saffola)": "सफोला रिफाइंड तेल", "Ghee (Amul)": "अमूल घी", "Poha": "पोहा",
}
NAMES_HI = {
    "Ramesh Kumar": "रमेश कुमार", "Suresh Kumar": "सुरेश कुमार", "Suresh Yadav": "सुरेश यादव",
    "Rohit Sharma": "रोहित शर्मा", "Rakesh Singh": "राकेश सिंह", "Ramesh Gupta": "रमेश गुप्ता",
    "Priya Devi": "प्रिया देवी", "Mukesh Verma": "मुकेश वर्मा", "Anjali Singh": "अंजलि सिंह",
    "Deepak Joshi": "दीपक जोशी", "Sharma Traders": "शर्मा ट्रेडर्स", "Gupta Wholesale": "गुप्ता होलसेल",
}
UNITS = {"kg": "किलो", "litre": "लीटर", "liter": "लीटर", "piece": "पीस",
         "packet": "पैकेट", "bottle": "बोतल"}
HELP_HI = ("कृपया साफ़ आदेश दें, जैसे चावल का स्टॉक कितना है, आज की बिक्री बताओ, "
           "या सुरेश कुमार ने तीन सौ रुपये दिए। लेनदेन की पुष्टि स्क्रीन पर करें।")


def name_hi(name):
    return PRODUCT_NAMES_HI.get(name, NAMES_HI.get(name, str(name))) if name else "नकद ग्राहक"


def qty_hi(value, unit):
    number = format(Decimal(str(value)), "f")
    if "." in number:
        number = number.rstrip("0").rstrip(".")
    return f"{number} {UNITS.get(unit, unit)}"


def money_hi(value):
    return f"{float(value):.2f}".removesuffix(".00") + " रुपये"


def _items(items):
    return ", ".join(f"{name_hi(i['product_name'])} {qty_hi(i['qty'], i['unit'])}" for i in items)


def _choices(result):
    candidates = result.get("candidates") or [
        c for item in result.get("ambiguous_items", []) for c in item.get("candidates", [])
    ]
    return " या ".join(dict.fromkeys(name_hi(c["name"]) for c in candidates))


def reply_hi(tool, result, follow_up=None):
    """Render read results, errors, and pending proposals without claiming a write."""
    status = result.get("status", "ok")
    if status == "ambiguous":
        options = _choices(result)
        return (f"एक से ज़्यादा नाम मिले हैं। कृपया पूरा नाम बताइए: {options}।"
                if options else "कृपया पूरा नाम बताइए।")
    if status == "not_found":
        return "दुकान के रिकॉर्ड में यह नाम नहीं मिला। कृपया ब्रांड और सामान का पूरा नाम दोबारा बोलें या लिखें।"
    if status == "needs_confirmation":
        if tool == "propose_sale" and result.get("items"):
            detail = (f"{name_hi(result.get('customer'))} के लिए {_items(result['items'])}। "
                      f"कुल {money_hi(result['total_rupees'])}, नकद {money_hi(result['paid_rupees'])}, "
                      f"उधार {money_hi(result['credit_rupees'])}।")
        elif tool == "propose_repayment":
            detail = (f"{name_hi(result['customer'])} के खाते में {money_hi(result['amount_rupees'])} जमा करने का प्रस्ताव है। "
                      f"पुष्टि के बाद बकाया {money_hi(result['balance_after_rupees'])} होगा।")
        elif tool == "propose_purchase_order":
            detail = (f"{name_hi(result['supplier'])} के लिए {_items(result['items'])} का ऑर्डर, "
                      f"कुल {money_hi(result['total_rupees'])}।")
        else:
            detail = "प्रस्ताव तैयार है। स्क्रीन पर सभी विवरण ध्यान से जाँचें।"
        follow = " पुष्टि के बाद बचा स्टॉक रसीद में दिखेगा।" if follow_up else ""
        return f"{detail} अभी लेनदेन दर्ज नहीं हुआ है। स्क्रीन पर पुष्टि या रद्द करें।{follow}"
    if status == "insufficient_stock":
        return (f"{name_hi(result['product'])} का स्टॉक पर्याप्त नहीं है। "
                f"केवल {qty_hi(result['available'], result['unit'])} उपलब्ध है। बिक्री दर्ज नहीं हुई।")
    if status == "duplicate_suspected":
        return "ऐसा लेनदेन हाल ही में दर्ज हुआ है। दोबारा दर्ज नहीं किया गया।"
    if status == "exceeds_balance":
        return f"यह राशि बकाया {money_hi(result['balance_rupees'])} से अधिक है। कृपया सही राशि बताइए।"
    if status == "credit_limit_exceeded":
        return "इस ग्राहक की उधार सीमा पार हो जाएगी। बिक्री दर्ज नहीं हुई।"
    if status == "below_supplier_minimum":
        return "ऑर्डर आपूर्तिकर्ता की न्यूनतम राशि से कम है। मात्रा जाँचें।"
    if status in {"invalid_quantity", "unit_mismatch"}:
        return "मात्रा या इकाई सही नहीं है। कृपया सही मात्रा और इकाई बताइए।"
    if status == "not_low":
        return f"{name_hi(result['product'])} का स्टॉक पर्याप्त है। {qty_hi(result['stock_qty'], result['unit'])} उपलब्ध है।"
    if status == "suggestion_ready":
        note = " यह ऑर्डर न्यूनतम राशि से कम है।" if result.get("note") else ""
        return (f"{name_hi(result['product'])} का स्टॉक कम है। {qty_hi(result['current_stock'], result['unit'])} बचा है। "
                f"{qty_hi(result['suggested_qty'], result['unit'])} मंगाने का सुझाव है, लागत "
                f"{money_hi(result['est_cost_rupees'])}। ड्राफ़्ट ऑर्डर नंबर {result['draft_po_id']} बना है, भेजा नहीं गया।{note}")
    if status not in {"ok", "resolved"}:
        return "अनुरोध पूरा नहीं हो सका। नतीजे की पुष्टि के लिए स्क्रीन और एक्शन लॉग देखें।"
    if tool == "get_stock":
        low = " स्टॉक कम है।" if result["low_stock"] else ""
        return (f"{name_hi(result['product'])} का {qty_hi(result['stock_qty'], result['unit'])} स्टॉक बचा है। "
                f"कीमत {money_hi(result['price_rupees'])} प्रति {UNITS.get(result['unit'], result['unit'])} है।{low}")
    if tool == "get_customer_balance":
        return f"{name_hi(result['customer'])} का {money_hi(result['balance_rupees'])} उधार बाकी है।"
    if tool == "get_daily_summary":
        low = result.get("low_stock", [])
        return (f"आज {result['num_bills']} बिल बने। बिक्री {money_hi(result['total_rupees'])}, "
                f"नया उधार {money_hi(result['new_udhaar_rupees'])}, "
                f"उधार वापसी {money_hi(result['repayments_rupees'])} और {len(low)} सामान का स्टॉक कम है।")
    return "अनुरोध पूरा हुआ।"


def receipt_hi(result):
    """Speak success only for verified commits."""
    if result.get("status") == "cancelled":
        return "प्रस्ताव रद्द किया गया। नया लेनदेन दर्ज नहीं हुआ।"
    if result.get("status") != "committed" or result.get("verified") is not True:
        return "लेनदेन की पुष्टि नहीं हुई। एक्शन लॉग देखें।"
    if "po_id" in result:
        return f"{name_hi(result.get('supplier'))} का {money_hi(result['total_rupees'])} का ऑर्डर मंज़ूर और सत्यापित हुआ। आपूर्तिकर्ता को नहीं भेजा गया।"
    if "ledger_id" in result:
        if "amount_rupees" not in result:
            return "उधार वापसी सत्यापित हुई। रसीद देखें।"
        return (f"{name_hi(result.get('customer'))} के खाते में {money_hi(result['amount_rupees'])} जमा दर्ज हुआ। "
                f"अब {money_hi(result['balance_after_rupees'])} बाकी है। लेनदेन सत्यापित है।")
    if "total_rupees" in result:
        message = f"बिक्री दर्ज और सत्यापित हुई। कुल {money_hi(result['total_rupees'])}।"
        if result.get("remaining_stock"):
            remaining = ", ".join(f"{name_hi(i['product'])} {qty_hi(i['qty'], i['unit'])}" for i in result["remaining_stock"])
            message += f" बचा स्टॉक: {remaining}।"
        return message
    return "लेनदेन दर्ज और सत्यापित हुआ। रसीद देखें।"

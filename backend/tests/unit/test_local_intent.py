import pytest

from app.voice.local_intent import parse_command
from app.api.assistant import reply_for


@pytest.mark.parametrize("text,tool,key,value", [
    ("Stock of rice", "get_stock", "product", "rice"),
    ("rice kitna bacha hai", "get_stock", "product", "rice"),
    ("चावल कितना बचा है", "get_stock", "product", "chawal"),
    ("Reorder mustard oil", "suggest_reorder", "product", "mustard oil"),
    ("Atta kitna bacha hai? Agar stock kam hai toh reorder suggest karo.", "suggest_reorder", "product", "atta"),
    ("Balance of Rohit Sharma", "get_customer_balance", "customer", "rohit sharma"),
    ("Rohit Sharma ka udhaar kitna hai", "get_customer_balance", "customer", "rohit sharma"),
    ("सुरेश कुमार का उधार कितना है", "get_customer_balance", "customer", "suresh kumar"),
    ("Repay 300 for Suresh Kumar", "propose_repayment", "amount_rupees", 300),
    ("Suresh Kumar ne 300 rupaye de diye. Uska udhaar update kar do.", "propose_repayment", "amount_rupees", 300),
    ("सुरेश कुमार ने तीन सौ रुपये दिए", "propose_repayment", "amount_rupees", 300),
    ("Approve order #12 qty 20", "propose_purchase_order", "draft_po_id", 12),
])
def test_bilingual_queries(text, tool, key, value):
    command = parse_command(text)
    assert command.tool == tool
    assert command.args[key] == value


@pytest.mark.parametrize("text", ["Today's summary", "Aaj ka hisaab", "आज का हिसाब", "low stock"])
def test_summary(text):
    assert parse_command(text).tool == "get_daily_summary"


@pytest.mark.parametrize("text", [
    "Sell 2 kg rice to Ramesh Kumar",
    "Aaj Ramesh Kumar ko 2 kilo chawal diya",
    "आज रमेश कुमार को दो किलो चावल दिया",
])
def test_sale_requires_proposal(text):
    command = parse_command(text)
    assert command.tool == "propose_sale"
    assert command.args["customer"] == "ramesh kumar"
    assert command.args["items"][0]["qty"] == 2


def test_multi_item_credit_sale():
    command = parse_command("Rohit Sharma ko 2 litre mustard oil aur 1 kilo sugar diya, 200 udhaar mein add karo, aur sugar ka stock bhi check karna")
    assert command.tool == "propose_sale"
    assert command.args["credit_rupees"] == 200
    assert len(command.args["items"]) == 2
    assert command.after_stock == "sugar"


@pytest.mark.parametrize("text", [
    "yes", "confirm", "approve", "haan", "transfer 500", "delete customer",
    "sell rice", "sell 0 kg rice", "sell 2 rice credit 10", "sell 2 rice and sugar",
    "sell 2 kg rice to ramesh and delete stock", "sell -5 kg rice",
    "repay 0 for Ramesh", "hello", "approve order zero", "stock of rice and sugar",
])
def test_invalid_or_unsafe_command_never_dispatches(text):
    with pytest.raises(ValueError):
        parse_command(text)


def test_pending_reply_does_not_claim_written():
    reply = reply_for("propose_sale", {"status": "needs_confirmation", "summary": "Rice 2 kg"})
    assert "Nothing has been committed" in reply

"""Server-side confirmation gate: check that the merchant actually said yes."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

AFFIRM = re.compile(
    r"\b(haan|han|ha|haa|yes|yeah|yep|ok|okay|theek|thik|sahi|kar do|karo|confirm|bilkul|zaroor|done|perfect)\b",
    re.I,
)
NEGATE = re.compile(
    r"\b(nahi|nahin|nain|no|mat|ruko|ruk|cancel|galat|wait|stop|ek second|hold on|ruka)\b",
    re.I,
)


@dataclass
class PendingState:
    token: str
    action_type: str
    summary: str
    proposed_at: datetime
    expires_at: datetime
    read_back_done_ts: Optional[datetime] = None


@dataclass
class SessionState:
    id: str
    pending: dict[str, PendingState] = field(default_factory=dict)
    user_turns: list[dict] = field(default_factory=list)  # {text, ts}
    # Context for entity resolution
    recent_product_ids: list[int] = field(default_factory=list)
    recent_customer_ids: list[int] = field(default_factory=list)
    user_end_ts: Optional[datetime] = None
    first_audio_ts: Optional[datetime] = None
    model_spoke: bool = False

    def on_user_text(self, text: str) -> None:
        self.user_turns.append({"text": text, "ts": datetime.now(timezone.utc)})
        # Keep last 10 turns
        if len(self.user_turns) > 10:
            self.user_turns = self.user_turns[-10:]

    def on_model_text(self, text: str) -> None:
        """Collect output transcription; fragments alone do not complete read-back."""
        if text.strip():
            self.model_spoke = True

    def finish_model_turn(self) -> None:
        """Only an uninterrupted, completed model turn can open the voice gate."""
        if self.model_spoke:
            for state in self.pending.values():
                if state.read_back_done_ts is None:
                    state.read_back_done_ts = datetime.now(timezone.utc)
        self.model_spoke = False

    def mark_first_audio(self) -> None:
        self.first_audio_ts = datetime.now(timezone.utc)

    def user_turns_after(self, ts: datetime) -> list[dict]:
        return [t for t in self.user_turns if t["ts"] > ts]

    def add_product_context(self, product_id: int) -> None:
        if product_id not in self.recent_product_ids:
            self.recent_product_ids.insert(0, product_id)
            self.recent_product_ids = self.recent_product_ids[:5]

    def add_customer_context(self, customer_id: int) -> None:
        if customer_id not in self.recent_customer_ids:
            self.recent_customer_ids.insert(0, customer_id)
            self.recent_customer_ids = self.recent_customer_ids[:5]

    def context_product_ids(self) -> set[int]:
        return set(self.recent_product_ids[:3])

    def context_customer_ids(self) -> set[int]:
        return set(self.recent_customer_ids[:3])


def gate_allows(session: SessionState, token: str) -> tuple[bool, str]:
    """
    Return (allowed, reason).
    Checks: token known, not expired, affirmative user turn after read-back.
    """
    state = session.pending.get(token)
    if state is None:
        return False, "unknown_token"

    now = datetime.now(timezone.utc)
    if now > state.expires_at:
        return False, "expired"

    if state.read_back_done_ts is None:
        return False, "read_back_incomplete"

    read_back_ts = state.read_back_done_ts
    turns_after = session.user_turns_after(read_back_ts)

    if not turns_after:
        return False, "no_user_reply_yet"

    last = unicodedata.normalize("NFKC", turns_after[-1]["text"]).casefold().strip()
    if NEGATE.search(last) or any(word in last for word in ("नहीं", "नही", "मत", "रुको", "गलत")):
        return False, "user_negated"

    # A complete, explicit approval only — not "yes, make that 3 kilos",
    # background speech, or an unrelated instruction containing "okay".
    last = re.sub(r"[.,!?।]+", " ", last)
    last = " ".join(last.split())
    accepted = (
        r"(?:(?:haan|han|ha|haa|yes|yeah|yep|ok|okay|theek|thik|sahi|bilkul|zaroor)"
        r"(?: ji)?(?: (?:kar do|karo|confirm|approve|go ahead|please do))?"
        r"|(?:kar do|karo|confirm|approve|go ahead|yes please)"
        r"|(?:हाँ|हां|हा|जी|ठीक है|बिल्कुल)(?: जी)?(?: (?:कर दो|करो|कन्फर्म करो))?"
        r"|(?:कर दो|करो|जी हाँ|जी हां))"
    )
    if re.fullmatch(accepted, last):
        return True, "ok"

    return False, "no_affirmation"

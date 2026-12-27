"""Unit tests for the confirmation gate."""
import pytest
from datetime import datetime, timezone, timedelta
from app.voice.confirm_gate import SessionState, PendingState, gate_allows, AFFIRM, NEGATE


def make_session_with_pending(token="pa_test", with_affirm=True, with_negate=False):
    sess = SessionState(id="test_sess")
    now = datetime.now(timezone.utc)
    state = PendingState(
        token=token,
        action_type="sale",
        summary="test",
        proposed_at=now - timedelta(seconds=10),
        expires_at=now + timedelta(seconds=100),
        read_back_done_ts=now - timedelta(seconds=5),
    )
    sess.pending[token] = state

    if with_affirm:
        sess.user_turns.append({"text": "haan kar do", "ts": now - timedelta(seconds=2)})
    if with_negate:
        sess.user_turns.append({"text": "nahi ruko", "ts": now - timedelta(seconds=2)})

    return sess


class TestGate:
    def test_allows_with_haan(self):
        sess = make_session_with_pending(with_affirm=True)
        allowed, reason = gate_allows(sess, "pa_test")
        assert allowed

    def test_rejects_with_nahi(self):
        sess = make_session_with_pending(with_affirm=False, with_negate=True)
        allowed, reason = gate_allows(sess, "pa_test")
        assert not allowed
        assert reason == "user_negated"

    def test_rejects_unknown_token(self):
        sess = SessionState(id="test")
        allowed, reason = gate_allows(sess, "pa_unknown")
        assert not allowed
        assert reason == "unknown_token"

    def test_rejects_expired_token(self):
        sess = SessionState(id="test")
        now = datetime.now(timezone.utc)
        sess.pending["pa_x"] = PendingState(
            token="pa_x",
            action_type="sale",
            summary="test",
            proposed_at=now - timedelta(seconds=200),
            expires_at=now - timedelta(seconds=10),  # already expired
        )
        sess.user_turns.append({"text": "haan", "ts": now})
        allowed, reason = gate_allows(sess, "pa_x")
        assert not allowed
        assert reason == "expired"

    def test_rejects_no_user_reply(self):
        sess = make_session_with_pending(with_affirm=False)
        allowed, reason = gate_allows(sess, "pa_test")
        # No turns after read_back_done_ts → no_user_reply_yet or no_affirmation
        assert not allowed


class TestRegexes:
    def test_affirm_matches(self):
        for word in ["haan", "han", "yes", "ok", "okay", "kar do", "confirm", "bilkul", "theek"]:
            assert AFFIRM.search(word), f"AFFIRM should match '{word}'"

    def test_negate_matches(self):
        for word in ["nahi", "no", "cancel", "ruko", "stop", "galat"]:
            assert NEGATE.search(word), f"NEGATE should match '{word}'"


@pytest.mark.parametrize("text", ["maybe", "yes, change it to 3", "okay add another packet", "background speech", "haan nahi", "हाँ लेकिन 2 किलो"])
def test_does_not_treat_uncertain_or_correcting_reply_as_approval(text):
    session = make_session_with_pending(with_affirm=False)
    session.on_user_text(text)
    assert not gate_allows(session, "pa_test")[0]


@pytest.mark.parametrize("text", ["हाँ", "हां कर दो", "yes please", "haan kar do", "ठीक है"])
def test_explicit_hindi_and_hinglish_confirmation(text):
    session = make_session_with_pending(with_affirm=False)
    session.on_user_text(text)
    assert gate_allows(session, "pa_test")[0]


def test_read_back_must_be_completed_not_just_transcription_fragment():
    session = make_session_with_pending(with_affirm=True)
    pending = session.pending["pa_test"]
    pending.read_back_done_ts = None
    session.on_model_text("Rice")
    assert gate_allows(session, "pa_test") == (False, "read_back_incomplete")
    session.finish_model_turn()
    assert not gate_allows(session, "pa_test")[0]
    session.on_user_text("haan")
    assert gate_allows(session, "pa_test")[0]

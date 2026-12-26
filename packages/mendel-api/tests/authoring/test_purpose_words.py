"""Each model call's purpose is said in words, from the purpose (audit 4, X15): the browser kept
the words for seven of eleven and showed the others' ids, such as "agent"."""

from mendel_api.authoring.types import Purpose
from mendel_api.routes.authoring import AuthoringCallView


def test_every_purpose_has_words():
    assert list(Purpose)
    for purpose in Purpose:
        assert purpose.words and purpose.words != purpose.value, purpose
    assert Purpose.AGENT.words and Purpose.COMPACTION.words


def test_an_old_purpose_reads_its_id():
    call = AuthoringCallView(id="c", purpose="retired_purpose", model="m", input=None, output=None,
                             cached=None, duration_ms=None, state="ok", response=None,
                             at="2026-12-25T10:00:00Z")
    assert call.purpose_words == "retired_purpose"
    assert call.model_copy(update={"purpose": "agent"}).purpose_words \
        == Purpose.AGENT.words

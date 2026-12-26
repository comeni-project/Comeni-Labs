"""Every forge piece kind has its work, read from the kind (audit 4, X15)."""

from mendel_api.services.forge.work import WORK
from mendel_forge.pieces.kinds import KINDS


def test_every_kind_has_work():
    assert KINDS and set(WORK) == set(KINDS)

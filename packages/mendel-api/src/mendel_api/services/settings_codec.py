"""Sealing secrets stored from the menu: `comeni_core.settings.codec`, which Wiener shares
(#618). Kept as this module so Mendel's imports read as they did."""

from comeni_core.settings.codec import (
    FernetCodec,
    UnreadableSecret,
    codec_from_env,
    key_problem,
)

__all__ = ["FernetCodec", "UnreadableSecret", "codec_from_env", "key_problem"]

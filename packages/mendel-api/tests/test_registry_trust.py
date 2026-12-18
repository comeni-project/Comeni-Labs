"""A registry release is trusted only as its Sigstore bundle and its manifest say (#661).

The signature itself is Sigstore's to check; these tests stand a stub in for it, so they never
reach Sigstore. What they hold is everything around it: who must have signed, for which tag, and
that the bytes signed are the bytes read.
"""

import pytest
from comeni_core import registry_manifest as rm
from mendel_api.services import registry_trust as trust


def _layer(root):
    code = root / "measurers" / "formats" / "fastq" / "piece"
    code.mkdir(parents=True)
    (code / "main.py").write_text("# reads\n")
    (root / "measurers" / "formats" / "fastq" / "format.yml").write_text("id: fastq\n")
    (root / "registry.yml").write_text("name: test\n")
    return root


class Stub:
    def __init__(self, fails: str | None = None):
        self.fails, self.calls = fails, []

    def __call__(self, data, bundle, identity, issuer):
        self.calls.append((data, bundle, identity, issuer))
        if self.fails:
            raise trust.Untrusted(self.fails)


def test_a_verified_manifest_is_returned(tmp_path):
    made = rm.build(_layer(tmp_path), "v0.9.0", "abc")
    stub = Stub()
    assert trust.verified(rm.canonical(made), b"bundle", "v0.9.0", verify=stub) == made
    assert stub.calls == [(rm.canonical(made), b"bundle", rm.signer_identity("v0.9.0"),
                           rm.SIGNER_ISSUER)]


def test_a_failed_signature_is_untrusted(tmp_path):
    made = rm.build(_layer(tmp_path), "v0.9.0", "abc")
    with pytest.raises(trust.Untrusted, match="not the registry's"):
        trust.verified(rm.canonical(made), b"bundle", "v0.9.0", verify=Stub("not the registry's"))


def test_a_manifest_for_another_tag_is_untrusted(tmp_path):
    """A valid signature on another release's manifest must not vouch for this one."""
    made = rm.build(_layer(tmp_path), "v0.8.0", "abc")
    with pytest.raises(trust.Untrusted, match="v0.8.0"):
        trust.verified(rm.canonical(made), b"bundle", "v0.9.0", verify=Stub())


def test_non_canonical_bytes_are_untrusted(tmp_path):
    made = rm.build(_layer(tmp_path), "v0.9.0", "abc")
    loose = made.model_dump_json(indent=2).encode()
    with pytest.raises(trust.Untrusted, match="canonical"):
        trust.verified(loose, b"bundle", "v0.9.0", verify=Stub())


def test_check_layer_names_a_changed_piece(tmp_path):
    layer = _layer(tmp_path)
    made = rm.build(layer, "v0.9.0", "abc")
    assert trust.check_layer(layer, made) == []
    (layer / "measurers" / "formats" / "fastq" / "piece" / "main.py").write_text("# changed\n")
    problems = trust.check_layer(layer, made)
    assert any("measurers/formats/fastq" in p for p in problems)
    assert any("the layer" in p for p in problems)


def test_a_bundle_that_is_not_one_is_untrusted():
    """The real verifier refuses bytes that are no Sigstore bundle before it reaches the network."""
    with pytest.raises(trust.Untrusted):
        trust.sigstore_verify(b"{}", b"not a bundle", rm.signer_identity("v0.9.0"),
                              rm.SIGNER_ISSUER)


# ── the real thing: registry v0.9.1, the first release the registry's workflow signed ──────

V091 = __import__("pathlib").Path(__file__).parent / "fixtures" / "registry-v0.9.1"


def _real(tag: str, manifest: bytes | None = None):
    def verify(data, bundle, identity, issuer):
        trust.sigstore_verify(data, bundle, identity, issuer,
                              trusted_root=V091 / "trusted_root.json")

    return trust.verified(manifest or (V091 / rm.MANIFEST).read_bytes(),
                          (V091 / rm.BUNDLE).read_bytes(), tag, verify=verify)


def test_the_v0_9_1_bundle_verifies_offline():
    found = _real("v0.9.1")
    assert found.tag == "v0.9.1" and found.pieces


def test_the_v0_9_1_bundle_is_refused_for_another_tag():
    """Its certificate names `@refs/tags/v0.9.1`: it cannot vouch for v0.9.2."""
    with pytest.raises(trust.Untrusted, match="does not verify"):
        _real("v0.9.2")


def test_one_changed_byte_is_refused():
    raw = (V091 / rm.MANIFEST).read_bytes()
    changed = raw.replace(b'"v0.9.1"', b'"v0.9.9"', 1)
    assert changed != raw
    with pytest.raises(trust.Untrusted, match="does not verify"):
        _real("v0.9.1", manifest=changed)


def test_a_verifier_that_cannot_start_is_untrusted_never_a_crash(monkeypatch):
    """Found on the dev stack: Sigstore keeps its trust root under the home folder, and a
    container's user had none it could write (`PermissionError: '/.cache'`). `follow` must record
    why and carry on, never raise."""
    from sigstore.verify import Verifier

    def cannot(*_args, **_kw):
        raise PermissionError(13, "Permission denied", "/.cache")

    monkeypatch.setattr(Verifier, "production", staticmethod(cannot))
    with pytest.raises(trust.Untrusted, match="Permission denied"):
        trust.sigstore_verify((V091 / rm.MANIFEST).read_bytes(), (V091 / rm.BUNDLE).read_bytes(),
                              rm.signer_identity("v0.9.1"), rm.SIGNER_ISSUER)

"""Following a release checks its signature (#661). Warn-only by default: a release that is not
shown to be the registry's is still used and says so; `require` refuses it. Fake GitHub, stub
Sigstore."""

import shutil

import pytest
from comeni_core import registry_manifest as rm
from mendel_api.services import registry_releases, registry_trust
from mendel_api.settings import settings
from mendel_forge.releases import Release
from support.paths import REGISTRY

COMMIT = "a" * 40


class SignedSource:
    """Releases whose assets are a manifest of what `download` writes, or nothing."""

    def __init__(self, *tags, unsigned=(), tampered=(), unreadable=False):
        self.tags, self.unsigned, self.tampered = list(tags), set(unsigned), set(tampered)
        self.unreadable = unreadable

    def releases(self):
        return [Release(tag=t) for t in self.tags]

    def download(self, tag, into):
        shutil.copytree(REGISTRY, into, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        if tag in self.tampered:
            fastq = next(into.glob("measurers/formats/fastq/piece/*.py"))
            fastq.write_text(fastq.read_text() + "\n# changed after signing\n")
        return COMMIT

    def asset(self, tag, name):
        if self.unreadable or tag in self.unsigned:
            return None
        clean = rm.build(REGISTRY, tag, COMMIT)
        return rm.canonical(clean) if name == rm.MANIFEST else b"bundle"


@pytest.fixture
def follow(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "registries_root", tmp_path / "registries")
    monkeypatch.setattr(registry_releases, "verify", lambda data, bundle, identity, issuer: None)

    def run(source, mode="warn"):
        monkeypatch.setattr(settings, "registry_signatures", mode)
        monkeypatch.setattr(registry_releases, "source", lambda: source)
        monkeypatch.setattr(registry_releases, "_wanted", lambda: "latest")
        return registry_releases.follow()

    yield run
    for path in (tmp_path / "registries").rglob("*"):
        if path.is_dir():
            path.chmod(0o755)


def test_a_verified_release_stores_its_manifest(follow):
    assert follow(SignedSource("v0.9.0")) == "v0.9.0"
    found = registry_releases.manifest_of(registry_releases._fetched("v0.9.0"))
    assert found is not None and found.tag == "v0.9.0" and found.pieces
    assert registry_releases.status().signature == "verified"


def test_an_unsigned_release_is_followed_in_warn_mode_and_recorded(follow):
    assert follow(SignedSource("v0.9.0", unsigned={"v0.9.0"})) == "v0.9.0"
    assert registry_releases.status().signature == "unsigned"
    assert registry_releases.manifest_of(registry_releases._fetched("v0.9.0")) is None
    assert "not signed" in registry_releases.describe()


def test_an_unsigned_release_is_not_followed_in_require_mode(follow):
    source = SignedSource("v0.8.0", "v0.9.0", unsigned={"v0.9.0"})
    assert follow(source, mode="require") == "v0.8.0"
    assert "v0.9.0" in registry_releases.status().refused


def test_a_changed_download_is_untrusted(follow):
    assert follow(SignedSource("v0.9.0", tampered={"v0.9.0"})) == "v0.9.0"
    said = registry_releases.status().signature
    assert said.startswith("untrusted") and "measurers/formats/fastq" in said
    # Already in use, it stays current, as a release that stops loading does; its code is what
    # `require` stops: the run-time check finds no verified manifest for it.
    assert follow(SignedSource("v0.9.0", tampered={"v0.9.0"}), mode="require") == "v0.9.0"
    assert "v0.9.0" in registry_releases.status().refused
    assert registry_releases.manifest_of(registry_releases._fetched("v0.9.0")) is None


def test_a_signature_that_does_not_verify_is_untrusted(follow, monkeypatch):
    def refuse(data, bundle, identity, issuer):
        raise registry_trust.Untrusted("not the registry's workflow")

    monkeypatch.setattr(registry_releases, "verify", refuse)
    assert follow(SignedSource("v0.9.0")) == "v0.9.0"
    assert "not the registry's workflow" in registry_releases.status().signature


def test_assets_that_cannot_be_read_count_as_unsigned(follow):
    assert follow(SignedSource("v0.9.0", unreadable=True)) == "v0.9.0"
    assert registry_releases.status().signature == "unsigned"


def test_assets_attached_after_the_release_are_found_on_the_next_look(follow):
    """The workflow signs after the release is published: a look in between saw no assets."""
    assert follow(SignedSource("v0.9.0", unsigned={"v0.9.0"})) == "v0.9.0"
    assert follow(SignedSource("v0.9.0")) == "v0.9.0"
    assert registry_releases.status().signature == "verified"


def test_github_reads_a_release_asset_by_name():
    import httpx
    from mendel_api.services.github_releases import GitHubReleases

    def handler(request):
        if request.url.path == "/repos/x/y/releases/tags/v0.9.0":
            return httpx.Response(200, json={"assets": [
                {"name": rm.MANIFEST, "browser_download_url": "https://files.example/m"}]})
        if request.url.host == "files.example":
            return httpx.Response(200, content=b"signed bytes")
        return httpx.Response(404)

    github = GitHubReleases("x/y", httpx.Client(transport=httpx.MockTransport(handler)))
    assert github.asset("v0.9.0", rm.MANIFEST) == b"signed bytes"
    assert github.asset("v0.9.0", rm.BUNDLE) is None, "no asset by that name"
    assert github.asset("v0.1.0", rm.MANIFEST) is None, "no such release"

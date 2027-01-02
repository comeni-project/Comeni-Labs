"""The release workflow's checks, exercised without cutting a release.

Comeni releases as **one product version** (decided 2026-12-03): one tag `v<version>`, every
package and the web app at that version, one changelog section, one GitHub Release. What only
ever runs on a tag push is reproduced here against the same manifests the workflow reads.
"""

import json
import re
import tomllib

import yaml
from support.paths import ROOT

WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"
TAG = re.compile(r"^v(?P<version>\d+\.\d+\.\d+)$")


def _versions() -> dict[str, str]:
    """Every manifest the product version is written in: the workspace, each package, the app."""
    manifests = [ROOT / "pyproject.toml", *sorted((ROOT / "packages").glob("*/pyproject.toml"))]
    found = {str(path.relative_to(ROOT)): tomllib.loads(path.read_text())["project"]["version"]
             for path in manifests}
    found["frontend/package.json"] = json.loads((ROOT / "frontend/package.json").read_text())[
        "version"]
    return found | _in_code()


def _in_code() -> dict[str, str]:
    """Where the code says its version: each `__version__`, each API's `info.version`, and the
    API documents the browser's clients are generated from."""
    import comeni_core
    import mendel_compiler
    import mendel_resolver
    from mendel_agent.main import create_app as mendel_app
    from wiener_api.main import create_app as wiener_app

    found = {f"{module.__name__}.__version__": module.__version__
             for module in (comeni_core, mendel_compiler, mendel_resolver)}
    found["mendel-api openapi"] = mendel_app().openapi()["info"]["version"]
    found["wiener-api openapi"] = wiener_app().openapi()["info"]["version"]
    for name in ("openapi.json", "openapi.wiener.json"):
        found[f"frontend/{name}"] = json.loads((ROOT / "frontend" / name).read_text())["info"][
            "version"]
    return found


def test_the_workflow_only_fires_on_a_version_tag():
    document = yaml.safe_load(WORKFLOW.read_text())
    # `on` parses as the boolean True in YAML 1.1 — the reason this is not `document["on"]`.
    triggers = document[True] if True in document else document["on"]
    assert triggers["push"]["tags"] == ["v*"]


def test_every_manifest_carries_the_one_product_version():
    """A package at another version would be released under a tag that does not name it."""
    versions = _versions()
    assert len(versions) > 10, "the manifests were not found; nothing below is checked"
    assert len(set(versions.values())) == 1, versions


def test_the_workflow_checks_the_tag_against_every_manifest():
    """The refusal, in the workflow itself: a tag is a claim about a version, and a manifest
    disagreeing is the release-time shape of `MD0223`."""
    text = WORKFLOW.read_text()
    assert "packages/*/pyproject.toml" in text and "frontend/package.json" in text
    version = next(iter(_versions().values()))
    assert TAG.match(f"v{version}")


def test_the_workflow_gates_on_make_check_and_says_why():
    """`make verify` needs Docker and the slow lane; nightly covers it. A release blocked on a
    container pull is a release people stop cutting — and that is recorded in the workflow, not
    only in a plan nobody re-reads."""
    text = WORKFLOW.read_text()
    assert "run: make check" in text
    assert "make verify" in text, (
        "the decision not to use it must be written down where it was made"
    )


def test_the_notes_are_extracted_before_the_build():
    """A missing changelog section should fail before anything is built, not after."""
    text = WORKFLOW.read_text()
    assert text.index("changelog_section.py") < text.index("uv build")
    assert "uv build --all-packages" in text


def test_the_gate_has_the_databases_and_node_make_check_needs():
    """The first `v0.0.1` run failed at the gate: no PostgreSQL, so every database test failed
    to connect. `make check` needs the test databases (`make test-db`) and Node 22 for the
    architecture model, as CI's jobs provide them; an unreachable database must fail, not skip."""
    text = WORKFLOW.read_text()
    gate = text.index("run: make check")
    assert -1 < text.find("run: make test-db") < gate
    assert -1 < text.find('node-version: "22"') < gate
    assert 'COMENI_REQUIRE_DB: "1"' in text


# ── the images and the install bundle (plan: release images) ──────────────────────────────


def _jobs() -> dict:
    return yaml.safe_load(WORKFLOW.read_text())["jobs"]


def test_each_image_is_built_natively_for_both_architectures():
    images = _jobs()["images"]
    matrix = images["strategy"]["matrix"]
    assert {i["name"] for i in matrix["image"]} == {
        "comeni", "comeni-forge", "comeni-web", "comeni-labs"}
    assert {(p["arch"], p["runner"]) for p in matrix["platform"]} == {
        ("amd64", "ubuntu-latest"), ("arm64", "ubuntu-24.04-arm")}
    [build] = [s for s in images["steps"] if s.get("id") == "build"]
    assert "push-by-digest=true" in build["with"]["outputs"], "no tag before the smoke test"
    assert "compression=zstd" in build["with"]["outputs"], "the smaller download"
    [python] = [i for i in matrix["image"] if i["name"] == "comeni"]
    assert python["target"] == "runtime", "the release image is the one without git"
    [forge] = [i for i in matrix["image"] if i["name"] == "comeni-forge"]
    assert (forge["file"], forge["target"]) == ("Dockerfile", "forge"), "--maintainer runs it"
    assert build["with"]["provenance"] == "mode=max" and build["with"]["sbom"] is True


def test_nothing_is_published_before_the_bundle_installs_on_those_images():
    jobs = _jobs()
    assert jobs["images"]["needs"] == "check", "no image for a tag that fails the gate"
    assert set(jobs["smoke"]["needs"]) >= {"check", "manifest"}
    assert set(jobs["publish"]["needs"]) >= {"smoke", "manifest", "check"}
    smoke = " ".join(s.get("run", "") for s in jobs["smoke"]["steps"])
    assert "tools/release_smoke.sh" in smoke and "@$(cat index/" in smoke
    publish = " ".join(s.get("run", "") for s in jobs["publish"]["steps"])
    assert "gh release create" in publish and "SHA256SUMS" in publish
    assert "bundle/install.sh" in publish, "the one-line installer is a release file"
    assert "imagetools create" in publish


def test_the_images_are_signed_keylessly():
    manifest = _jobs()["manifest"]
    assert manifest["permissions"].get("id-token") == "write"
    assert any("cosign sign --yes" in s.get("run", "") for s in manifest["steps"])


def test_only_the_jobs_that_need_it_may_write():
    document = yaml.safe_load(WORKFLOW.read_text())
    assert document["permissions"] == {"contents": "read"}
    jobs = document["jobs"]
    writers = {name for name, job in jobs.items()
               if any(v == "write" for v in (job.get("permissions") or {}).values())}
    assert writers == {"images", "manifest", "publish"}
    assert jobs["publish"]["permissions"]["contents"] == "write"
    assert "id-token" not in jobs["images"]["permissions"]


def test_the_web_app_installs_on_every_architecture_the_release_builds():
    """A native binary pinned for one platform (npm/cli#4828's workaround) must be optional:
    a required x64 package makes `npm ci` refuse on the arm64 runner, and the release stops."""
    import json
    import re

    manifest = json.loads((ROOT / "frontend" / "package.json").read_text())
    platform = re.compile(r"-(linux|darwin|win32|freebsd)-(x64|arm64|ia32|arm)\b")
    required = {**manifest.get("dependencies", {}), **manifest.get("devDependencies", {})}
    assert required
    pinned = sorted(name for name in required if platform.search(name))
    assert not pinned, f"platform-only packages must be optionalDependencies: {pinned}"


def _expand(text: str, **values: str) -> str:
    return re.sub(r"\$\{\{\s*matrix\.([\w.]+)\s*\}\}", lambda m: values[m.group(1)], text)


def test_each_image_joins_only_its_own_digests():
    """The manifest job downloads one image's digests by pattern, merged into one folder whose
    files are named by architecture: a pattern that also matches another image's artifacts
    overwrites a digest with the other image's (v0.1.0's first run: `digest-comeni-*` took
    comeni-web's arm64 digest, and the join failed with `not found`)."""
    from fnmatch import fnmatchcase

    jobs = yaml.safe_load(WORKFLOW.read_text())["jobs"]
    images = jobs["images"]["strategy"]["matrix"]["image"]
    arches = [p["arch"] for p in jobs["images"]["strategy"]["matrix"]["platform"]]
    [upload] = [s for s in jobs["images"]["steps"] if "upload-artifact" in s.get("uses", "")]
    [download] = [s for s in jobs["manifest"]["steps"] if "download-artifact" in s.get("uses", "")]
    assert len(images) >= 2 and arches
    names = {(i["name"], a): _expand(upload["with"]["name"], **{"image.name": i["name"],
                                                                 "platform.arch": a})
             for i in images for a in arches}
    for image in jobs["manifest"]["strategy"]["matrix"]["image"]:
        pattern = _expand(download["with"]["pattern"], image=image)
        matched = {key for key, name in names.items() if fnmatchcase(name, pattern)}
        assert matched == {(image, a) for a in arches}, (image, pattern, sorted(matched))


def test_every_job_names_the_same_images():
    """One list of the images a release publishes: the build matrix, the manifest matrix and
    the IMAGES the smoke and publish jobs loop over. An image missing from one is built and
    never published, or published without being smoke-tested."""
    workflow = yaml.safe_load(WORKFLOW.read_text())
    listed = workflow["env"]["IMAGES"].split()
    built = [i["name"] for i in workflow["jobs"]["images"]["strategy"]["matrix"]["image"]]
    joined = workflow["jobs"]["manifest"]["strategy"]["matrix"]["image"]
    assert "comeni-labs" in listed, "the Docker-only launcher is released"
    assert "comeni-forge" in listed, "the image --maintainer installs is released"
    assert listed == built == joined
    for job in ("smoke", "publish"):
        steps = workflow["jobs"][job]["steps"]
        loops = [s["run"] for s in steps if "for image in" in s.get("run", "")]
        assert loops and all("for image in $IMAGES" in run for run in loops), job


def test_the_release_is_smoke_tested_through_both_ways_in():
    smoke = yaml.safe_load(WORKFLOW.read_text())["jobs"]["smoke"]["steps"]
    runs = [s for s in smoke if "release_smoke.sh" in s.get("run", "")]
    ways = {s.get("env", {}).get("SMOKE_VIA", "installer") for s in runs}
    assert ways == {"installer", "launcher"}


def test_the_launcher_image_is_built_from_the_generated_bundle():
    images = yaml.safe_load(WORKFLOW.read_text())["jobs"]["images"]
    build = next(s for s in images["steps"] if s.get("id") == "build")
    assert build["with"]["build-contexts"].startswith("bundle=release/comeni-")
    assert any("tar -xzf" in s.get("run", "") for s in images["steps"])
    dockerfile = (ROOT / "ops" / "release" / "launcher.Dockerfile").read_text()
    assert "COPY --from=bundle / /opt/comeni-labs" in dockerfile and "setpriv" in dockerfile

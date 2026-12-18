# Registry v0.9.1, as signed

The first registry release signed by `comeni-registry`'s release workflow (#661), recorded so
tests verify a real Sigstore bundle without reaching Sigstore:

- `layer-manifest.json` and `layer-manifest.json.sigstore.json`: the release's two assets
  (`gh release download v0.9.1 --repo comeni-project/comeni-registry -p 'layer-manifest*'`).
- `trusted_root.json`: Sigstore's production trust root as the verifying client held it on
  2026-12-18 (`~/.cache/sigstore-python/tuf/…/trusted_root.json`). Production verification
  fetches the current one; this copy only lets the test run offline.

#!/usr/bin/env python3
"""Wrap pack.json in an in-toto v1 Statement and sign it.

LOCAL STAND-IN. In CI use Sigstore instead (keyless, logged in Rekor):
    cosign attest-blob --type https://example.com/agent-change-evidence/v1 \
        --predicate pack.json --bundle pack.sigstore.json <artifact>
  or the GitHub Action actions/attest with predicate-type / predicate-path.

This script uses a local Ed25519 key so the demo runs offline.

  sign_pack.py sign   <pack-dir> --key demo.key
  sign_pack.py verify <pack-dir> --pub demo.pub
"""
import argparse
import base64
import hashlib
import json
import pathlib
import sys

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

PREDICATE = "https://example.com/agent-change-evidence/v1"


def statement(pack_dir):
    pack = json.loads((pack_dir / "pack.json").read_text())
    manifest = (pack_dir / "MANIFEST.sha256").read_bytes()
    return {
        "_type": "https://in-toto.io/Statement/v1",
        "subject": [
            {"name": f"git+{pack['change']['repo']}", "digest": {"gitCommit": pack["change"]["head_sha"]}},
            {"name": "MANIFEST.sha256", "digest": {"sha256": hashlib.sha256(manifest).hexdigest()}},
        ],
        "predicateType": PREDICATE,
        "predicate": pack,
    }


def pae(payload_type, payload):  # DSSE pre-authentication encoding
    return b"DSSEv1 %d %s %d %s" % (len(payload_type), payload_type.encode(), len(payload), payload)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["keygen", "sign", "verify"])
    ap.add_argument("pack_dir", nargs="?")
    ap.add_argument("--key", default="demo.key")
    ap.add_argument("--pub", default="demo.pub")
    a = ap.parse_args()

    if a.mode == "keygen":
        k = Ed25519PrivateKey.generate()
        pathlib.Path(a.key).write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        pathlib.Path(a.pub).write_bytes(k.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
        print(f"KEY     wrote {a.key} / {a.pub} (demo only)")
        return 0

    d = pathlib.Path(a.pack_dir)
    pt = "application/vnd.in-toto+json"
    if a.mode == "sign":
        payload = json.dumps(statement(d), sort_keys=True, separators=(",", ":")).encode()
        key = serialization.load_pem_private_key(pathlib.Path(a.key).read_bytes(), None)
        env = {"payloadType": pt, "payload": base64.b64encode(payload).decode(),
               "signatures": [{"keyid": "demo-ed25519", "sig": base64.b64encode(key.sign(pae(pt, payload))).decode()}]}
        (d / "pack.intoto.dsse.json").write_text(json.dumps(env, indent=2) + "\n")
        print(f"SIGNED  {d}/pack.intoto.dsse.json  (in-toto Statement v1, DSSE envelope)")
        return 0

    env = json.loads((d / "pack.intoto.dsse.json").read_text())
    payload = base64.b64decode(env["payload"])
    pub = serialization.load_pem_public_key(pathlib.Path(a.pub).read_bytes())
    try:
        pub.verify(base64.b64decode(env["signatures"][0]["sig"]), pae(env["payloadType"], payload))
    except Exception:
        print("VERIFY  signature INVALID")
        return 1
    st = json.loads(payload)
    # the files on disk must still match what was signed
    current = statement(d)
    if current["subject"] != st["subject"] or current["predicate"] != st["predicate"]:
        print("VERIFY  signature valid, but files on disk differ from what was signed")
        return 1
    print("VERIFY  signature valid; pack and manifest match what was signed")
    print(f"        signed chain head {st['predicate']['integrity']['hooklog_chain_head']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

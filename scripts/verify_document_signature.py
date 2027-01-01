#!/usr/bin/env python3
"""Check the signature of a downloaded AthenOp document without trusting the AthenOp server.

    python scripts/verify_document_signature.py receipt.json document.pdf

`receipt.json` comes from GET /api/documents/<id>/signature (the app's result screen offers
"Signature receipt"). The script recomputes the SHA-256 of the file, rebuilds the signed fields and
verifies the Ed25519 signature with the public key in the receipt. Needs the `cryptography`
package (pip install cryptography). Exit code 0: the signature is valid and the file is the signed
file; 1: not valid; 2: the files could not be read.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

FORMAT = "athenop-document-signature/1"


def canonical_payload(document: dict) -> bytes:
    """The same bytes as backend/apps/documents/signing.py (checked by the test suite)."""
    signed_at = datetime.fromisoformat(document["signed_at"]).astimezone(UTC).isoformat()
    payload = {
        "algorithm": "Ed25519",
        "document_id": str(document["id"]).lower(),
        "sha256": str(document["sha256"]).lower(),
        "patient_id": str(document["patient_id"]).lower(),
        "source": str(document["source"]),
        "issuer_organisation_id": str(document.get("issuer_organisation_id") or ""),
        "issuer_id": str(document["issuer_id"]).lower(),
        "signed_at": signed_at,
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Verify an AthenOp document signature offline.")
    parser.add_argument("receipt", type=Path, help="the receipt .json from the app or the API")
    parser.add_argument("document", type=Path, help="the downloaded document")
    args = parser.parse_args(argv)
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError:
        print("This check needs the cryptography package: pip install cryptography")
        return 2
    try:
        receipt = json.loads(args.receipt.read_text(encoding="utf-8"))
        content = args.document.read_bytes()
    except (OSError, ValueError, KeyError) as exc:
        print(f"Cannot read the files: {exc}")
        return 2
    if receipt.get("format") != FORMAT:
        print(f"{args.receipt} is not an AthenOp document-signature receipt")
        return 2
    problems = []
    digest = hashlib.sha256(content).hexdigest()
    if digest != receipt["document"]["sha256"].lower():
        problems.append(f"the file's SHA-256 is {digest}, the signed checksum is {receipt['document']['sha256']}")
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(receipt["public_key"], validate=True)).verify(
            base64.b64decode(receipt["signature"], validate=True), canonical_payload(receipt["document"])
        )
    except (InvalidSignature, ValueError, TypeError, KeyError):
        problems.append("the signature does not verify with the public key in the receipt")
    document = receipt["document"]
    print(f"Document {document['id']} signed by {receipt.get('signer') or '?'} at {document.get('signed_at')}")
    print(f"Key {receipt.get('key_fingerprint')} · SHA-256 {digest}")
    if problems:
        print("RESULT: NOT VALID")
        for problem in problems:
            print("  -", problem)
        return 1
    print("RESULT: valid. The file is exactly what was stored, under the account named above.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Check an AthenOp audit-chain export without trusting the AthenOp server.

    python scripts/verify_audit_export.py athenop-audit-chain-20270102-120000.json
    python scripts/verify_audit_export.py export.json --expect-head 3f9a...c21

The export comes from the app (Clinic events > Export chain) or from GET /api/audit-chain/export.
This script recomputes every hash with the same rule the server uses, so a chain that was cut,
reordered or edited after the export is reported. With --expect-head the chain must also end at
the hash that was saved earlier (shown on the Clinic events screen of an earlier export).

Only the Python standard library is needed. Exit code 0: intact, 1: broken or not ending at the
expected head, 2: the file is not an export.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

FORMAT = "athenop-audit-chain/1"


def event_digest(e: dict) -> str:
    """The same canonical JSON as backend/apps/audit/chain.py (checked by the test suite)."""
    payload = {
        "actor": e.get("actor_id", ""),
        "at": e["occurred_at"],
        "detail": e.get("detail", ""),
        "ip": e.get("client_ip", ""),
        "org": e.get("organisation_id", ""),
        "outcome": e.get("outcome", ""),
        "patient": e.get("patient_id", ""),
        "reason": e.get("reason", ""),
        "target": e.get("target_ref", ""),
        "label": e.get("target_label", ""),
        "type": e.get("event_type", ""),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def chain_hash(seq: int, prev_hash: str, event_hash: str) -> str:
    return hashlib.sha256(f"{seq}|{prev_hash}|{event_hash}".encode()).hexdigest()


def verify(data: dict, expect_head: str | None) -> tuple[bool, list[str]]:
    problems = []
    events = data.get("events")
    if data.get("format") != FORMAT or not isinstance(events, list):
        return False, [f"not an AthenOp audit-chain export (expected format {FORMAT})"]
    prev_hash = ""
    for number, e in enumerate(events, start=1):
        if e.get("seq") != number:
            problems.append(f"event {number}: seq is {e.get('seq')}: an event is missing or was reordered")
        if e.get("prev_hash", "") != prev_hash:
            problems.append(f"event {number}: does not link to the hash of event {number - 1}")
        if e.get("scope") == "own" and e.get("event_hash") != event_digest(e):
            problems.append(f"event {number}: its fields were changed after it was written")
        if e.get("hash") != chain_hash(e.get("seq", 0), e.get("prev_hash", ""), e.get("event_hash", "")):
            problems.append(f"event {number}: the chain hash does not match its own content")
        prev_hash = e.get("hash", "")
    head = events[-1]["hash"] if events else ""
    if data.get("head") != head:
        problems.append("the head in the file is not the hash of the last event")
    if expect_head and head != expect_head:
        problems.append(f"the chain ends at {head[:16]}..., expected {expect_head[:16]}... (saved earlier)")
    return not problems, problems


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Verify an AthenOp audit-chain export offline.")
    parser.add_argument("export", type=Path, help="the exported .json file")
    parser.add_argument("--expect-head", help="the chain head (hash) you saved earlier")
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.export.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"Cannot read {args.export}: {exc}")
        return 2
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        print(f"{args.export} is not an AthenOp audit-chain export")
        return 2
    ok, problems = verify(data, args.expect_head)
    own = sum(1 for e in data["events"] if e.get("scope") == "own")
    print(f"{args.export.name}: {len(data['events'])} events ({own} of your organisation), head {data.get('head', '')}")
    if ok:
        print("RESULT: the chain is intact." + (" It ends at the head you saved." if args.expect_head else ""))
        return 0
    print("RESULT: BROKEN")
    for problem in problems:
        print("  -", problem)
    return 1


if __name__ == "__main__":
    sys.exit(main())

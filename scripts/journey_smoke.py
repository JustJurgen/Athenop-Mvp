"""Live smoke test of the whole journey against a running backend (not the pytest suite).

    python scripts/journey_smoke.py http://127.0.0.1:8000

Expects `seed_demo --reset` to have run. Prints one line per check and exits 1 on any BAD.
"""

import asyncio
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from athenop_shared.client import ApiClient
from athenop_shared.enums import Decision, Purpose
from athenop_shared.rules import ApiError

PASSWORD = "AthenOp-Demo-2026!"
failures = []


def check(label, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + label + (f" -> {detail}" if detail else ""))
    if not ok:
        failures.append(label)


async def expect_error(coro, status, label):
    try:
        await coro
        check(label, False, "no error raised")
    except ApiError as e:
        check(label, e.status == status, f"{e.status} {e.code}")


async def main(base):
    anon = ApiClient(base)
    h = await anon.health()
    check("health", h["status"] == "ok", h["status"])
    cfg = await anon.config()
    check("public config", cfg.demo_mode and "patient@demo.test" in cfg.demo_accounts)
    await expect_error(anon.list_documents(), 401, "T15 anonymous list_documents -> 401")
    await expect_error(anon.list_access_requests(), 401, "T15 anonymous access-requests -> 401")
    await expect_error(anon.list_audit_events(), 401, "T15 anonymous audit-events -> 401")
    await expect_error(anon.verify("x" * 48), 401, "T15 anonymous verify -> 401")
    # Unknown account, so this check never counts against a demo role.
    await expect_error(anon.login("nobody@demo.test", "wrong"), 401, "wrong password -> 401 (generic)")

    pat = ApiClient(base)
    me = await pat.login("patient@demo.test", PASSWORD)
    check("T01 patient signs in", me.is_patient and me.full_name == "Alex Example")
    docs = await pat.list_documents()
    check(
        "patient sees own documents",
        {d.source for d in docs} == {"PROVIDER_ISSUED", "PATIENT_UPLOADED"},
        [d.source for d in docs],
    )
    clin = ApiClient(base)
    cme = await clin.login("clinician@demo.test", PASSWORD)
    check("T02 clinician signs in", not cme.is_patient and cme.has_role("CLINICIAN"))
    patients = await clin.list_patients()
    check(
        "clinician sees linked patients only",
        [p.display_name for p in patients] == ["Alex Example"],
        [p.display_name for p in patients],
    )
    p = patients[0]
    check("clinician document list is empty (no browse-all)", await clin.list_documents() == [])
    await expect_error(clin.download_document(f"/api/documents/{docs[0].id}/content"), 404, "ungranted content -> 404")

    kim = ApiClient(base)
    await kim.login("kim@demo.test", PASSWORD)
    await expect_error(kim.get_patient(str(p.id)), 404, "T03 wrong clinic get_patient -> 404")
    exp = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
    await expect_error(
        kim.create_access_request(
            patient_id=str(p.id), document_id=str(docs[0].id), purpose="TREATMENT", requested_expiry=exp
        ),
        403,
        "T03 wrong clinic create_request -> 403",
    )

    req = await clin.create_access_request(
        patient_id=str(p.id), document_id=str(docs[0].id), purpose=str(Purpose.TREATMENT), requested_expiry=exp
    )
    check("T04 one request created", req.status == "PENDING" and req.document.id == docs[0].id)
    await expect_error(
        clin.create_access_request(
            patient_id=str(p.id),
            document_id=str(docs[0].id),
            purpose="TREATMENT",
            requested_expiry="2020-01-01T00:00:00Z",
        ),
        400,
        "T04 past expiry -> 400",
    )
    await expect_error(
        clin.create_access_request(
            patient_id=str(p.id), document_id=str(docs[0].id), purpose="BOGUS", requested_expiry=exp
        ),
        400,
        "T04 bogus purpose -> 400",
    )

    inbox = await pat.list_access_requests("PENDING")
    check("patient inbox shows the request", [r.id for r in inbox] == [req.id])
    await expect_error(clin.decide(req.id, Decision.APPROVE), 404, "clinician cannot decide -> 404")
    jo = ApiClient(base)
    await jo.login("jo@demo.test", PASSWORD)
    await expect_error(jo.decide(req.id, Decision.APPROVE), 404, "other patient cannot decide -> 404")

    dec = await pat.decide(req.id, Decision.APPROVE)
    g = dec.grant
    check(
        "T06 approve -> APPROVED + one grant",
        dec.request.status == "APPROVED" and g is not None and g.status == "ACTIVE",
    )
    await expect_error(pat.decide(req.id, Decision.DECLINE), 409, "T17 decide twice -> 409")

    ch = await pat.create_challenge(g.id)
    check(
        "challenge token ~43 chars, 5 min ttl",
        len(ch.token) >= 40 and 290 <= (ch.expires_at - datetime.now(timezone.utc)).total_seconds() <= 300,
    )
    v = await kim.verify(ch.token)
    check(
        "T19 wrong clinician -> DENIED", v.result == "DENIED" and v.reason == "WRONG_CLINICIAN" and v.document is None
    )
    v = await clin.verify(ch.token)
    check(
        "J7 right clinician -> VERIFIED with one item",
        v.result == "VERIFIED" and v.document and v.document.id == docs[0].id,
        v.reason,
    )
    content, hdrs = await clin.download_document(v.content_url)
    check("content delivered with sha256 header", len(content) > 500 and len(hdrs["sha256"]) == 64)
    v = await clin.verify(ch.token)
    check("T09 replay -> DENIED ALREADY_USED", v.result == "DENIED" and v.reason == "CHALLENGE_ALREADY_USED")
    v = await clin.verify("x" * 48)
    check("unknown token -> DENIED NOT_FOUND", v.result == "DENIED" and v.reason == "CHALLENGE_NOT_FOUND")

    rv = await pat.revoke_consent(g.id)
    check("T10 revoke -> REVOKED", rv.status == "REVOKED" and rv.revoked_at is not None)
    rv2 = await pat.revoke_consent(g.id)
    check("revoke twice is harmless", rv2.status == "REVOKED")
    await expect_error(pat.create_challenge(g.id), 409, "challenge on revoked grant -> 409")
    await expect_error(
        clin.download_document(f"/api/documents/{docs[0].id}/content"), 404, "content after revoke -> 404"
    )

    ev = await pat.list_audit_events()
    types = [e.event_type for e in ev]
    check(
        "T13 audit records request, approval, verification, denial, revoke",
        all(
            t in types
            for t in [
                "ACCESS_REQUESTED",
                "ACCESS_APPROVED",
                "VERIFICATION_VERIFIED",
                "VERIFICATION_DENIED",
                "CONSENT_REVOKED",
            ]
        ),
        types,
    )
    adm = ApiClient(base)
    await adm.login("admin@demo.test", PASSWORD)
    aev = await adm.list_audit_events()
    check("clinic admin sees clinic events", len(aev) > 0 and all(e.actor != "You" for e in aev))
    await expect_error(clin.list_audit_events(), 403, "clinician audit -> 403")

    # Proof that can be checked without trusting the server (see the website's Security page)
    report = await adm.audit_chain()
    check(
        "audit chain intact, recomputed by the server",
        report.ok and report.events > 0 and report.own_events > 0,
        f"{report.events} events, head {report.head[:12]}",
    )
    data, headers = await adm.audit_chain_export()
    check(
        "chain export is a named JSON file", headers["filename"].startswith("athenop-audit-chain-"), headers["filename"]
    )
    folder = Path(tempfile.mkdtemp())
    export_file = folder / headers["filename"]
    export_file.write_bytes(data)
    result = subprocess.run(
        [sys.executable, "scripts/verify_audit_export.py", str(export_file), "--expect-head", report.head],
        capture_output=True,
        text=True,
        check=False,
    )
    check(
        "offline: the exported chain verifies against the head",
        result.returncode == 0,
        result.stdout.strip().splitlines()[-1],
    )
    receipt = await pat.document_signature(str(docs[0].id))
    content, _headers = await pat.download_document(f"/api/documents/{docs[0].id}/content")
    receipt_file, document_file = folder / "receipt.json", folder / "document.pdf"
    receipt_file.write_text(json.dumps(receipt), encoding="utf-8")
    document_file.write_bytes(content)
    result = subprocess.run(
        [sys.executable, "scripts/verify_document_signature.py", str(receipt_file), str(document_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    check(
        "offline: the document's signature verifies with the receipt",
        result.returncode == 0,
        result.stdout.strip().splitlines()[-1],
    )
    check(
        "download headers carry the signature",
        _headers["signature"] == receipt["signature"] and _headers["signature_status"] == "valid",
    )

    await pat.logout()
    check("logout clears token", not pat.is_signed_in)
    await expect_error(pat.me(), 401, "token invalid after logout -> 401")

    # Sign-in throttle. The probe uses a throwaway address on purpose: it must never pause a
    # demo role for the presenter who runs this script before a demo.
    probe = "throttle-probe@demo.test"
    last = None
    for _ in range(9):
        try:
            await anon.login(probe, "nope")
        except ApiError as e:
            last = e
    check("login throttle after repeated failures", last is not None and last.status == 429, last.code if last else "")
    await expect_error(anon.login(probe, PASSWORD), 429, "locked address stays refused while the window is open")
    fresh = ApiClient(base)
    me = await fresh.login("patient@demo.test", PASSWORD)
    check("the probe left the demo roles usable", me.is_patient)
    await fresh.aclose()

    await asyncio.gather(*[c.aclose() for c in (anon, pat, clin, kim, jo, adm)])
    print(
        "\nNote: the probe added 9 failed sign-ins for your address (ceiling: 60 per 15 minutes)."
        " `./start.sh --reset` clears them."
    )
    print(f"{len(failures)} failure(s)" if failures else "ALL CHECKS PASSED")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000")))

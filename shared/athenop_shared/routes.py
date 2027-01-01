"""URL paths of the JSON API. One definition for both sides."""

BASE = "/api"

HEALTH = "/health/"
CONFIG = f"{BASE}/config"

LOGIN = f"{BASE}/auth/login"
LOGOUT = f"{BASE}/auth/logout"
ME = f"{BASE}/me"

PATIENTS = f"{BASE}/patients"
PATIENT = f"{BASE}/patients/{{id}}"

DOCUMENTS = f"{BASE}/documents"
DOCUMENT = f"{BASE}/documents/{{id}}"
DOCUMENT_CONTENT = f"{BASE}/documents/{{id}}/content"
DOCUMENT_SIGNATURE = f"{BASE}/documents/{{id}}/signature"

ACCESS_REQUESTS = f"{BASE}/access-requests"
ACCESS_REQUEST = f"{BASE}/access-requests/{{id}}"
DECISION = f"{BASE}/access-requests/{{id}}/decision"

CONSENTS = f"{BASE}/consents"
REVOKE = f"{BASE}/consents/{{id}}/revoke"

CHALLENGES = f"{BASE}/verification-challenges"
VERIFY = f"{BASE}/verify"
DECODE_QR = f"{BASE}/verification-challenges/decode"

AUDIT_EVENTS = f"{BASE}/audit-events"
AUDIT_CHAIN = f"{BASE}/audit-chain"

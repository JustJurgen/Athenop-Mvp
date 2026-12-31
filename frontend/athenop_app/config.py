"""App configuration. Everything the packaged app needs comes from here.

ATHENOP_API_URL   backend base URL (default: the local one-command demo)
ATHENOP_DEMO_PASSWORD  password prefilled by the demo quick-login buttons
"""

import os

PRODUCT_NAME = "AthenOp"
API_URL = os.environ.get("ATHENOP_API_URL", "http://127.0.0.1:8000").rstrip("/")
DEMO_PASSWORD = os.environ.get("ATHENOP_DEMO_PASSWORD", "AthenOp-Demo-2026!")
REQUEST_TIMEOUT = float(os.environ.get("ATHENOP_REQUEST_TIMEOUT", "10"))

# Brand palette (from the User Flow Master): teal, deep navy, paper, muted slate.
TEAL = "#096D68"
TEAL_DARK = "#0B4F4C"
TEAL_LIGHT = "#E6F2F0"
NAVY = "#102E39"
INK = "#172E39"
MUTED = "#536773"
PAPER = "#F3F7F7"
WHITE = "#FFFFFF"
LINE = "#DCE6E6"
GREEN = "#13796E"
GREEN_LIGHT = "#E3F2EE"
RED = "#B3261E"
RED_LIGHT = "#FBE9E7"
AMBER = "#B77A22"
AMBER_LIGHT = "#FFF4E0"
ORANGE = "#D97A1F"  # self-reported / patient-uploaded label

PURPOSE_LABELS = {
    "TREATMENT": "Treatment",
    "CARE_COORDINATION": "Care coordination",
    "PATIENT_REQUEST": "At the patient's request",
}
DOC_TYPE_LABELS = {
    "MEDICATION_LIST": "Medication list",
    "VACCINATION_RECORD": "Vaccination record",
    "ALLERGY_STATEMENT": "Allergy statement",
    "DISCHARGE_SUMMARY": "Discharge summary",
    "OTHER": "Document",
}
ROLE_LABELS = {"CLINICIAN": "Clinician", "CLINIC_ADMIN": "Clinic admin"}

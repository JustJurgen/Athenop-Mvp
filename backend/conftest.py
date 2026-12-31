"""Shared fixtures for the Django test suite. All data is fictional (blueprint §10.3)."""

from datetime import timedelta

import pytest
from apps.accounts.models import User
from apps.documents.models import Document, new_storage_key, storage_path_for
from apps.organisations.models import Membership, Organisation
from apps.patients.models import PatientLink, PatientProfile
from athenop_shared.enums import DocType, DocumentSource, MembershipRole
from django.utils import timezone

PASSWORD = "Fictional-Pass-2026!"


def _user(email: str, name: str) -> User:
    return User.objects.create_user(email, PASSWORD, full_name=name)


def _patient(user: User, ref: str, name: str) -> PatientProfile:
    return PatientProfile.objects.create(user=user, patient_ref=ref, display_name=name)


@pytest.fixture
def clinic_a(db):
    return Organisation.objects.create(name="Example Clinic (fictional)", status="ACTIVE")


@pytest.fixture
def clinic_b(db):
    return Organisation.objects.create(name="North Practice (fictional)", status="ACTIVE")


@pytest.fixture
def patient_user(db):
    return _user("patient@demo.test", "Alex Example")


@pytest.fixture
def patient(patient_user):
    profile = _patient(patient_user, "PAT-T-0001", "Alex Example")
    return profile


@pytest.fixture
def other_patient_user(db):
    return _user("jo@demo.test", "Jo Example")


@pytest.fixture
def other_patient(other_patient_user):
    return _patient(other_patient_user, "PAT-T-0002", "Jo Example")


@pytest.fixture
def clinician(db, clinic_a, patient):
    user = _user("clinician@demo.test", "Dr. Sam Example")
    Membership.objects.create(user=user, organisation=clinic_a, role=str(MembershipRole.CLINICIAN))
    PatientLink.objects.create(organisation=clinic_a, patient=patient, clinic_patient_ref="AC-1")
    return user


@pytest.fixture
def clinic_admin(db, clinic_a, patient):
    user = _user("admin@demo.test", "Robin Example")
    Membership.objects.create(user=user, organisation=clinic_a, role=str(MembershipRole.CLINIC_ADMIN))
    return user


@pytest.fixture
def other_clinician(db, clinic_b, other_patient):
    user = _user("kim@demo.test", "Dr. Kim Example")
    Membership.objects.create(user=user, organisation=clinic_b, role=str(MembershipRole.CLINICIAN))
    PatientLink.objects.create(organisation=clinic_b, patient=other_patient, clinic_patient_ref="NP-2")
    return user


def make_document(
    patient, issuer, *, title="Medication list (fictional)", organisation=None, content=b"%PDF-1.4 fictional"
) -> Document:
    key = new_storage_key()
    path = storage_path_for(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    import hashlib

    return Document.objects.create(
        patient=patient,
        issuer=issuer,
        issuer_organisation=organisation,
        source=str(DocumentSource.PROVIDER_ISSUED if organisation else DocumentSource.PATIENT_UPLOADED),
        title=title,
        doc_type=str(DocType.MEDICATION_LIST),
        storage_key=key,
        sha256=hashlib.sha256(content).hexdigest(),
        size_bytes=len(content),
        mime_type="application/pdf",
    )


@pytest.fixture
def document(patient, clinician, clinic_a):
    return make_document(patient, clinician, organisation=clinic_a)


def future(days: int = 7) -> str:
    return (timezone.now() + timedelta(days=days)).isoformat()


def api(client, user):
    from knox.models import AuthToken

    _, token = AuthToken.objects.create(user=user, expiry=timedelta(hours=8))
    client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
    return client

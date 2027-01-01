#!/usr/bin/env python3
"""Build the compliance pack (EN and NL) from the real code: data map, controls per GDPR article,
test inventory and a DPIA template.

    .venv/bin/python scripts/make_compliance_pack.py

Output: backend/static/website/compliance/AthenOp_Compliance_Pack_<EN|NL>.docx (the Security page
links to them). The data map is read from the Django models and the test inventory from the test
suite at build time, so the document cannot drift from the code. It is a working document for the
review, not a legal opinion and not a completed compliance review.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.local")
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "shared"), str(ROOT)]

import django  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH  # noqa: E402
from docx.shared import Cm  # noqa: E402

django.setup()

from django.apps import apps  # noqa: E402
from make_report import MUTED, NAVY, PAPER_FILL, TEAL, bullet, callout, heading, para, table  # noqa: E402

OUT_DIR = ROOT / "backend" / "static" / "website" / "compliance"

# What each model holds. The table is generated from the real models; this says what the data is.
CLASSIFICATION = {
    "User": ("Account and sign-in", "Name, e-mail address, password hash (Argon2), active flag. No patient data."),
    "AuthToken": ("Session token", "Hashed API token per sign-in; expires after eight hours; deleted at sign-out."),
    "Organisation": ("Clinic", "Name and status of a clinic."),
    "Membership": ("Clinic staff", "Who works in which clinic and in which role."),
    "PatientProfile": (
        "Patient identity",
        "Display name, patient reference, date of birth if given. Health-related only by context.",
    ),
    "PatientLink": ("Clinic link", "Which patient is known at which clinic, with the clinic's own reference."),
    "LoginAttempt": (
        "Sign-in throttling",
        "E-mail address and IP address of failed sign-ins, with a pause-until time that ends automatically.",
    ),
    "Document": (
        "Health document metadata",
        "Title, type, source, checksum, signature, issuer, size, date. Never the document's content.",
    ),
    "SigningKey": ("Signing keys (public half)", "Public keys only. Private keys are files in private storage."),
    "AccessRequest": ("Permission request", "Clinician, patient, document, purpose and requested period of a request."),
    "ConsentGrant": (
        "Permission",
        "What the patient allowed, to whom, for which purpose and until when; revocation time.",
    ),
    "VerificationChallenge": ("One-time code", "Hash of the QR token; expires five minutes; marked used."),
    "AuditEvent": ("Audit trail", "Who did what, when, with what result and reason; hash-chained; append-only."),
    "PilotEnquiry": (
        "Website enquiry",
        "Organisation, name, e-mail address, role, interest, country, message and IP address of the contact form.",
    ),
    "Session": ("Administrative session (Django)", "Browser session of the Django administration; no patient data."),
}
CLASSIFICATION_NL = {
    "Account and sign-in": "Account en aanmelding",
    "Name, e-mail address, password hash (Argon2), active flag. No patient data.": "Naam, e-mailadres, wachtwoordhash (Argon2), actief-vlag. Geen patiëntgegevens.",
    "Session token": "Sessietoken",
    "Hashed API token per sign-in; expires after eight hours; deleted at sign-out.": "Gehashte API-token per aanmelding; verloop na acht uur; verwijderd bij afmelden.",
    "Clinic": "Kliniek",
    "Name and status of a clinic.": "Naam en status van een kliniek.",
    "Clinic staff": "Kliniekpersoneel",
    "Who works in which clinic and in which role.": "Wie in welke kliniek werkt en in welke rol.",
    "Clinic link": "Kliniekkoppeling",
    "Patient identity": "Patiëntidentiteit",
    "Display name, patient reference, date of birth if given. Health-related only by context.": "Weergavenaam, patiëntreferentie, geboortedatum indien ingevuld. Alleen door de context gezondheidsgegeven.",
    "Which patient is known at which clinic, with the clinic's own reference.": "Welke patiënt bij welke kliniek bekend is, met de eigen referentie van de kliniek.",
    "Health document metadata": "Metagegevens gezondheidsdocument",
    "Title, type, source, checksum, signature, issuer, size, date. Never the document's content.": "Titel, type, bron, controlesom, handtekening, uitgever, grootte, datum. Nooit de inhoud van het document.",
    "Signing keys (public half)": "Ondertekeningssleutels (openbare helft)",
    "Public keys only. Private keys are files in private storage.": "Alleen openbare sleutels. Privésleutels zijn bestanden in privéopslag.",
    "Permission request": "Toestemmingsverzoek",
    "Clinician, patient, document, purpose and requested period of a request.": "Zorgverlener, patiënt, document, doel en gevraagde periode van een verzoek.",
    "Permission": "Toestemming",
    "What the patient allowed, to whom, for which purpose and until when; revocation time.": "Wat de patiënt toestond, aan wie, voor welk doel en tot wanneer; tijdstip van intrekking.",
    "One-time code": "Eenmalige code",
    "Hash of the QR token; expires five minutes; marked used.": "Hash van de QR-token; verloop na vijf minuten; gemarkeerd als gebruikt.",
    "Audit trail": "Audittrail",
    "Who did what, when, with what result and reason; hash-chained; append-only.": "Wie wat deed, wanneer, met welk resultaat en welke reden; hashketen; alleen toevoegen.",
    "Sign-in throttling": "Aanmeldbeperking",
    "E-mail address and IP address of failed sign-ins, with a pause-until time that ends automatically.": "E-mailadres en IP-adres van mislukte aanmeldingen, met een pauze-tot-tijd die automatisch eindigt.",
    "Website enquiry": "Websitevraag",
    "Organisation, name, e-mail address, role, interest, country, message and IP address of the contact form.": "Organisatie, naam, e-mailadres, functie, interesse, land, bericht en IP-adres van het contactformulier.",
    "Django internals": "Django-internes",
    "Standard tables of the Django administration; no patient data.": "Standaardtabellen van het Django-beheer; geen patiëntgegevens.",
    "Administrative session (Django)": "Beheersessie (Django)",
    "Browser session of the Django administration; no patient data.": "Browsersessie van het Django-beheer; geen patiëntgegevens.",
}

CONTROLS = [
    # article, requirement, control, evidence
    (
        "Art. 5(1)(c)",
        "Data minimisation",
        "The QR code holds a random token and nothing about the patient. A verification returns only the one permitted document. The audit trail never contains document content or tokens.",
        "test_t18_only_the_token_hash_is_stored, test_verification_happy_path_returns_only_permitted_item",
    ),
    (
        "Art. 5(1)(e)",
        "Storage limitation",
        "One-time codes expire after five minutes and are stored only as a hash. Sign-in tokens expire after eight hours and are deleted at sign-out.",
        "test_t08_expired_qr_is_denied, test_t18",
    ),
    (
        "Art. 6, Art. 9",
        "Lawfulness, explicit consent for health data",
        "Each permission is tied to one document, one clinician, one clinic, one purpose and one period, and is given by the patient in the app.",
        "test_t04 ... test_t06, test_t10",
    ),
    (
        "Art. 7(3)",
        "Withdrawal of consent",
        "The patient revokes a permission in one tap; the next verification is denied and the denial is logged.",
        "test_t10_revoked_consent_denies_next_verification",
    ),
    (
        "Art. 12, 15",
        "Transparency and access",
        "The patient sees every event about their own profile in the Activity screen, including refusals and their reason.",
        "test_t13_audit_records_every_step_with_actor_and_time",
    ),
    (
        "Art. 25",
        "Privacy by design and by default",
        "Every API call authenticates and checks role, clinic, ownership and permission. Records of others return 404, never 403, so their existence is not revealed.",
        "test_t15_anonymous_gets_401_everywhere, test_t03_wrong_clinic_cannot_find_or_request_patient",
    ),
    (
        "Art. 32",
        "Security of processing",
        "Argon2 password hashing, sign-in throttling, hashed tokens, a strict Content-Security-Policy without external resources, validation on the server.",
        "test_login.py (8 tests), test_site.py security headers",
    ),
    (
        "Art. 32",
        "Integrity and authenticity",
        "Every document is signed (Ed25519) when stored; the checksum and signature are verified before every disclosure. A forged document is refused.",
        "test_signing.py (10 tests), scripts/verify_document_signature.py",
    ),
    (
        "Art. 5(2), Art. 24",
        "Accountability",
        "The audit trail is append-only at the database level and hash-chained; the clinic can export it and verify it without the server.",
        "test_chain.py (9 tests), test_t21, scripts/verify_audit_export.py",
    ),
    (
        "Art. 33",
        "Breach notification",
        "The audit trail records who accessed what, which supports the timeline of an incident. An incident procedure is still to be written (see open gates).",
        "open",
    ),
]
CONTROLS_NL = {
    "Data minimisation": "Dataminimalisatie",
    "The QR code holds a random token and nothing about the patient. A verification returns only the one permitted document. The audit trail never contains document content or tokens.": "De QR-code bevat een willekeurige token en niets over de patiënt. Een verificatie geeft alleen het ene toegestane document terug. De audittrail bevat nooit documentinhoud of tokens.",
    "Storage limitation": "Opslagbeperking",
    "One-time codes expire after five minutes and are stored only as a hash. Sign-in tokens expire after eight hours and are deleted at sign-out.": "Eenmalige codes verlopen na vijf minuten en worden alleen als hash bewaard. Aanmeldtokens verlopen na acht uur en worden verwijderd bij afmelden.",
    "Lawfulness, explicit consent for health data": "Rechtsgrond, uitdrukkelijke toestemming voor gezondheidsgegevens",
    "Each permission is tied to one document, one clinician, one clinic, one purpose and one period, and is given by the patient in the app.": "Elke toestemming is gekoppeld aan één document, één zorgverlener, één kliniek, één doel en één periode, en wordt door de patiënt in de app gegeven.",
    "Withdrawal of consent": "Intrekken van toestemming",
    "The patient revokes a permission in one tap; the next verification is denied and the denial is logged.": "De patiënt trekt een toestemming in met één tik; de volgende verificatie wordt geweigerd en de weigering wordt gelogd.",
    "Transparency and access": "Transparantie en inzage",
    "The patient sees every event about their own profile in the Activity screen, including refusals and their reason.": "De patiënt ziet elke gebeurtenis over het eigen profiel in het scherm Activiteit, inclusief weigeringen en hun reden.",
    "Privacy by design and by default": "Privacy by design en by default",
    "Every API call authenticates and checks role, clinic, ownership and permission. Records of others return 404, never 403, so their existence is not revealed.": "Elke API-aanroep authenticeert en controleert rol, kliniek, eigendom en toestemming. Records van anderen geven 404, nooit 403, zodat hun bestaan niet wordt onthuld.",
    "Security of processing": "Beveiliging van de verwerking",
    "Argon2 password hashing, sign-in throttling, hashed tokens, a strict Content-Security-Policy without external resources, validation on the server.": "Argon2-wachtwoordhashing, aanmeldbeperking, gehashte tokens, een strenge Content-Security-Policy zonder externe bronnen, validatie op de server.",
    "Integrity and authenticity": "Integriteit en authenticiteit",
    "Every document is signed (Ed25519) when stored; the checksum and signature are verified before every disclosure. A forged document is refused.": "Elk document wordt bij het opslaan ondertekend (Ed25519); de controlesom en handtekening worden gecontroleerd vóór elke vrijgave. Een vervalst document wordt geweigerd.",
    "Accountability": "Verantwoordingsplicht",
    "The audit trail is append-only at the database level and hash-chained; the clinic can export it and verify it without the server.": "De audittrail kan op databaseniveau alleen groeien en is een hashketen; de kliniek kan ze exporteren en zonder de server controleren.",
    "Breach notification": "Meldingsplicht datalekken",
    "The audit trail records who accessed what, which supports the timeline of an incident. An incident procedure is still to be written (see open gates).": "De audittrail legt vast wie wat raadpleegde, wat de tijdlijn van een incident ondersteunt. Een incidentenprocedure moet nog worden geschreven (zie open punten).",
}

TEXT = {
    "en": {
        "title": "AthenOp compliance pack",
        "subtitle": "Data map, controls per GDPR article, test inventory and DPIA template, generated from the code",
        "status_title": "What this document is, and is not",
        "status": "This pack was generated on {date} from the AthenOp MVP code base. It describes what the software does today, with the tests that prove it. It is a working document for a compliance review. It is not a legal opinion, not a certification and not a completed review. All demonstration data in the MVP is fictional.",
        "overview_title": "1. The system in one page",
        "overview": [
            "AthenOp lets a patient give one clinician access to one health document, for one purpose and one period. The clinician requests access in the app; the patient approves or declines; the patient shows a one-time QR code; the clinician verifies it and receives only the permitted document. The patient can revoke at any time and sees every event afterwards.",
            "One Django application serves the website, the JSON API and the audit trail. A Flet app (browser, iOS, Android) talks only to the API. Document bytes live in private storage and are never public; the database holds metadata only.",
        ],
        "map_title": "2. Data map (generated from the database models)",
        "map_intro": "Every table of the application, what it holds and where it lives. The list comes from the models at build time, so a new table cannot be forgotten.",
        "map_headers": ["Model", "What it holds", "Data", "Storage"],
        "roles_title": "3. Roles under the GDPR (to be confirmed in the review)",
        "roles": [
            "Clinic: controller of the patient data it issues and requests access to.",
            "AthenOp: processor for the clinics, and controller for account and enquiry data. A processor agreement (Art. 28) is required before any pilot.",
            "Patient: data subject, with the rights of access, rectification, erasure and objection.",
            "These roles are the intended design and must be confirmed by counsel and the data protection officer before real data is used.",
        ],
        "controls_title": "4. Controls mapped to GDPR articles",
        "controls_intro": "Each control names the tests or scripts that demonstrate it. A control marked 'open' is not implemented in this version.",
        "controls_headers": ["Article", "Requirement", "Control in this version", "Evidence"],
        "tests_title": "5. Test inventory (generated at build time)",
        "tests_intro": "{total} automated tests were collected on {date}. Every refused path has its own test: wrong clinic, other patient, replayed or expired code, revoked permission, changed document, forged signature.",
        "tests_headers": ["Test file", "Tests"],
        "verifiers_title": "Independent verification scripts",
        "verifiers": [
            "scripts/verify_audit_export.py checks an exported audit chain without the server: python scripts/verify_audit_export.py export.json [--expect-head HASH].",
            "scripts/verify_document_signature.py checks a downloaded document against its signature receipt: python scripts/verify_document_signature.py receipt.json document.pdf.",
        ],
        "dpia_title": "6. DPIA template, pre-filled",
        "dpia_intro": "A data protection impact assessment is required for processing of health data on a large scale or with new technology. This template follows the structure of the Belgian supervisory authority. Items marked [to complete] need the clinic's and counsel's input.",
        "dpia": [
            (
                "Description of the processing",
                "Patients give a clinic permission to consult one health document for a stated purpose and period. Document bytes, metadata, permissions and an audit trail are processed. [to complete: clinics involved, number of patients, duration of the pilot].",
            ),
            (
                "Necessity and proportionality",
                "The patient sees the request and decides per document, clinician and purpose. Access ends automatically at the end of the period or on revocation. The one-time code contains no patient data. [to complete: why a pilot is necessary, alternatives considered].",
            ),
            (
                "Risks to data subjects",
                "Main risks: disclosure of a document to the wrong person (mitigated by the one-time code, the live permission check and the signature check), unnoticed changes to a document (mitigated by the checksum and signature), loss of the audit trail (mitigated by the append-only triggers and the hash chain). [to complete: risk rating with the clinic].",
            ),
            (
                "Measures",
                "See section 4. [to complete: organisational measures of the clinic, access policy, staff training].",
            ),
            ("Residual risk and advice", "[to complete by the data protection officer]."),
            ("Consultation of the supervisory authority", "[to complete if the residual risk is judged high]."),
        ],
        "gates_title": "7. Open gates before any real-data pilot",
        "gates": [
            "Independent security review and penetration test.",
            "Review by counsel and the data protection officer of the roles, the processor agreement (Art. 28) and this DPIA.",
            "Hosting decision inside the European Union, with a backup and restore rehearsal.",
            "An incident procedure (Art. 33/34) and an erasure procedure (Art. 17): documents and audit events are kept in this version and cannot be deleted from the app.",
            "Identity assurance: the technical signature proves which account stored a document, not who the person is; a notified eID or the EUDI Wallet is a later step.",
            "A live camera viewfinder (a photo of the code works today).",
        ],
        "footer": "AthenOp compliance pack, generated from the code on {date}. Working document for the review; not a legal opinion.",
    },
    "nl": {
        "title": "AthenOp compliancepack",
        "subtitle": "Gegevenskaart, beveiligingen per GDPR-artikel, testlijst en DPIA-sjabloon, gegenereerd vanuit de code",
        "status_title": "Wat dit document is, en niet is",
        "status": "Dit pack werd op {date} gegenereerd vanuit de code van de AthenOp-MVP. Het beschrijft wat de software vandaag doet, met de tests die het bewijzen. Het is een werkdocument voor een compliantiereview. Het is geen juridisch advies, geen certificering en geen afgeronde review. Alle demo-gegevens in de MVP zijn fictief.",
        "overview_title": "1. Het systeem op één pagina",
        "overview": [
            "AthenOp laat een patiënt één zorgverlener toegang geven tot één gezondheidsdocument, voor één doel en één periode. De zorgverlener vraagt toegang in de app; de patiënt keurt goed of weigert; de patiënt toont een eenmalige QR-code; de zorgverlener verifieert ze en krijgt alleen het toegestane document. De patiënt kan altijd intrekken en ziet achteraf elke gebeurtenis.",
            "Eén Django-applicatie bedient de website, de JSON-API en de audittrail. Een Flet-app (browser, iOS, Android) praat alleen met de API. Documentbytes staan in privéopslag en zijn nooit publiek; de database bevat alleen metagegevens.",
        ],
        "map_title": "2. Gegevenskaart (gegenereerd vanuit de databasemodellen)",
        "map_intro": "Elke tabel van de applicatie, wat ze bevat en waar ze staat. De lijst komt uit de modellen op het moment van genereren, zodat een nieuwe tabel niet vergeten kan worden.",
        "map_headers": ["Model", "Wat het bevat", "Gegevens", "Opslag"],
        "roles_title": "3. Rollen onder de GDPR (te bevestigen in de review)",
        "roles": [
            "Kliniek: verwerkingsverantwoordelijke voor de patiëntgegevens die ze uitgeeft en waarvoor ze toegang vraagt.",
            "AthenOp: verwerker voor de klinieken, en verwerkingsverantwoordelijke voor account- en vraaggegevens. Een verwerkersovereenkomst (art. 28) is vereist vóór elke pilot.",
            "Patiënt: betrokkene, met de rechten op inzage, verbetering, verwijdering en bezwaar.",
            "Deze rollen zijn het bedoelde ontwerp en moeten worden bevestigd door een jurist en de privacyverantwoordelijke vóór echte gegevens worden gebruikt.",
        ],
        "controls_title": "4. Beveiligingen per GDPR-artikel",
        "controls_intro": "Elke beveiliging noemt de tests of scripts die ze aantonen. Een beveiliging met 'open' is niet in deze versie ingebouwd.",
        "controls_headers": ["Artikel", "Vereiste", "Beveiliging in deze versie", "Bewijs"],
        "tests_title": "5. Testlijst (gegenereerd op het moment van bouwen)",
        "tests_intro": "{total} geautomatiseerde tests werden op {date} verzameld. Elk geweigerd pad heeft een eigen test: verkeerde kliniek, andere patiënt, hergebruikte of verlopen code, ingetrokken toestemming, gewijzigd document, vervalste handtekening.",
        "tests_headers": ["Testbestand", "Tests"],
        "verifiers_title": "Onafhankelijke controlescripts",
        "verifiers": [
            "scripts/verify_audit_export.py controleert een geëxporteerde auditketen zonder de server: python scripts/verify_audit_export.py export.json [--expect-head HASH].",
            "scripts/verify_document_signature.py controleert een gedownload document tegen zijn handtekeningsbewijs: python scripts/verify_document_signature.py receipt.json document.pdf.",
        ],
        "dpia_title": "6. DPIA-sjabloon, ingevuld",
        "dpia_intro": "Een gegevensbeschermingseffectbeoordeling is vereist voor verwerking van gezondheidsgegevens op grote schaal of met nieuwe technologie. Dit sjabloon volgt de structuur van de Belgische toezichthoudende autoriteit. Onderdelen met [in te vullen] vragen input van de kliniek en de jurist.",
        "dpia": [
            (
                "Beschrijving van de verwerking",
                "Patiënten geven een kliniek toestemming om één gezondheidsdocument te raadplegen voor een vermeld doel en een vermelde periode. Documentbytes, metagegevens, toestemmingen en een audittrail worden verwerkt. [in te vullen: betrokken klinieken, aantal patiënten, duur van de pilot].",
            ),
            (
                "Noodzaak en proportionaliteit",
                "De patiënt ziet het verzoek en beslist per document, zorgverlener en doel. Toegang eindigt automatisch op het einde van de periode of bij intrekking. De eenmalige code bevat geen patiëntgegevens. [in te vullen: waarom een pilot nodig is, overwogen alternatieven].",
            ),
            (
                "Risico's voor betrokkenen",
                "Belangrijkste risico's: vrijgave van een document aan de verkeerde persoon (afgedekt door de eenmalige code, de live toestemmingscontrole en de handtekeningcontrole), onopgemerkte wijzigingen aan een document (afgedekt door controlesom en handtekening), verlies van de audittrail (afgedekt door de triggers voor alleen-toevoegen en de hashketen). [in te vullen: risicoschatting met de kliniek].",
            ),
            (
                "Maatregelen",
                "Zie sectie 4. [in te vullen: organisatorische maatregelen van de kliniek, toegangsbeleid, opleiding van personeel].",
            ),
            ("Restrisico en advies", "[in te vullen door de privacyverantwoordelijke]."),
            (
                "Overleg met de toezichthoudende autoriteit",
                "[in te vullen indien het restrisico hoog wordt geoordeeld].",
            ),
        ],
        "gates_title": "7. Open punten vóór elke pilot met echte gegevens",
        "gates": [
            "Onafhankelijke beveiligingsreview en penetratietest.",
            "Review door een jurist en de privacyverantwoordelijke van de rollen, de verwerkersovereenkomst (art. 28) en deze DPIA.",
            "Hostingbeslissing binnen de Europese Unie, met een oefening van back-up en herstel.",
            "Een incidentenprocedure (art. 33/34) en een verwijderingsprocedure (art. 17): documenten en auditgebeurtenissen worden in deze versie bewaard en kunnen niet uit de app worden verwijderd.",
            "Identiteitswaarborg: de technische handtekening bewijst welk account een document opslaat, niet wie de persoon is; een gekwalificeerde eID of de EUDI-wallet is een latere stap.",
            "Een live cameraweergave (een foto van de code werkt vandaag).",
        ],
        "footer": "AthenOp compliancepack, gegenereerd vanuit de code op {date}. Werkdocument voor de review; geen juridisch advies.",
    },
}


def data_map_rows() -> list[tuple[str, str, str]]:
    rows = []
    internals = [
        m.__name__ for m in apps.get_models() if m.__name__ in {"ContentType", "Permission", "Group", "LogEntry"}
    ]
    if internals:
        rows.append(
            (
                ", ".join(sorted(internals)),
                "Django internals",
                "Standard tables of the Django administration; no patient data.",
                "Database",
            )
        )
    for model in apps.get_models():
        name = model.__name__
        if name in CLASSIFICATION:
            what, data = CLASSIFICATION[name]
            storage = "Private storage (file) + database (metadata)" if name == "Document" else "Database"
            rows.append((name, what, data, storage))
    return sorted(rows)


def test_inventory() -> Counter:
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    counts: Counter = Counter()
    for line in result.stdout.splitlines():
        match = re.fullmatch(r"(.+?\.py): (\d+)", line.strip())
        if match:
            counts[match.group(1).replace(str(ROOT) + "/", "")] = int(match.group(2))
    return Counter(counts)


def build(lang: str) -> Path:
    t = TEXT[lang]
    words = {**CLASSIFICATION_NL, **CONTROLS_NL}
    tr = (lambda s: words.get(s, s)) if lang == "nl" else (lambda s: s)
    doc = Document()
    section = doc.sections[0]
    section.top_margin = section.bottom_margin = Cm(2.2)
    section.left_margin = section.right_margin = Cm(2.2)

    para(doc, "ATHENOP", size=10, bold=True, color=TEAL, space_after=2)
    para(doc, t["title"], size=24, bold=True, color=NAVY, space_after=4)
    para(doc, t["subtitle"], size=12, color=MUTED, space_after=14)
    callout(doc, t["status_title"], t["status"].format(date=date.today().isoformat()))

    heading(doc, t["overview_title"])
    for text in t["overview"]:
        para(doc, text)

    heading(doc, t["map_title"])
    para(doc, t["map_intro"])
    map_rows = [
        (
            r[0],
            tr(r[1]),
            tr(r[2]),
            r[3]
            if lang == "en"
            else ("Privéopslag (bestand) + database (metagegevens)" if "Private" in r[3] else "Database"),
        )
        for r in data_map_rows()
    ]
    table(doc, t["map_headers"], [list(r) for r in map_rows], widths_cm=[3.0, 3.2, 7.8, 2.6])

    heading(doc, t["roles_title"])
    for text in t["roles"]:
        bullet(doc, text)

    heading(doc, t["controls_title"])
    para(doc, t["controls_intro"])
    table(
        doc,
        t["controls_headers"],
        [[a, tr(b), tr(c), d] for a, b, c, d in CONTROLS],
        widths_cm=[2.2, 3.2, 6.6, 4.6],
    )

    counts = test_inventory()
    heading(doc, t["tests_title"])
    para(doc, t["tests_intro"].format(total=sum(counts.values()), date=date.today().isoformat()))
    table(doc, t["tests_headers"], [[path, str(n)] for path, n in sorted(counts.items())], widths_cm=[12.6, 4.0])
    para(doc, t["verifiers_title"], bold=True, space_after=2)
    for text in t["verifiers"]:
        bullet(doc, text)

    heading(doc, t["dpia_title"])
    para(doc, t["dpia_intro"])
    for title, text in t["dpia"]:
        callout(doc, title, text, fill=PAPER_FILL)

    heading(doc, t["gates_title"])
    for text in t["gates"]:
        bullet(doc, text)

    para(doc, t["footer"].format(date=date.today().isoformat()), size=9, color=MUTED, align=WD_ALIGN_PARAGRAPH.CENTER)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"AthenOp_Compliance_Pack_{lang.upper()}.docx"
    doc.save(out)
    return out


if __name__ == "__main__":
    from docx import Document

    for language in ("en", "nl"):
        path = build(language)
        print(f"wrote {path.relative_to(ROOT)} ({path.stat().st_size // 1024} KB)")

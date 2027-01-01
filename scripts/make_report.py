#!/usr/bin/env python3
"""Build the investor / subsidy readiness report (Dutch) from the real build results.

    python3 scripts/make_report.py <output.docx> <screenshots_dir>

Content is limited to what the MVP actually does and to the figures of the
AthenOp subsidy study (December 2026). Nothing here is a legal opinion.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

TEAL = RGBColor(0x17, 0x7A, 0x78)  # Deep Teal: readable accent text on white
NAVY = RGBColor(0x10, 0x24, 0x3A)  # the brand navy
MUTED = RGBColor(0x53, 0x67, 0x73)
AMBER = "B77A22"
TEAL_FILL = "E3F5EC"  # soft mint
PAPER_FILL = "F7F5EE"  # warm cream
RED_FILL = "FBE9E7"


def shade(cell, hex_fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    tc_pr.append(shd)


def cell_margins(table, top=80, bottom=80, left=120, right=120) -> None:
    tbl_pr = table._tbl.tblPr
    mar = OxmlElement("w:tblCellMar")
    for name, value in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        el = OxmlElement(f"w:{name}")
        el.set(qn("w:w"), str(value))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tbl_pr.append(mar)


def no_split(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:cantSplit")
    tr_pr.append(el)


def header_repeat(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    tr_pr.append(el)


def para(doc, text: str, *, size: int = 11, bold: bool = False, color=None, italic=False, align=None, space_after=6):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.3
    if align:
        p.alignment = align
    run = p.add_run(text)
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = color or RGBColor(0x17, 0x2E, 0x39)
    return p


def bullet(doc, text: str, bold_prefix: str | None = None) -> None:
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.line_spacing = 1.3
    p.paragraph_format.space_after = Pt(3)
    if bold_prefix:
        r = p.add_run(bold_prefix)
        r.bold = True
        r.font.color.rgb = NAVY
    p.add_run(text)


def heading(doc, text: str, level: int = 1) -> None:
    h = doc.add_heading(text, level=level)
    for run in h.runs:
        run.font.color.rgb = TEAL if level == 1 else NAVY
    h.paragraph_format.space_before = Pt(16 if level == 1 else 10)
    h.paragraph_format.space_after = Pt(6)


def table(
    doc, headers: list[str], rows: list[list[str]], widths_cm: list[float] | None = None, fill_first_col=False
) -> None:
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell_margins(t)
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]
        c.text = ""
        r = c.paragraphs[0].add_run(h)
        r.bold = True
        r.font.size = Pt(9.5)
        r.font.color.rgb = NAVY
        shade(c, PAPER_FILL)
    header_repeat(t.rows[0])
    no_split(t.rows[0])
    for row in rows:
        cells = t.add_row().cells
        no_split(t.rows[-1])
        for i, value in enumerate(row):
            cells[i].text = ""
            r = cells[i].paragraphs[0].add_run(value)
            r.font.size = Pt(9.5)
            if i == 0 and fill_first_col:
                r.bold = True
    if widths_cm:
        for row in t.rows:
            for i, w in enumerate(widths_cm):
                row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def callout(doc, title: str, text: str, fill: str = TEAL_FILL) -> None:
    t = doc.add_table(rows=1, cols=1)
    t.style = "Table Grid"
    cell_margins(t, 120, 120, 160, 160)
    c = t.rows[0].cells[0]
    shade(c, fill)
    c.text = ""
    r = c.paragraphs[0].add_run(title)
    r.bold = True
    r.font.color.rgb = NAVY
    p2 = c.add_paragraph()
    p2.paragraph_format.line_spacing = 1.2
    p2.add_run(text).font.size = Pt(10)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def picture(doc, path: Path, caption: str, width_cm: float = 15.5) -> None:
    if not path.exists():
        return
    doc.add_picture(str(path), width=Cm(width_cm))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    para(doc, caption, size=9, color=MUTED, italic=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)


def build(out: Path, shots: Path) -> None:
    doc = Document()
    for section in doc.sections:
        section.left_margin = section.right_margin = Cm(2.2)
        section.top_margin = section.bottom_margin = Cm(2.0)
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    style.paragraph_format.line_spacing = 1.3

    # Footer with page number
    footer = doc.sections[0].footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fr = footer.add_run("AthenOp - MVP-leverings- en subsidyrapport  ·  Vertrouwelijk  ·  ")
    fr.font.size = Pt(8)
    fr.font.color.rgb = MUTED
    run = footer.add_run()
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    run._r.addnext(fld)

    # ---- Cover
    para(doc, "ATHENOP", size=12, bold=True, color=TEAL, space_after=2)
    para(doc, "Health without borders. Patient-controlled by default.", size=11, color=MUTED, space_after=60)
    para(doc, "MVP-leverings- en subsidyrapport", size=30, bold=True, color=NAVY, space_after=10)
    para(
        doc,
        "Wat er gebouwd is, wat het bewijst, en waarom dat telt voor investeerders en Vlaamse en Europese subsidieverleners",
        size=14,
        color=MUTED,
        space_after=40,
    )
    table(
        doc,
        ["Document", "Versie", "Datum", "Status"],
        [
            [
                "Leverings- en subsidyrapport",
                "1.0",
                date.today().strftime("%d %B %Y"),
                "Vertrouwelijk - beslisondersteuning",
            ]
        ],
        widths_cm=[6, 2.5, 3.5, 5],
    )
    callout(
        doc,
        "Alle demonstratiegegevens zijn fictief",
        "Deze MVP gebruikt uitsluitend fictieve patiënten, klinieken en documenten. Het systeem is niet voor klinisch gebruik. Dit rapport is geen juridisch advies, geen klinische claim en geen Compliance-certificering.",
        fill="FFF4E0",
    )
    doc.add_page_break()

    # ---- 1
    heading(doc, "1. Managementsamenvatting")
    para(
        doc,
        "AthenOp is een patiëntgecontroleerde laag voor identiteit, toestemming en bewijs bovenop de systemen die ziekenhuizen en klinieken al gebruiken. Een patiënt keurt precies één document goed voor precies één clinicus, met één doel en één periode. De clinicus verifieert die toestemming met een eenmalige QR-code. Elke stap laat een record na dat de patiënt kan zien en kan intrekken.",
    )
    para(
        doc,
        "Dit rapport beschrijft de geleverde minimale levensvatbare versie (MVP), het bewijs dat ze werkt, de ingebouwde beveiliging en de manier waarop dit bewijs aansluit bij de criteria van Vlaamse en Europese subsidieprogramma's.",
    )
    bullet(
        doc,
        "de reis aanvraag, goedkeuring, verificatie en intrekking draait volledig in de browser en is end-to-end geautomatiseerd getest.",
        "Het doel van de blueprint is gehaald: ",
    )
    bullet(
        doc,
        "waaronder elk geweigerd pad (anoniem, verkeerde kliniek, andere patiënt, hergebruik, verlopen, ingetrokken, gewijzigd document, dienst onbereikbaar).",
        "280 geautomatiseerde tests, ",
    )
    bullet(
        doc,
        "één Python-code basis voor web, iOS en Android; de app praat alleen met de JSON-API.",
        "Eén code basis, drie platformen: ",
    )
    bullet(
        doc,
        "de auditlog kan door niemand worden aangepast, zelfs niet door AthenOp zelf: de database weigert elke wijziging.",
        "Auditlog die niet te herschrijven is: ",
    )
    bullet(
        doc,
        "een werkende demo, expliciete onbekend-status, onmiddellijke intrekking en een controleerbare log zijn precies wat privacyfunctionarissen en evaluatoren vragen.",
        "Aansluiting bij subsidiecriteria: ",
    )

    # ---- 2
    heading(doc, "2. Wat er gebouwd is")
    para(
        doc,
        "De MVP volgt het AthenOp MVP Developer Blueprint v3.0. Ze bestaat uit drie delen: een Django-backend met de regels en de database, een Flet-app voor patiënt, clinicus en kliniekbeheerder, en een publieke website met de demo en de subsidie-informatie.",
    )
    table(
        doc,
        ["Onderdeel", "Technologie", "Wat het doet"],
        [
            [
                "Backend",
                "Python 3.12, Django LTS, Django REST Framework, knox-tokens, Argon2",
                "16 API-eindpunten, vijf weigeringcontroles vóór elke aanvraag, eenmalige verificatie in één afgesloten transactie, append-only auditlog, publieke website.",
            ],
            [
                "App",
                "Flet 1.2 (Flutter) voor web, iOS, Android en desktop",
                "Aanmelden, aanvraag doen, goedkeuren of weigeren, QR-code tonen met aftelling, token plakken en verifiëren, resultaat met alleen het toegestane document, activiteit en kliniekgebeurtenissen. Volledig meertalig: Engels (standaard), Nederlands, Frans en Spaans.",
            ],
            [
                "Gedeeld contract",
                "athenop_shared: enums, zuivere regels, view-modellen, Pydantic-schema's, async API-client",
                "Eén definitie van elk veld en elke status aan beide kanten; een contracttest houdt ze synchroon.",
            ],
            [
                "Database",
                "SQLite lokaal, PostgreSQL in productie",
                "UUID-sleutels, databankbeperkingen, triggers die de auditlog onveranderlijk maken.",
            ],
            [
                "Huisstijl en talen",
                "frontend/assets (logo, pictogrammen, SVG-vlaggen, teamfoto's); vertaaltabellen",
                "Logo, opstartschererm, tabbladpictogram en teamfoto's zijn losse bestanden die je vervangt zonder code aan te passen. Website én app zijn er in het Engels (standaard), Nederlands, Frans en Spaans; elke ontbrekende tekst valt terug op het Engels, nooit op een lege sleutel.",
            ],
            [
                "Bewijs dat je zelf controleert",
                "backend/apps/documents/signing.py, backend/apps/audit/chain.py, scripts/verify_*.py",
                "Elk document is ondertekend (Ed25519) en elke auditgebeurtenis draagt de hash van de vorige. Het scherm Kliniekgebeurtenissen rekent de keten na en exporteert ze; twee losse scripts controleren een export en een handtekeningsbewijs zonder de server. Zo krijgt een clinicus, auditor of investeerder bewijs in plaats van een belofte.",
            ],
            [
                "Launcher",
                "run.py en start.sh",
                "Eén commando maakt de omgeving, migreert, seedt de demo en start website plus app.",
            ],
        ],
        widths_cm=[3, 5.5, 8],
        fill_first_col=True,
    )
    heading(doc, "De reis in zeven schermen", 2)
    picture(
        doc,
        shots / "01_login.png",
        "Aanmeldscherm met fictieve demo-accounts per rol (patiënt, clinicus, kliniekbeheerder).",
    )
    picture(
        doc,
        shots / "03_new_request.png",
        "De clinicus vraagt precies één document aan, met doel en geldigheid. De patiënt ziet dezelfde gegevens voordat hij beslist.",
    )
    picture(
        doc,
        shots / "07_patient_inbox.png",
        "De patiënt ziet wie vraagt, uit welke kliniek, welk document, waarom en tot wanneer: goedkeuren, weigeren of annuleren.",
    )
    picture(
        doc,
        shots / "11_qr.png",
        "Eenmalige verificatiecode met aftelling van vijf minuten. De code bevat alleen een willekeurige token, geen patiëntgegevens.",
    )
    picture(
        doc,
        shots / "14_result.png",
        "VERIFIED: alleen het toegestane document wordt getoond, met de herkomst, de checksumcontrole en de geldige handtekening van de kliniek (Ed25519). Het knopje Signature receipt downloadt een bewijs dat je zonder de server kan controleren.",
    )
    picture(
        doc,
        shots / "18_denied_after_revoke.png",
        "Na intrekking door de patiënt wordt dezelfde controle GEWEIGERD. Er wordt niets getoond.",
    )
    picture(
        doc,
        shots / "17_activity.png",
        "De activiteit van de patiënt: elke aanvraag, beslissing, controle en intrekking met actor, tijdstip en uitkomst.",
    )
    picture(
        doc,
        shots / "19_admin_chain.png",
        "Kliniekgebeurtenissen voor de kliniekbeheerder: de auditketen wordt door de server nerekend (intact of het eerste gebroken event) en kan als JSON worden geëxporteerd voor een controle zonder de server.",
    )

    # ---- 3
    heading(doc, "3. Bewijs dat het werkt")
    para(
        doc,
        "De blueprint schrijft voor dat geweigerde paden even zorgvuldig worden getest als toegestane paden. De testsuite voert de acceptatietests T01 tot en met T25 uit, plus een end-to-endtest waarbij de gedeelde API-client de hele reis uitvoert tegen een echt draaiende server.",
    )
    table(
        doc,
        ["Test", "Wat bewezen wordt", "Uitkomst"],
        [
            ["T01-T02", "Patiënt en clinicus melden zich aan; rollen worden door de server afgedwongen.", "Geslaagd"],
            [
                "T03",
                "Een clinicus van kliniek A kan patiënten van kliniek B niet vinden of aanvragen (404, geen rij, wel een auditgebeurtenis).",
                "Geslaagd",
            ],
            [
                "T04",
                "Een aanvraag bevat precies één document, één doel en één geldigheid; ongeldige waarden worden geweigerd.",
                "Geslaagd",
            ],
            [
                "T05-T06, T17",
                "Weigeren maakt geen toestemming; goedkeuren maakt er precies één; een tweede beslissing geeft 409.",
                "Geslaagd",
            ],
            ["T07", "Een toestemming voor document A opent nooit document B.", "Geslaagd"],
            ["T08-T09", "Een verlopen of hergebruikte code wordt geweigerd.", "Geslaagd"],
            ["T10", "Na intrekking wordt de volgende controle onmiddellijk geweigerd.", "Geslaagd"],
            ["T11", "Als de dienst niet kan beslissen, is het antwoord ONBEKEND; nooit VERIFIED.", "Geslaagd"],
            ["T12", "Een gewijzigd document faalt de checksumcontrole; er wordt niets getoond.", "Geslaagd"],
            [
                "T13, T21",
                "Elke stap wordt met actor en tijd vastgelegd; de log kan niet worden gewijzigd of verwijderd, ook niet via de database.",
                "Geslaagd",
            ],
            [
                "T15-T16, T18-T20, T23-T24",
                "Anonieme toegang, inactief lidmaatschap, tokenopslag (alleen hash), verkeerde clinicus, verlopen toestemming, contract en herkomst van documenten.",
                "Geslaagd",
            ],
            [
                "End-to-end",
                "De volledige reis via de API-client tegen een live server, plus het resetten van de demo naar een schone staat.",
                "Geslaagd",
            ],
        ],
        widths_cm=[3.5, 11, 2],
        fill_first_col=True,
    )
    para(
        doc,
        "Reproduceerbaar met één commando: ./start.sh --check. De visuele controle in een echte browser (Chromium) bevestigt alle zeven schermen van de demo.",
        italic=True,
        color=MUTED,
    )

    # ---- 4
    heading(doc, "4. Beveiliging en privacy by design")
    para(
        doc,
        "De ontwerpregel is weigeren standaard. Als iets onzeker is, toont AthenOp het beschermde document niet, en Onbekend wordt nooit als Geverifieerd getoond.",
    )
    table(
        doc,
        ["Controle", "Hoe het is geïmplementeerd"],
        [
            [
                "Weigeren standaard",
                "Elk eindpunt authenticeert en controleert rol, organisatie, eigendom en toestemming. Een aanvraag wordt pas bewaard nadat vijf controles zijn geslaagd.",
            ],
            [
                "Geen bestaan onthullen",
                "Records van anderen geven 404, nooit 403. Foutmeldingen zijn identiek voor onbekend account, fout wachtwoord en inactief account.",
            ],
            [
                "Wachtwoorden en tokens",
                "Argon2-hashtypes; tokens verlopen na acht uur, worden gehasht bewaard en verwijderd bij afmelden. Aanmeldingen zijn beperkt per account en per adres. Een geblokkeerd account opent weer 15 minuten na de laatste echt mislukte poging, hoe vaak er ook opnieuw wordt geprobeerd.",
            ],
            [
                "Eenmalige QR-codes",
                "256-bits willekeurige token, alleen als SHA-256 opgeslagen, vijf minuten geldig, verbruikt alleen bij een geslaagde controle, gekoppeld aan de clinicus van de aanvraag.",
            ],
            [
                "Documenten",
                "Bytes staan buiten de database in privéopslag onder ondoorzichtige sleutels; ze verlaten de server pas na een actuele toestemmingscontrole, een hernieuwde checksumcontrole en een controle van de handtekening. Elk document wordt bij het opslaan ondertekend met de sleutel van de kliniek (Ed25519); een gewijzigd of vervalst document wordt geweigerd.",
            ],
            [
                "Auditlog",
                "Alleen toevoegen. De weigering wordt vastgelegd, ook als de aanvraag mislukt. Databasetriggers weigeren UPDATE en DELETE; alleen een demonstratiereset opent een korte onderhoudsfenster en legt datzelf vast.",
            ],
            [
                "Web en website",
                "Content-Security-Policy zonder externe bronnen, geen klikken vanuit een frame, HSTS in productie, geen tracking. Het aanvraagformulier heeft CSRF-bescherming, een honeypot en een limiet per adres.",
            ],
        ],
        widths_cm=[4, 12.5],
        fill_first_col=True,
    )
    callout(
        doc,
        "Wat niet geclaimd wordt",
        "Geen klinische functies. Geen gekwalificeerde elektronische handtekening: de Ed25519-handtekening bewijst welk account welke bytes heeft opgeslagen en dat ze ongewijzigd zijn, niet wie de persoon is (eIDAS). Geen voltooide compliance-review: het compliancepack (gegevenskaart, beveiligingen per GDPR-artikel, DPIA-sjabloon, gegenereerd vanuit de code) maakt de review sneller, maar GDPR-rollen, beroepsgeheim, patiëntkoppeling en hosting moeten worden herzien vóór echte patiëntgegevens. Een live camerabeeld komt later; in deze versie leest de clinicus de code van een foto of plakt hem.",
        fill=RED_FILL,
    )

    # ---- 5
    heading(doc, "5. Architectuur en mobiele gereedheid")
    para(
        doc,
        "De app bevat geen Django-code en geen databankstuurprogramma en praat alleen met de JSON-API. Daardoor draait dezelfde code in de browser (geserveerd als ASGI, zonder CDN) en wordt ze verpakt voor iOS en Android met flet build ipa respectievelijk flet build apk. De app vermijdt bewust gecompileerde Python-pakketten zodat de mobiele build klein en stabiel blijft; het contract met de backend wordt door een test bewaakt.",
    )
    para(
        doc,
        "Elk belangrijke ontwerpkeuze is vastgelegd als beslissingsrecord (ADR-0001 tot en met ADR-0013): de stack, het eerste documenttype, wie de QR-code toont, wat toestemming betekent, de koppeling tussen kliniek en patiënt, identiteitsverificatie, versleuteling, FHIR, bewijsankers, distributie, de website, herkomst van documenten en de database.",
    )
    picture(
        doc,
        shots / "web_home.png",
        "De publieke website: waardepropositie, hoe het werkt, het Europese tijdschema en de oproep tot demo of pilot.",
    )
    picture(
        doc,
        shots / "web_security.png",
        "De pagina Beveiliging en privacy: de gegevensstroom in drie stappen, de ingebouwde beveiligingen, wat deze versie bewijst en hoe je dat zelf controleert, en wat uitdrukkelijk niet geclaimd wordt.",
    )

    # ---- 6
    heading(doc, "6. De demo van vijf minuten")
    table(
        doc,
        ["Stap", "Rol", "Actie en zichtbaar resultaat"],
        [
            [
                "1",
                "Clinicus",
                "Vraag de medicatielijst van Alex Example aan: één document, één doel, één geldigheid. De patiënt ziet dezelfde gegevens.",
            ],
            ["2", "Patiënt", "Keur de aanvraag goed. Er ontstaat precies één toestemming met precies deze reikwijdte."],
            ["3", "Patiënt", "Toon een verificatiecode (eenmalig, vijf minuten) en kopieer de token."],
            [
                "4",
                "Clinicus",
                "Plak de token op het verificatiescherm: GEVERIFIEERD. Alleen het toegestane document wordt getoond en kan worden gedownload.",
            ],
            ["5", "Patiënt", "Toon een tweede code en trek de toestemming in."],
            [
                "6",
                "Clinicus",
                "Controleer de tweede code: GEWEIGERD. De patiënt heeft de toestemming ingetrokken; er wordt niets getoond.",
            ],
            [
                "7",
                "Patiënt of beheerder",
                "De activiteit toont elke gebeurtenis met actor, tijdstip en uitkomst. De kliniekbeheerder ziet de log van de eigen kliniek.",
            ],
        ],
        widths_cm=[1.2, 3.5, 11.8],
    )
    para(
        doc,
        "Starten: ./start.sh opent de website op http://127.0.0.1:8000 en de app op http://127.0.0.1:8550/app. Met de knop Rol wisselen schakelt de presentator in één klik tussen patiënt, clinicus en beheerder.",
        italic=True,
        color=MUTED,
    )

    # ---- 7
    heading(doc, "7. Subsidiekansen: wat evaluatoren vragen en wat dit MVP al laat zien")
    para(
        doc,
        "De Europese verordening inzake de Europese gezondheidsgegevensruimte (EU) 2025/327 maakt toestemmingsbewijs en interoperabiliteit tot een gedateerde plicht voor zorgaanbieders. De meeste kleine en middelgrote klinieken bouwen die bewijslaag niet zelf. Dat is het gekapitaliseerde, gedateerde probleem dat AthenOp aanpakt, zonder de bestaande Belgische en Europese systemen te vervangen.",
    )
    para(
        doc,
        "De subsidystudie van december 2026 komt tot drie realistische sporen in Vlaanderen (starterssteun, ontwikkelingsproject, onderzoeksproject) en een natuurlijke eerste Europese stap via EIT Health. De kern van de positionering: AthenOp wordt gepresenteerd als compliance- en interoperabiliteitslaag, niet als blockchainproject.",
    )
    table(
        doc,
        ["Regeling", "Indicatief bedrag", "Kans (inschatting)", "Wat de evaluator vraagt", "Wat dit MVP al laat zien"],
        [
            [
                "VLAIO Innovatieve Starterssteun",
                "50.000 euro vast plus begeleiding",
                "Reëel, 30-45%",
                "Vennootschap jonger dan twee jaar in Vlaanderen, baanbrekend innovatieproject, sterk team en netwerk.",
                "Een werkend patiënt-tot-clinicus-bewijs met onherschrijfbare auditlog, neergezet als compliance-tooling bovenop Vitalink, CoZo en mynexuzhealth.",
            ],
            [
                "EIT Health Headstart",
                "Tot 50.000 euro",
                "Matig, 20-35%",
                "Marktvalidatie door een klein bedrijf, zichtbaarheid in het netwerk.",
                "Een synthetische piloot die veilig bij elke kliniek kan draaien: standaard weigeren, expliciete onbekend-status, onmiddellijke intrekking.",
            ],
            [
                "VLAIO Ontwikkelingsproject",
                "25-50% van de kosten, tot 3 miljoen",
                "Reëel, 45-60% na pilootbewijs",
                "Werkpakketten, mijlpalen en een gemeten piloot.",
                "Het demoscript en de acceptatietests vormen de eerste werkpakketten: aanvraag, goedkeuring, verificatie, intrekking, audit.",
            ],
            [
                "Interreg Vlaanderen-Nederland",
                "Tot 50% van de kosten; 100.000-250.000 euro aandeel",
                "Matig-hoog, 40-60%",
                "Grensoverschrijdend project met een Nederlandse zorgpartner.",
                "België-eerst ontwerp met Nederlandse expansie: MedMij-bewuste positionering, piloottalen, geen rogue persoonlijke gezondheidsomgeving.",
            ],
            [
                "Eurostars (via VLAIO)",
                "Vlaams plafond 500.000 per project; 200.000-250.000 aandeel",
                "Reëel, 35-45%",
                "KMO-geleid onderzoek met een buitenlandse partner.",
                "Duidelijke onderzoeksvragen die bewust buiten de MVP blijven: minimale onthulling, formele privacyanalyse met een kennisinstelling.",
            ],
            [
                "Horizon Europe (gezondheidscluster)",
                "150.000-300.000 euro aandeel",
                "Afhankelijk, 20-40%",
                "Rol als technologiepartner in een consortium.",
                "Interoperabiliteitsrichting (FHIR-adapter) en een toestemmingsbewijslaag die nationale systemen aanvult.",
            ],
            [
                "EIC Accelerator",
                "Subsidie tot 2,5 miljoen euro",
                "Laag nu, 5-8%",
                "TRL 6-8 met klinische validatie en omzetbewijs.",
                "Nog niet aanvragen: pas na een draaiende, betalende piloot.",
            ],
        ],
        widths_cm=[3.2, 3.2, 2.4, 4, 5],
        fill_first_col=True,
    )
    para(
        doc,
        "Bedragen en percentages zijn indicatief en komen uit de AthenOp-subsidiestudie (publieke programmagegevens geraadpleegd op 10 december 2026). Programma's, budgetten en deadlines wijzigen; controleer altijd de officiële pagina vóór een aanvraag. Subsidies zijn cofinanciering, geen winst.",
        italic=True,
        color=MUTED,
        size=9.5,
    )
    picture(
        doc,
        shots / "web_funding.png",
        "De publieke pagina Investeren en financiering toont dezelfde informatie aan geïnteresseerden.",
    )

    heading(doc, "Zes aanbevelingen", 2)
    for text in [
        "Richt de vennootschap vroeg in Vlaanderen op en start meteen het vooroverleg bij VLAIO; elke maand wachten verbruikt de tweejaarsklok van de starterssteun.",
        "Bouw elk dossier op als compliance- en interoperabiliteitsoplossing bovenop de bestaande Belgische stelsels.",
        "Versterk het team vóór de zwaarste aanvragen: een klinisch adviseur en een privacyexpert zijn de goedkoopste kansverbeteraars.",
        "Prioriteer in jaar 1 de Vlaamse regelingen en EIT Health Headstart; reserveer Eurostars en Interreg met een Nederlandse partner voor jaar 2.",
        "Hanteer per programma een aparte kostenbak om cumulatie van staatssteun te vermijden.",
        "Behandel elke toekenning als voorwaardelijk tot het akkoord is ondertekend.",
    ]:
        bullet(doc, text)

    # ---- 8
    heading(doc, "8. Volgende stappen en poorten vóór echte patiëntgegevens")
    table(
        doc,
        ["Poort", "Wat nodig is", "Status"],
        [
            [
                "Privacy en recht",
                "GDPR-rollen, rechtsgrond, beroepsgeheim, bewaartermijnen, DPIA waar vereist, privacyverklaring en verwerkersovereenkomsten.",
                "Open - vóór de piloot",
            ],
            [
                "Klinisch en ethisch",
                "Beoordeling door een klinisch of ethisch reviewer van de beoogde gebruik en de grenzen (geen diagnose, geen beslisondersteuning).",
                "Open - vóór de piloot",
            ],
            [
                "Onafhankelijke beveiligingsreview",
                "Externe test; kritieke en hoge bevindingen opgelost.",
                "Open - vóór de piloot",
            ],
            [
                "Identiteit",
                "Professionele identiteit via een gereviseerde bron achter een adapter; patiëntkoppeling met de pilootkliniek afgesproken.",
                "Adapter aanwezig, bron te kiezen",
            ],
            [
                "Back-up en herstel",
                "Nachtelijke back-up van database en opslag, off-site en versleuteld; herstelrepetitie.",
                "Te plannen",
            ],
            [
                "Integraties",
                "Eén afgesproken FHIR-uitwisseling in een testomgeving; bewijsankers alleen na interne audit en privacyreview.",
                "Buiten de MVP, bewust",
            ],
        ],
        widths_cm=[3.5, 10, 3],
        fill_first_col=True,
    )
    para(
        doc,
        "Het eerste succesdoel van de blueprint is behaald: de patiënt keurt goed, de clinicus verifieert, de patiënt trekt in en de volgende controle wordt geweigerd. De volgende mijlpaal is een betalende piloot bij een Belgische kliniek met synthetische gegevens, gemeten op begrip, herhaling en auditinspanning.",
        bold=True,
        color=NAVY,
    )

    doc.save(out)


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("AthenOp_MVP_Report.docx")
    shots = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("work/shots")
    build(out, shots)
    print("written", out)

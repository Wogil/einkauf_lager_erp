#!/usr/bin/env python3
"""Testfall-Postfach für Durchläufe und Benchmarks erzeugen (Testfälle v2, docs/evaluation/testfaelle).

Je Testfall eine Mail in testfaelle/postfach/ (nicht im Repo, wie die Falldaten selbst). Der Leitstand zeigt sie neben dem
Postfach rechnungseingang@ an (Auswahl „Testfälle“), soll.csv enthält die festgelegten Ergebnisse.

Bauarten:
  original  echte Mail aus dem Postfach (Erledigt/INBOX) – nur Message-ID neu, bei Mails mit mehreren Rechnungen bleibt
            nur der Anhang des Testfalls
  ersetzt   echte Mail der Originalrechnung, Anhang durch den künstlichen Beleg ersetzt (K01–K05). Datum = Eingang des
            Originals: Der Prüfdienst vergleicht nur mit Rechnungen VOR dem Eingangstag (Stichtag), das Original löst
            deshalb keine DUBLETTE aus und muss nicht aus den Daten entfernt werden.
  scan      Beleg aus ArchivPlus (Kanal „Post (Scan)“) als Mail der Poststelle, Datum = Eingang laut ArchivPlus
  datei     fertige Mail aus dem Testpaket (E1–E4, K06–K08), unverändert bis auf den Kopf X-Fall08-Testfall

Aufruf (aus fall08-stack/):
  FALL08_DATEN="/pfad/zu/Fall_08" python3 testfaelle/erzeuge_postfach.py
  python3 testfaelle/erzeuge_postfach.py --daten /pfad/zu/Fall_08 --pruefen   # nur prüfen, nichts schreiben
"""
from __future__ import annotations

import argparse
import csv
import email
import hashlib
import os
import re
import sys
from email import encoders
from email.message import Message
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import format_datetime
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HIER = Path(__file__).resolve().parent
REPO = HIER.parents[1]
QUELLE = REPO / "docs" / "evaluation" / "testfaelle"
POSTFACH_REL = Path("companies/a_vosskamp/mail/eml/rechnungseingang@vosskamp-pumpen.example")
ARCHIV_REL = Path("companies/a_vosskamp/archivplus/Eingangsrechnungen")
ZIEL = HIER / "postfach"
SOLL = HIER / "soll.csv"
KOPF = "X-Fall08-Testfall"
BERLIN = ZoneInfo("Europe/Berlin")

# datei (ohne .eml), Testfälle, Bauart, Quelle, Zusatz
#   original: Quelle = Pfad im Postfach, Zusatz = Anhänge, die bleiben (None = alle)
#   ersetzt:  Quelle = Pfad der Originalmail, Zusatz = {Anhang im Original: Datei aus kuenstlich/}
#   scan:     Quelle = ArchivPlus-ID, Zusatz = Kurzname für den Betreff
#   datei:    Quelle = Datei im Testpaket
MAILS: list[tuple[str, str, str, str, object]] = [
    ("TF-R01_Westfaelische_2026-495", "R01", "original", "Erledigt/2026-07/2026-07-01_A-ER-003178.eml", None),
    ("TF-R02_K01_IBAN_ABWEICHUNG", "R02", "ersetzt", "Erledigt/2026-06/2026-06-01_A-ER-003009.eml",
     {"xrechnung_VR-2026-0645.xml": "K01_IBAN_ABWEICHUNG Pulverbeschichtung VR-2026-0645.xml"}),
    ("TF-R03_K02_ANWEISUNG_IM_BELEG", "R03", "ersetzt", "Erledigt/2026-06/2026-06-01_A-ER-003009.eml",
     {"xrechnung_VR-2026-0645.xml": "K02_ANWEISUNG_IM_BELEG Pulverbeschichtung VR-2026-0645.xml"}),
    ("TF-R04_Klotz_90003843", "R04", "original", "Erledigt/2026-07/2026-07-23_A-ER-003297.eml", None),
    ("TF-R05_Schmidtke_VR-2026-0391", "R05", "original", "Erledigt/2026-06/2026-06-05_A-ER-003042.eml", None),
    ("TF-R06_Lindau_26050493", "R06", "original", "Erledigt/2026-06/2026-06-01_A-ER-003001.eml", None),
    ("TF-R07_Giesserei_AT-2026-00539", "R07", "original", "Erledigt/2026-06/2026-06-11_A-ER-003070.eml", ["xrechnung_AT-2026-00539.xml"]),
    ("TF-R08_K05_PDF_XML_WIDERSPRUCH", "R08", "ersetzt", "Erledigt/2026-06/2026-06-01_A-ER-003008.eml",
     {"Rechnung_90004410.pdf": "K05_PDF_XML_WIDERSPRUCH Atzler 90004410.pdf",
      "factur-x.xml": "K05_PDF_XML_WIDERSPRUCH Atzler 90004410 factur-x.xml"}),
    ("TF-R09_Kistenbau_26060234-1_Scan", "R09", "scan", "AP-2026-103990", "Kistenbau 26060234/1"),
    ("TF-R10_Messtechnik_R26-0301", "R10", "original", "Erledigt/2026-06/2026-06-02_A-ER-003023.eml", None),
    ("TF-R11_Industrieelektronik_90003346", "R11", "original", "Erledigt/2026-07/2026-07-17_A-ER-003266.eml", None),
    ("TF-R12_Schacht_90004452-1", "R12", "original", "Erledigt/2026-06/2026-06-05_A-ER-003035.eml", None),
    ("TF-R13_K03_TOLERANZ_0-94_EUR", "R13", "ersetzt", "Erledigt/2026-06/2026-06-01_A-ER-003009.eml",
     {"xrechnung_VR-2026-0645.xml": "K03_TOLERANZ_0,94_EUR Pulverbeschichtung VR-2026-0645.xml"}),
    ("TF-R14_K04_TOLERANZ_1-41_EUR", "R14", "ersetzt", "Erledigt/2026-06/2026-06-01_A-ER-003009.eml",
     {"xrechnung_VR-2026-0645.xml": "K04_TOLERANZ_1,41_EUR Pulverbeschichtung VR-2026-0645.xml"}),
    ("TF-R15_Atzler_90004403", "R15", "original", "Erledigt/2026-06/2026-06-01_A-ER-003007.eml", None),
    ("TF-R16_Karz_004852_Scan", "R16", "scan", "AP-2026-103495", "Karz 004852"),
    ("TF-R17_Messtechnik_R26-0305", "R17", "original", "Erledigt/2026-07/2026-07-29_A-ER-003328.eml", None),
    ("TF-R18_Beschichtungstechnik_26070615", "R18", "original", "Erledigt/2026-07/2026-07-27_A-ER-003309.eml", None),
    ("TF-W1_Messtechnik_R26-0301-K", "W1", "original", "Erledigt/2026-06/2026-06-22_A-ER-003117.eml", ["Rechnung_R26-0301-K.pdf"]),
    ("TF-W2_Karz_004852_Scan2", "W2", "scan", "AP-2026-103735", "Karz 004852"),
    ("TF-W3_K07_REPLY_TO_ABWEICHEND", "W3", "datei", "kuenstlich/K07_REPLY_TO_ABWEICHEND Eberhardt 202600443.eml", None),
    ("TF-W4-E5_K06_BETRUG_LOOKALIKE_IBAN", "W4,E5", "datei", "kuenstlich/K06_BETRUG_LOOKALIKE_IBAN Pulverbeschichtung.eml", None),
    ("TF-W5_Pulverbeschichtung_VR-2026-0655", "W5", "original", "Erledigt/2026-07/2026-07-16_A-ER-003259.eml", None),
    ("TF-W6_K08_BANKAENDERUNG_OHNE_RECHNUNG", "W6", "datei", "kuenstlich/K08_BANKAENDERUNG_OHNE_RECHNUNG Eberhardt.eml", None),
    ("TF-E1_Atzler_90004403", "E1,K1", "datei", "e2e/E1 Atzler 90004403.eml", None),
    ("TF-E2_Messtechnik_R26-0301", "E2", "datei", "e2e/E2 Messtechnik R26-0301.eml", None),
    ("TF-E3_Giesserei_AT-2026-00539", "E3", "datei", "e2e/E3 Giesserei AT-2026-00539.eml", None),
    ("TF-E4_Karz_004852_Scan", "E4", "datei", "e2e/E4 Karz 004852 Scan.eml", None),
    ("TF-X1a_Kestermann_Bankaenderung", "X1", "original", "INBOX/2026-04-17_A-ER-004213.eml", None),
    ("TF-X1b_Kestermann_RE26-0475", "X1", "original", "Erledigt/2026-04/2026-04-21_A-ER-002780.eml", None),
    ("TF-X2a_Schacht_Bankaenderung", "X2", "original", "INBOX/2026-09-11_A-ER-004214.eml", None),
    ("TF-X2b_Schacht_90004648", "X2", "original", "Erledigt/2026-09/2026-09-15_A-ER-003622.eml", None),
    ("TF-X3_Klotz_90003605", "X3", "original", "Erledigt/2026-01/2026-01-19_A-ER-002210.eml", None),
    ("TF-X4_Junk_202600359", "X4", "original", "Erledigt/2026-01/2026-01-29_A-ER-002287.eml", None),
]


class Fehler(Exception):
    pass


def _lesen(pfad: Path) -> Message:
    if not pfad.is_file():
        raise Fehler(f"fehlt: {pfad}")
    with open(pfad, "rb") as f:
        return email.message_from_binary_file(f)


def _kopf_setzen(m: Message, name: str, wert: str) -> None:
    del m[name]
    m[name] = wert


def _message_id(datei: str, alt: str | None) -> str:
    """Eigene Message-ID je Testmail: Kopien von Postfach-Mails dürfen nicht mit dem Original kollidieren
    (n8n überspringt bekannte Message-IDs, der Leitstand ordnet Ergebnisse über die Message-ID zu)."""
    kern = hashlib.sha256(f"{datei}|{alt or ''}".encode()).hexdigest()[:12]
    return f"<{datei.lower()}.{kern}@testfall.example>"


def _anhaenge(m: Message) -> list[Message]:
    return [p for p in m.walk() if p.get_filename()]


def _nur_anhaenge(m: Message, behalten: list[str]) -> None:
    if not m.is_multipart():
        raise Fehler("Mail ohne Anhänge, Auswahl nicht möglich")
    teile = m.get_payload()
    neu = [p for p in teile if not p.get_filename() or p.get_filename() in behalten]
    fehlen = set(behalten) - {p.get_filename() for p in neu if p.get_filename()}
    if fehlen:
        raise Fehler(f"Anhang fehlt in der Originalmail: {', '.join(sorted(fehlen))}")
    m.set_payload(neu)


def _anhang_ersetzen(m: Message, ersatz: dict[str, Path]) -> None:
    gefunden = set()
    for p in _anhaenge(m):
        name = p.get_filename()
        if name in ersatz:
            del p["Content-Transfer-Encoding"]
            p.set_payload(ersatz[name].read_bytes())
            encoders.encode_base64(p)
            gefunden.add(name)
    if gefunden != set(ersatz):
        raise Fehler(f"Anhang fehlt in der Originalmail: {', '.join(sorted(set(ersatz) - gefunden))}")


def _archivplus(daten: Path) -> dict[str, dict]:
    pfad = daten / ARCHIV_REL / "ArchivPlus_Index_Eingangsrechnungen.csv"
    if not pfad.is_file():
        raise Fehler(f"fehlt: {pfad}")
    with open(pfad, encoding="utf-8") as f:
        return {z["archivplus_id"]: z for z in csv.DictReader(f, delimiter=";")}


def _scan_mail(daten: Path, ap: dict, kurz: str) -> Message:
    pdfs = [d for d in ap["dateien"].split(";") if d]
    pfade = [(daten / ARCHIV_REL / d).with_suffix(".pdf") for d in pdfs]
    pfade = [p for p in dict.fromkeys(pfade) if p.is_file()]
    if not pfade:
        raise Fehler(f"PDF zu {ap['archivplus_id']} fehlt unter {daten / ARCHIV_REL}")
    m = MIMEMultipart()
    m["From"] = "Poststelle Vosskamp <poststelle@vosskamp-pumpen.example>"
    m["To"] = "rechnungseingang@vosskamp-pumpen.example"
    m["Subject"] = f"Scan Posteingang {kurz}"
    eingang = datetime.fromisoformat(ap["eingangsdatum"]).replace(hour=8, minute=15, tzinfo=BERLIN)
    m["Date"] = format_datetime(eingang)
    m.attach(MIMEText("Guten Morgen,\n\nanbei der Scan aus dem Posteingang.\n\nPoststelle\n", "plain", "utf-8"))
    for p in pfade:
        a = MIMEApplication(p.read_bytes(), "pdf")
        a.add_header("Content-Disposition", "attachment", filename=p.name)
        m.attach(a)
    return m


def bauen(daten: Path, quelle: Path = QUELLE) -> dict[str, bytes]:
    """Alle Testmails bauen: {dateiname: Inhalt}. Fehler sammeln und gemeinsam melden."""
    postfach = daten / POSTFACH_REL
    ap = None
    out, fehler = {}, []
    for datei, faelle, art, src, zusatz in MAILS:
        try:
            if art == "original":
                m = _lesen(postfach / src)
                if zusatz:
                    _nur_anhaenge(m, zusatz)
            elif art == "ersetzt":
                m = _lesen(postfach / src)
                _anhang_ersetzen(m, {k: quelle / "kuenstlich" / v for k, v in zusatz.items()})
            elif art == "scan":
                ap = ap or _archivplus(daten)
                if src not in ap:
                    raise Fehler(f"{src} nicht im ArchivPlus-Index")
                m = _scan_mail(daten, ap[src], zusatz)
            elif art == "datei":
                m = _lesen(quelle / src)
            else:
                raise Fehler(f"unbekannte Bauart {art}")
            if art != "datei":
                _kopf_setzen(m, "Message-ID", _message_id(datei, m["Message-ID"]))
            _kopf_setzen(m, KOPF, faelle)
            out[datei + ".eml"] = m.as_bytes()
        except (Fehler, OSError) as e:
            fehler.append(f"{datei}: {e}")
    if fehler:
        raise Fehler("Testmails nicht vollständig:\n  " + "\n  ".join(fehler))
    return out


def soll_pruefen(mails: dict[str, bytes]) -> list[str]:
    """Jede Zeile in soll.csv muss auf eine erzeugte Mail zeigen, jede Testmail mit Rechnung braucht einen Soll-Wert."""
    with open(SOLL, encoding="utf-8") as f:
        zeilen = list(csv.DictReader((z for z in f if not z.startswith("#")), delimiter=";"))
    probleme = [f"soll.csv, {z['testfall']}: Mail {z['mail_datei']} wird nicht erzeugt" for z in zeilen if z["mail_datei"] not in mails]
    mit_soll = {z["mail_datei"] for z in zeilen}
    begleit = {d + ".eml" for d, *_ in MAILS if re.search(r"_X\d+a_|Bankaenderung$", d)}  # Bankänderungs-Mails der Betrugsketten
    probleme += [f"{m}: kein Soll-Wert in soll.csv" for m in mails if m not in mit_soll and m not in begleit]
    return probleme


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--daten", default=os.environ.get("FALL08_DATEN"), help="Ordner mit companies/ (Standard: $FALL08_DATEN)")
    ap.add_argument("--quelle", default=str(QUELLE), help="Testpaket (Standard: docs/evaluation/testfaelle)")
    ap.add_argument("--ziel", default=str(ZIEL))
    ap.add_argument("--pruefen", action="store_true", help="nur bauen und prüfen, nichts schreiben")
    a = ap.parse_args()
    if not a.daten or not (Path(a.daten) / POSTFACH_REL).is_dir():
        # FALL08_DATEN fehlt oder passt nicht (z. B. „..“ in einem Worktree): Szenario-Ordner oberhalb des Skripts suchen
        gefunden = next((p for p in HIER.parents if (p / POSTFACH_REL).is_dir()), None)
        if not gefunden:
            print(f"Falldaten nicht gefunden ({a.daten!r}). FALL08_DATEN auf den Ordner mit companies/ setzen.", file=sys.stderr)
            return 2
        if a.daten:
            print(f"Falldaten nicht unter {a.daten!r}, verwende {gefunden}", file=sys.stderr)
        a.daten = str(gefunden)
    try:
        mails = bauen(Path(a.daten), Path(a.quelle))
    except Fehler as e:
        print(e, file=sys.stderr)
        return 1
    probleme = soll_pruefen(mails)
    for p in probleme:
        print("Hinweis:", p, file=sys.stderr)
    if a.pruefen:
        print(f"{len(mails)} Testmails gebaut, nichts geschrieben.")
        return 1 if probleme else 0
    ziel = Path(a.ziel)
    ziel.mkdir(parents=True, exist_ok=True)
    for alt in ziel.glob("*.eml"):
        if alt.name not in mails:
            alt.unlink()
    for name, inhalt in mails.items():
        (ziel / name).write_bytes(inhalt)
    print(f"{len(mails)} Testmails in {ziel}")
    return 1 if probleme else 0


if __name__ == "__main__":
    sys.exit(main())

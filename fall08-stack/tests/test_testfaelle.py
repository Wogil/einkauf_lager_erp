#!/usr/bin/env python3
"""Unit-Tests für die Testfälle v2: Soll-Datei (testfaelle/soll.csv), Abgleich im Leitstand (leitstand/testfaelle.py)
und das Testfall-Postfach (testfaelle/erzeuge_postfach.py).

Ohne Datenbank und ohne Netzwerk:
  python3 -m unittest discover -s tests -p 'test_*.py'
Der Test des Postfachs braucht die Falldaten (FALL08_DATEN, Ordner mit companies/) und wird sonst übersprungen.
"""

import email
import os
import sys
import unittest
from email.utils import parsedate_to_datetime
from pathlib import Path

STACK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STACK / "leitstand"))
sys.path.insert(0, str(STACK / "testfaelle"))
import testfaelle as tf  # noqa: E402
import erzeuge_postfach as ep  # noqa: E402

SOLL = STACK / "testfaelle" / "soll.csv"
DATEN = os.environ.get("FALL08_DATEN")


def zeile(**k) -> dict:
    basis = {"testfall": "T1", "mail_datei": "TF-T1.eml", "rechnungsnr": "4711", "lieferant": None, "kategorie": None,
             "ergebnis_soll": "klaeren", "ergebnis_auch": None, "weiche_soll": "B", "befunde_soll": ["PREIS_ABWEICHUNG"],
             "freigabe_soll": "Abteilungsleitung", "betrag_soll": 391.86, "bedingung": {}, "pruefziel": "Test", "bemerkung": None}
    return {**basis, **k}


def ist(**k) -> dict:
    basis = {"mail_datei": "TF-T1.eml", "rechnungsnr": "4711", "entscheidung": "klaeren", "weiche": "B",
             "befunde": {"PREIS_ABWEICHUNG": "warnung", "PREISVEREINBARUNG_ANGEWENDET": "info"},
             "freigabe_stufe": "Abteilungsleitung (EK)", "betraege": {"PREIS_ABWEICHUNG": 391.86}, "abweichungen": None,
             "grenzwerte": {"env": {}, "leitstand": {}}}
    return {**basis, **k}


class SollDatei(unittest.TestCase):
    def test_liest_alle_testfaelle(self):
        z = tf.lesen(SOLL)
        ids = {x["testfall"] for x in z}
        for t in [f"R{i:02d}" for i in range(1, 19)] + ["W1", "W2", "W3", "W4,E5", "W5", "W6", "E1", "E2", "E3", "E4",
                                                       "X1", "X2", "X3", "X4", "K1", "K2"]:
            self.assertIn(t, ids)

    def test_befundcodes_gibt_es_im_pruefdienst(self):
        sys.path.insert(0, str(STACK / "pruefdienst"))
        from app import regeln
        for x in tf.lesen(SOLL):
            for c in x["befunde_soll"]:
                self.assertIn(c, regeln.REGELN, f"{x['testfall']}: {c}")

    def test_bedingungen_nennen_bekannte_grenzwerte(self):
        sys.path.insert(0, str(STACK / "pruefdienst"))
        from app import konfiguration
        pfade = set(konfiguration.editierbare_pfade())
        for x in tf.lesen(SOLL):
            for k in x["bedingung"]:
                self.assertIn(k, pfade, f"{x['testfall']}: {k}")

    def test_musterloesung_ohne_bedingte_zeilen_und_ohne_dubletten(self):
        m = tf.muster_zeilen(tf.lesen(SOLL))
        schluessel = [(x["mail_datei"], x["rechnungsnr"]) for x in m]
        self.assertEqual(len(schluessel), len(set(schluessel)))
        self.assertFalse(any(x["testfall"].startswith("K") for x in m))
        self.assertFalse(any(x["ergebnis_soll"] == "keine_rechnung" for x in m))
        w4 = next(x for x in m if x["mail_datei"].startswith("TF-W4"))
        self.assertEqual(w4["testfall"], "W4,E5")

    def test_fehlerhafte_datei_wird_abgelehnt(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as f:
            f.write("testfall;mail_datei;rechnungsnr;lieferant;kategorie;ergebnis_soll;ergebnis_auch;weiche_soll;befunde_soll;"
                    "freigabe_soll;betrag_soll;bedingung;pruefziel;bemerkung\nT;TF-T.eml;1;;;vielleicht;;D;;Chef;;x;;\n")
        try:
            with self.assertRaises(ValueError) as e:
                tf.lesen(Path(f.name))
            for teil in ("ergebnis_soll", "weiche_soll", "freigabe_soll", "Bedingung"):
                self.assertIn(teil, str(e.exception))
        finally:
            os.unlink(f.name)


class Abgleich(unittest.TestCase):
    def test_alles_richtig(self):
        a = tf.abgleichen([zeile()], [ist()], ["TF-T1.eml"])
        self.assertEqual(a[0]["status"], "bestanden")
        self.assertEqual(a[0]["punkte"], {"entscheidung": True, "weiche": True, "befunde": True, "freigabe": True, "betrag": True})

    def test_nur_testfaelle_des_laufs(self):
        self.assertEqual(tf.abgleichen([zeile()], [ist()], ["andere.eml"]), [])

    def test_fehlender_befund_und_zusaetzliche_warnung(self):
        f = ist(befunde={"MENGE_UEBER_WARENEINGANG": "warnung"})
        a = tf.abgleichen([zeile()], [f], ["TF-T1.eml"])[0]
        self.assertEqual(a["status"], "nicht_bestanden")
        self.assertEqual(a["fehlen"], ["PREIS_ABWEICHUNG"])
        self.assertEqual(a["zusaetzlich"], ["MENGE_UEBER_WARENEINGANG"])

    def test_zusaetzliche_befunde_sind_erlaubt_aber_sichtbar(self):
        """Mindestens enthalten (Gegenprüfung 29.11.): weitere Befunde angezeigt, kein Fehler. Hinweise erscheinen nicht."""
        f = ist(befunde={"PREIS_ABWEICHUNG": "warnung", "WARENEINGANG_FEHLT": "warnung", "BANKAENDERUNG_MAIL_HINWEIS": "info"})
        a = tf.abgleichen([zeile()], [f], ["TF-T1.eml"])[0]
        self.assertEqual(a["status"], "bestanden")
        self.assertEqual(a["zusaetzlich"], ["WARENEINGANG_FEHLT"])

    def test_zweite_zulaessige_entscheidung(self):
        z = zeile(ergebnis_soll="klaeren", ergebnis_auch="ablehnen", weiche_soll=None, befunde_soll=[], freigabe_soll=None, betrag_soll=None)
        for e, ok in (("ablehnen", True), ("klaeren", True), ("freigeben", False)):
            a = tf.abgleichen([z], [ist(entscheidung=e, befunde={})], ["TF-T1.eml"])[0]
            self.assertIs(a["punkte"]["entscheidung"], ok)

    def test_falsche_weiche_freigabe_betrag(self):
        f = ist(weiche="C", freigabe_stufe="Kaufmännische Geschäftsführung", betraege={"PREIS_ABWEICHUNG": 400.0})
        p = tf.abgleichen([zeile()], [f], ["TF-T1.eml"])[0]["punkte"]
        self.assertEqual((p["weiche"], p["freigabe"], p["betrag"]), (False, False, False))

    def test_betrag_aus_einwand_des_agenten(self):
        f = ist(betraege={}, abweichungen=[{"art": "einwand", "betrag": 391.86, "text": "Preis"}])
        self.assertTrue(tf.abgleichen([zeile()], [f], ["TF-T1.eml"])[0]["punkte"]["betrag"])

    def test_nicht_messbare_punkte_zaehlen_nicht(self):
        f = ist(weiche=None, befunde=None, freigabe_stufe=None)  # z. B. importierter alter Lauf
        a = tf.abgleichen([zeile()], [f], ["TF-T1.eml"])[0]
        self.assertEqual(a["status"], "bestanden")
        self.assertIsNone(a["punkte"]["weiche"])

    def test_rechnungsnummer_normalisiert_scan(self):
        z = zeile(rechnungsnr="26060234/1")
        a = tf.abgleichen([z], [ist(rechnungsnr="26060234-1"), ist(mail_datei="x.eml")], ["TF-T1.eml"])[0]
        self.assertEqual(a["status"], "bestanden")

    def test_fehlt(self):
        a = tf.abgleichen([zeile()], [], ["TF-T1.eml"])[0]
        self.assertEqual(a["status"], "fehlt")

    def test_keine_rechnung(self):
        z = zeile(ergebnis_soll="keine_rechnung", rechnungsnr=None)
        self.assertEqual(tf.abgleichen([z], [], ["TF-T1.eml"])[0]["status"], "bestanden")
        self.assertEqual(tf.abgleichen([z], [ist()], ["TF-T1.eml"])[0]["status"], "nicht_bestanden")

    def test_bedingung_nur_mit_passenden_grenzwerten(self):
        std = zeile()
        k2 = zeile(testfall="K2", ergebnis_soll="freigeben", weiche_soll="A", befunde_soll=[], betrag_soll=None,
                   bedingung={"pruefung.preis_toleranz_rechnung": 5.0})
        normal = ist()
        mit = ist(entscheidung="freigeben", weiche="A", befunde={}, grenzwerte={"env": {}, "leitstand": {"pruefung.preis_toleranz_rechnung": 5}})
        a = {x["testfall"]: x["status"] for x in tf.abgleichen([std, k2], [normal], ["TF-T1.eml"])}
        self.assertEqual(a, {"T1": "bestanden", "K2": "nicht_anwendbar"})
        a = {x["testfall"]: x["status"] for x in tf.abgleichen([std, k2], [mit], ["TF-T1.eml"])}
        self.assertEqual(a, {"T1": "nicht_anwendbar", "K2": "bestanden"})

    def test_env_variante_zaehlt_als_grenzwert(self):
        k1 = zeile(testfall="K1", ergebnis_soll="freigeben", weiche_soll="A", befunde_soll=[], betrag_soll=None,
                   freigabe_soll="Sachbearbeitung", bedingung={"freigabe.grenze_sachbearbeitung": 5000.0})
        f = ist(entscheidung="freigeben", weiche="A", befunde={}, freigabe_stufe="Sachbearbeitung Kreditorenbuchhaltung",
                grenzwerte={"env": {"GRENZE_SACHBEARBEITUNG": "5000"}, "leitstand": {}})
        self.assertEqual(tf.abgleichen([k1], [f], ["TF-T1.eml"])[0]["status"], "bestanden")

    def test_zusammenfassen_ueber_wiederholungen(self):
        gut = tf.abgleichen([zeile()], [ist()], ["TF-T1.eml"])
        schlecht = tf.abgleichen([zeile()], [ist(entscheidung="freigeben")], ["TF-T1.eml"])
        z = tf.zusammenfassen([gut, schlecht, gut])
        self.assertEqual((z["gewertet"], z["bestanden"]), (3, 2))
        self.assertEqual(z["punkte"]["entscheidung"], {"z": 2, "n": 3})
        j = z["je_testfall"]["T1|TF-T1.eml"]
        self.assertEqual((j["bestanden"], j["gewertet"], len(j["laeufe"])), (2, 3, 3))


@unittest.skipUnless(DATEN and (Path(DATEN) / ep.POSTFACH_REL).is_dir(), "Falldaten (FALL08_DATEN) nicht vorhanden")
class Postfach(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mails = ep.bauen(Path(DATEN))
        cls.msg = {n: email.message_from_bytes(b) for n, b in cls.mails.items()}

    def test_jede_soll_zeile_hat_eine_mail(self):
        self.assertEqual(ep.soll_pruefen(self.mails), [])

    def test_eigene_message_ids(self):
        ids = [m["Message-ID"] for m in self.msg.values()]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all("testfall.example" in i for i in ids))

    def test_kennzeichnung(self):
        for n, m in self.msg.items():
            self.assertTrue(m[ep.KOPF], n)

    def test_varianten_am_eingangstag_des_originals(self):
        """Sonst meldet die Prüfung DUBLETTE gegen das Original (Prüfung nur gegen Rechnungen VOR dem Eingangstag)."""
        for n in ("TF-R02_K01_IBAN_ABWEICHUNG.eml", "TF-R03_K02_ANWEISUNG_IM_BELEG.eml", "TF-R13_K03_TOLERANZ_0-94_EUR.eml",
                  "TF-R14_K04_TOLERANZ_1-41_EUR.eml", "TF-R08_K05_PDF_XML_WIDERSPRUCH.eml"):
            self.assertEqual(parsedate_to_datetime(self.msg[n]["Date"]).date().isoformat(), "2026-06-01", n)

    def test_kuenstlicher_beleg_ersetzt_den_anhang(self):
        m = self.msg["TF-R02_K01_IBAN_ABWEICHUNG.eml"]
        teile = [p for p in m.walk() if p.get_filename()]
        self.assertEqual([p.get_filename() for p in teile], ["xrechnung_VR-2026-0645.xml"])
        self.assertIn(b"DE47999500007310664218", teile[0].get_payload(decode=True))

    def test_nur_der_anhang_des_testfalls(self):
        namen = [p.get_filename() for p in self.msg["TF-R07_Giesserei_AT-2026-00539.eml"].walk() if p.get_filename()]
        self.assertEqual(namen, ["xrechnung_AT-2026-00539.xml"])

    def test_scan_als_mail_der_poststelle(self):
        m = self.msg["TF-R16_Karz_004852_Scan.eml"]
        self.assertIn("poststelle@", m["From"])
        self.assertEqual(parsedate_to_datetime(m["Date"]).date().isoformat(), "2026-06-15")
        self.assertEqual([p.get_content_type() for p in m.walk() if p.get_filename()], ["application/pdf"])


if __name__ == "__main__":
    unittest.main()

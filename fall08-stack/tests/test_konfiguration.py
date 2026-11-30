#!/usr/bin/env python3
"""Unit-Tests für die Konfigurationsdatei (konfiguration/*.toml, app/konfiguration.py) und die Leitplanke „nie milder“ (W7).

Ohne Datenbank und ohne Netzwerk:
  python3 -m unittest discover -s tests -p 'test_*.py'
"""

import copy
import os
import subprocess
import sys
import tempfile
import tomllib
import types
import unittest
from pathlib import Path

STACK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STACK / "pruefdienst"))
from app import config, konfiguration, regeln, weg  # noqa: E402

DATEI = STACK / "konfiguration" / "vosskamp.toml"


def werte() -> dict:
    return tomllib.loads(DATEI.read_text(encoding="utf-8"))


def in_neuem_prozess(code: str, **env) -> subprocess.CompletedProcess:
    """config wird beim Import gelesen – Varianten aus der Umgebung daher in einem eigenen Prozess prüfen."""
    umgebung = {k: v for k, v in os.environ.items() if k not in ("GRENZE_SACHBEARBEITUNG", "AGENT_PRUEFUNG_AB_BRUTTO", "KONFIGURATION_DATEI")}
    return subprocess.run([sys.executable, "-c", code], cwd=STACK / "pruefdienst", env={**umgebung, **env},
                          capture_output=True, text=True, timeout=30)


class Datei(unittest.TestCase):
    def test_datei_ist_gueltig(self):
        self.assertEqual(konfiguration.pruefen(werte()), [])

    def test_werte_wie_bisher_im_code(self):
        """Umzug in die Datei ändert kein Ergebnis: Werte wie die früheren Konstanten (Regelversion 2026-11-15.1)."""
        self.assertEqual(config.GRENZE_SACHBEARBEITUNG, 1000.00)
        self.assertEqual(config.GRENZE_ABTEILUNGSLEITUNG, 10000.00)
        self.assertEqual(config.AGENT_PRUEFUNG_AB_BRUTTO, 10000.00)
        self.assertEqual(config.PREIS_TOLERANZ_RECHNUNG, 1.00)
        self.assertEqual(config.ZAHLUNGSLAUF_TAGE, (1, 4))
        self.assertEqual((config.RECHEN_TOLERANZ_POSITION, config.RECHEN_TOLERANZ_SUMME, config.RECHEN_TOLERANZ_PDF_XML),
                         (0.05, 0.02, 0.01))
        self.assertEqual((config.DUBLETTE_GLEICHER_BETRAG_TAGE, config.DUBLETTE_WIEDERKEHREND_AB_ANZAHL,
                          config.WIEDERKEHREND_AB_ANZAHL, config.WIEDERKEHREND_ZAHLUNGSBEDINGUNGEN), (45, 3, 3, {"LZ05"}))
        self.assertEqual((config.SKONTO_KNAPP_TAGE, config.FREIGABE_VORLAUF_TAGE, config.FRIST_BANKAENDERUNG_MAIL_TAGE), (4, 1, 90))
        self.assertEqual((config.SCHWELLE_NAME_LIEFERANT, config.SCHWELLE_NAME_REGISTER, config.SCHWELLE_REGISTER_NACH_FIRMA,
                          config.SCHWELLE_NAME_HISTORIE, config.SCHWELLE_ARTIKEL_BEZEICHNUNG), (0.88, 0.8, 0.9, 0.85, 0.85))
        self.assertEqual((config.DOMAIN_IMITAT_MAX_ABSTAND, config.DOMAIN_IMITAT_MIN_LAENGE), (3, 5))
        self.assertEqual((config.ANLAGEGUT_GRENZE_NETTO, config.OCR_DPI, config.SEITENBILD_DPI), (800.0, 250, 150))
        self.assertEqual(config.VERSCHAERFTE_WARNUNGEN, {"BANK_BLZ_WIDERSPRUCH", "ABSENDER_DOMAIN_FREMD", "REPLY_TO_ABWEICHEND",
                                                         "BANKAENDERUNG_MAIL_VORHER", "ANWEISUNG_IM_BELEG"})
        self.assertEqual(config.GF_KAUFMAENNISCH, [("10002", None, "2026-02-28"), ("10003", "2026-03-01", None)])
        self.assertEqual((regeln.SACHBEARBEITUNG, regeln.ABTEILUNGSLEITUNG_ERSATZ, regeln.ABTEILUNGSLEITUNG["EK"]),
                         ("10013", "10012", "10011"))
        self.assertTrue(config.SRW_NIE_MILDER_ALS_REGELN)
        self.assertEqual(config.BEFUND_REGELN, {})

    def test_stand_und_fingerabdruck(self):
        self.assertEqual(config.KONFIGURATION["mandant"], "vosskamp")
        self.assertRegex(config.KONFIGURATION["fingerabdruck"], r"^[0-9a-f]{12}$")
        self.assertEqual(config.KONFIGURATION["env_abweichungen"], {})


class Schema(unittest.TestCase):
    def test_fehlender_schluessel(self):
        w = werte()
        del w["freigabe"]["grenze_sachbearbeitung"]
        self.assertIn("freigabe.grenze_sachbearbeitung: fehlt", konfiguration.pruefen(w))

    def test_unbekannter_schluessel_tippfehler(self):
        w = werte()
        w["pruefung"]["preis_toleranz_rechnug"] = 2.0
        self.assertIn("pruefung.preis_toleranz_rechnug: unbekannter Schlüssel", konfiguration.pruefen(w))

    def test_falsche_typen(self):
        w = werte()
        w["freigabe"]["grenze_abteilungsleitung"] = "10000"
        w["aehnlichkeit"]["name_lieferant"] = 88
        w["freigabe"]["zahlungslauf_wochentage"] = ["dienstag", "fritag"]
        w["muster"]["zuschlag_woerter"] = "zuschlag|("
        w["freigabe"]["zustaendige"]["sachbearbeitung"] = 10013
        fehler = "\n".join(konfiguration.pruefen(w))
        for teil in ("grenze_abteilungsleitung", "name_lieferant", "zahlungslauf_wochentage", "zuschlag_woerter", "sachbearbeitung"):
            self.assertIn(teil, fehler)

    def test_b7_aus_mit_false(self):
        w = werte()
        w["wege"]["agent_pruefung_ab_brutto"] = False
        self.assertEqual(konfiguration.pruefen(w), [])
        w["wege"]["agent_pruefung_ab_brutto"] = True
        self.assertTrue(konfiguration.pruefen(w))

    def test_befund_regeln(self):
        w = werte()
        w["befund_regeln"] = {"WIEDERKEHRENDE_LEISTUNG": {"schwere": "warnung", "empfehlung": "klaeren"}}
        self.assertEqual(konfiguration.pruefen(w), [])
        w["befund_regeln"] = {"WIEDERKEHRENDE_LEISTUNG": {"schwere": "hoch", "empfehlung": "klaeren"}}
        self.assertTrue(konfiguration.pruefen(w))

    def test_laden_meldet_alle_fehler_mit_datei(self):
        with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False, encoding="utf-8") as f:
            f.write("[unternehmen]\neigene_firma = \"X\"\n")
        try:
            with self.assertRaises(konfiguration.KonfigurationsFehler) as ctx:
                konfiguration.laden(f.name)
            self.assertIn("meta: fehlt", str(ctx.exception))
            self.assertIn(Path(f.name).name, str(ctx.exception))
        finally:
            os.unlink(f.name)


class Varianten(unittest.TestCase):
    """Varianten aus der .env (Evaluation) und eine eigene Datei je Unternehmen."""

    CODE = ("from app import config, regeln, weg; print(config.GRENZE_SACHBEARBEITUNG, config.AGENT_PRUEFUNG_AB_BRUTTO, "
            "sorted(config.KONFIGURATION['env_abweichungen']), regeln.REGELN['WIEDERKEHRENDE_LEISTUNG'][0])")

    def test_ohne_env_gilt_die_datei(self):
        r = in_neuem_prozess(self.CODE, GRENZE_SACHBEARBEITUNG="", AGENT_PRUEFUNG_AB_BRUTTO="")
        self.assertEqual(r.stdout.strip(), "1000.0 10000.0 [] info", r.stderr)

    def test_env_variante_5000_und_b7_aus(self):
        r = in_neuem_prozess(self.CODE, GRENZE_SACHBEARBEITUNG="5000", AGENT_PRUEFUNG_AB_BRUTTO="aus")
        self.assertEqual(r.stdout.strip(), "5000.0 None ['AGENT_PRUEFUNG_AB_BRUTTO', 'GRENZE_SACHBEARBEITUNG'] info", r.stderr)

    def _eigene_datei(self, aendern) -> str:
        text = DATEI.read_text(encoding="utf-8")
        text = aendern(text)
        f = tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False, encoding="utf-8")
        f.write(text)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def test_eigene_datei_mit_befund_regel(self):
        pfad = self._eigene_datei(lambda t: t + 'WIEDERKEHRENDE_LEISTUNG = { schwere = "warnung", empfehlung = "klaeren" }\n')
        r = in_neuem_prozess(self.CODE, KONFIGURATION_DATEI=pfad)
        self.assertEqual(r.stdout.strip(), "1000.0 10000.0 [] warnung", r.stderr)

    def test_unbekannter_befundcode_verhindert_start(self):
        pfad = self._eigene_datei(lambda t: t + 'GIBT_ES_NICHT = { schwere = "warnung", empfehlung = "klaeren" }\n')
        r = in_neuem_prozess(self.CODE, KONFIGURATION_DATEI=pfad)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("GIBT_ES_NICHT", r.stderr)

    def test_verschaerfte_warnung_muss_warnung_sein(self):
        pfad = self._eigene_datei(lambda t: t.replace('verschaerfte_warnungen = ["BANK_BLZ_WIDERSPRUCH"',
                                                      'verschaerfte_warnungen = ["DUPLIKAT_VERMERK", "BANK_BLZ_WIDERSPRUCH"'))
        r = in_neuem_prozess(self.CODE, KONFIGURATION_DATEI=pfad)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("DUPLIKAT_VERMERK", r.stderr)

    def test_tippfehler_verhindert_start(self):
        pfad = self._eigene_datei(lambda t: t.replace("preis_toleranz_rechnung = 1.00", "preis_toleranz_rechnug = 1.00"))
        r = in_neuem_prozess(self.CODE, KONFIGURATION_DATEI=pfad)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("preis_toleranz_rechnug: unbekannter Schlüssel", r.stderr)


class NieMilder(unittest.TestCase):
    """W7: Der SRW-Agent (MCP speichere_vorschlag) schlägt nie milder vor als die Regelprüfung."""

    @classmethod
    def setUpClass(cls):
        # vorgang braucht die Datenbank nur zur Laufzeit; für den Test reicht ein Ersatz ohne psycopg
        if "psycopg" not in sys.modules:
            try:
                import psycopg  # noqa: F401
            except ImportError:
                sys.modules.setdefault("app.db", types.ModuleType("app.db"))
        from app import vorgang
        cls.vg = vorgang

    def setUp(self):
        self.gespeichert, self.protokoll = [], []
        pruefung = {"befunde": [{"code": "PREIS_ABWEICHUNG", "schwere": "warnung"}], "freigabe": {}, "kontierung": [],
                    "skonto": None, "regelversion": config.REGELVERSION, "regelvorschlag": {"entscheidung": "klaeren"}}
        fake = types.SimpleNamespace(
            eins=lambda sql, p=None: {"pruefung": copy.deepcopy(pruefung), "brutto": 500},
            ausfuehren=lambda sql, p=None: self.gespeichert.append(p),
            json=lambda x: x)
        self.alt_db, self.alt_protokoll = self.vg.db, self.vg.protokoll
        self.vg.db = fake
        self.vg.protokoll = lambda *a: self.protokoll.append(a)

    def tearDown(self):
        self.vg.db, self.vg.protokoll = self.alt_db, self.alt_protokoll

    def speichern(self, entscheidung: str, nie_milder: bool) -> dict:
        return self.vg.speichere_vorschlag("r1", entscheidung, [{"text": "Preis lt. Vereinbarung"}], "kurz", "agent",
                                           nie_milder_als_regeln=nie_milder)

    def test_milder_wird_angehoben(self):
        out = self.speichern("freigeben", True)
        self.assertEqual((out["entscheidung"], out["angehoben_von"]), ("klaeren", "freigeben"))
        begruendungen = self.gespeichert[0][4]
        self.assertEqual([b.get("code") for b in begruendungen], [None, "REGEL_NIE_MILDER"])
        self.assertEqual(self.protokoll[0][3]["angehoben_von"], "freigeben")

    def test_strenger_bleibt(self):
        out = self.speichern("ablehnen", True)
        self.assertEqual(out["entscheidung"], "ablehnen")
        self.assertNotIn("angehoben_von", out)

    def test_ausgeschaltet(self):
        out = self.speichern("freigeben", False)
        self.assertEqual(out["entscheidung"], "freigeben")

    def test_nie_milder(self):
        self.assertEqual(weg.nie_milder("freigeben", "ablehnen"), "ablehnen")
        self.assertEqual(weg.nie_milder("ablehnen", "freigeben"), "ablehnen")
        self.assertEqual(weg.nie_milder("klaeren", "klaeren"), "klaeren")


class FakeDB:
    """app.einstellung im Speicher (nur was grenzwerte.py braucht)."""
    def __init__(self):
        self.zeile = None

    def eins(self, sql, p=None):
        return self.zeile

    def ausfuehren(self, sql, p=None):
        from datetime import datetime, timezone
        if sql.startswith("DELETE"):
            self.zeile = None
        else:
            self.zeile = {"wert": p[1], "geaendert_am": datetime.now(timezone.utc)}

    def json(self, x):
        return copy.deepcopy(x)


class Laufzeit(unittest.TestCase):
    """Änderungen aus dem Leitstand (app/grenzwerte.py): prüfen, speichern, zur Laufzeit übernehmen."""

    @classmethod
    def setUpClass(cls):
        try:
            import psycopg  # noqa: F401
        except ImportError:
            sys.modules.setdefault("app.db", types.ModuleType("app.db"))
        from app import grenzwerte
        cls.gw = grenzwerte

    def setUp(self):
        self.fake = FakeDB()
        self.alt_db = self.gw.db
        self.gw.db = self.fake
        self.gw.aktualisieren(erzwingen=True)

    def tearDown(self):
        self.fake.zeile = None
        self.gw.aktualisieren(erzwingen=True)
        self.gw.db = self.alt_db

    def test_kommentare_werden_beschreibungen(self):
        self.assertTrue(config.DATEI.beschreibungen["freigabe.grenze_sachbearbeitung"].startswith("G1 [belegt]"))

    def test_editierbar(self):
        pfade = konfiguration.editierbare_pfade()
        self.assertIn("wege.agent_pruefung_ab_brutto", pfade)
        self.assertNotIn("freigabe.zustaendige", pfade)
        self.assertFalse(any(p.startswith(("unternehmen.", "muster.", "meta.")) for p in pfade))

    def test_speichern_wirkt_sofort(self):
        fa = config.KONFIGURATION["fingerabdruck_wirksam"]
        fehler = self.gw.speichern({"freigabe.grenze_sachbearbeitung": 5000,
                                    "wege.agent_pruefung_ab_brutto": False,
                                    "befund_regeln.WIEDERKEHRENDE_LEISTUNG": {"schwere": "warnung", "empfehlung": "klaeren"}}, "emin")
        self.assertEqual(fehler, [])
        self.assertEqual(config.GRENZE_SACHBEARBEITUNG, 5000)
        self.assertIsNone(config.AGENT_PRUEFUNG_AB_BRUTTO)
        self.assertFalse(weg.ueber_agentengrenze(20000))
        self.assertEqual(regeln.REGELN["WIEDERKEHRENDE_LEISTUNG"][:2], ("warnung", "klaeren"))
        self.assertEqual(config.KONFIGURATION["leitstand_von"], "emin")
        self.assertEqual(len(config.KONFIGURATION["leitstand_abweichungen"]), 3)
        self.assertNotEqual(config.KONFIGURATION["fingerabdruck_wirksam"], fa)
        u = self.gw.uebersicht()
        feld = next(f for f in u["felder"] if f["pfad"] == "freigabe.grenze_sachbearbeitung")
        self.assertEqual((feld["datei"], feld["wirksam"], feld["quelle"]), (1000.0, 5000, "leitstand"))

    def test_gleich_der_datei_wird_nicht_gespeichert(self):
        self.assertEqual(self.gw.speichern({"freigabe.grenze_sachbearbeitung": 1000, "freigabe.zahlungslauf_wochentage": ["freitag", "dienstag"]}, "x"), [])
        self.assertIsNone(self.fake.zeile)

    def test_ungueltiges_wird_abgelehnt_und_nichts_geaendert(self):
        for abw in ({"freigabe.zustaendige": {}}, {"unternehmen.eigene_firma": "X"}, {"pruefung.preis_toleranz_rechnung": "1,5"},
                    {"aehnlichkeit.name_lieferant": 1.5}, {"wege.verschaerfte_warnungen": ["DUPLIKAT_VERMERK"]},
                    {"befund_regeln.GIBT_ES_NICHT": {"schwere": "warnung", "empfehlung": "klaeren"}},
                    {"befund_regeln.DUPLIKAT_VERMERK": {"schwere": "warnung", "empfehlung": "klaeren"}}):
            with self.subTest(abw=abw):
                self.assertTrue(self.gw.speichern(abw, "x"))
                self.assertIsNone(self.fake.zeile)
                self.assertEqual(config.GRENZE_SACHBEARBEITUNG, 1000.0)

    def test_zuruecksetzen(self):
        self.gw.speichern({"pruefung.dublette_gleicher_betrag_tage": 30}, "x")
        self.assertEqual(config.DUBLETTE_GLEICHER_BETRAG_TAGE, 30)
        self.assertEqual(self.gw.speichern({}, "x"), [])
        self.assertEqual(config.DUBLETTE_GLEICHER_BETRAG_TAGE, 45)
        self.assertEqual(config.KONFIGURATION["leitstand_abweichungen"], {})

    def test_aenderung_von_aussen_wird_uebernommen(self):
        """Ein anderer Prozess (z. B. zweiter Worker) hat gespeichert: aktualisieren() übernimmt es."""
        from datetime import datetime, timezone
        self.fake.zeile = {"wert": {"abweichungen": {"freigabe.skonto_knapp_tage": 7}, "von": "anderer"},
                           "geaendert_am": datetime.now(timezone.utc)}
        self.gw.aktualisieren()
        self.assertEqual(config.SKONTO_KNAPP_TAGE, 7)
        self.assertEqual(config.KONFIGURATION["leitstand_von"], "anderer")

    def test_ungueltiger_db_stand_faellt_auf_datei_zurueck(self):
        from datetime import datetime, timezone
        self.fake.zeile = {"wert": {"abweichungen": {"freigabe.skonto_knapp_tage": -1}}, "geaendert_am": datetime.now(timezone.utc)}
        self.gw.aktualisieren()
        self.assertEqual(config.SKONTO_KNAPP_TAGE, 4)
        self.assertTrue(self.gw.fehler_zuletzt())


if __name__ == "__main__":
    unittest.main()

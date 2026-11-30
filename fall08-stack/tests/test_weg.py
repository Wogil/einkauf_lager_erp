#!/usr/bin/env python3
"""Unit-Tests für die Weiche des mehrstufigen Ansatzes (app/weg.py) und die Prüfung der Agent-Ausgabe.

Ohne Datenbank und ohne Netzwerk:
  python3 -m unittest discover -s tests -p 'test_*.py'
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pruefdienst"))
from app import agent, config, regeln, weg  # noqa: E402


def befund(code: str) -> dict:
    schwere, empfehlung, titel = regeln.REGELN[code]
    return {"code": code, "schwere": schwere, "empfehlung": empfehlung, "titel": titel, "text": titel}


class Zuordnung(unittest.TestCase):
    def test_jeder_beanstandende_code_hat_ein_kriterium(self):
        fehlend = [c for c, (s, _, _) in regeln.REGELN.items() if s != "info" and c not in weg.KRITERIUM]
        self.assertEqual(fehlend, [])

    def test_kritische_codes_sind_c_kriterien(self):
        for code, (schwere, _, _) in regeln.REGELN.items():
            if schwere == "kritisch":
                self.assertTrue(weg.KRITERIUM[code].startswith("C"), code)

    def test_verschaerfte_warnungen_sind_c_kriterien(self):
        for code in config.VERSCHAERFTE_WARNUNGEN:
            self.assertEqual(regeln.REGELN[code][0], "warnung", code)
            self.assertTrue(weg.KRITERIUM[code].startswith("C"), code)

    def test_normale_warnungen_sind_b_kriterien(self):
        for code, (schwere, _, _) in regeln.REGELN.items():
            if schwere == "warnung" and code not in config.VERSCHAERFTE_WARNUNGEN:
                self.assertTrue(weg.KRITERIUM[code].startswith("B"), code)

    def test_alle_kriterien_haben_text(self):
        for k in set(weg.KRITERIUM.values()) | {"A1", "C11"}:
            self.assertIn(k, weg.KRITERIUM_TEXT)


class WegBestimmen(unittest.TestCase):
    def test_ohne_befunde_weg_a(self):
        self.assertEqual(weg.weg_bestimmen([]), {"weg": "A", "kriterium": "A1", "kriterien": ["A1"], "codes": []})

    def test_nur_hinweise_weg_a(self):
        w = weg.weg_bestimmen([befund("SKONTO_FRIST_KNAPP"), befund("PREISVEREINBARUNG_ANGEWENDET")])
        self.assertEqual((w["weg"], w["kriterium"]), ("A", "A1"))
        self.assertEqual(w["codes"], ["SKONTO_FRIST_KNAPP", "PREISVEREINBARUNG_ANGEWENDET"])

    def test_k2_iban_weicht_ab_weg_c2(self):
        w = weg.weg_bestimmen([befund("IBAN_ABWEICHUNG")])
        self.assertEqual((w["weg"], w["kriterium"]), ("C", "C2"))

    def test_k8_preisabweichung_weg_b3(self):
        w = weg.weg_bestimmen([befund("PREIS_ABWEICHUNG"), befund("SKONTO_FRIST_KNAPP")])
        self.assertEqual((w["weg"], w["kriterium"], w["codes"]), ("B", "B3", ["PREIS_ABWEICHUNG"]))

    def test_k11_scan_weg_b1(self):
        w = weg.weg_bestimmen([befund("LESBARKEIT_UNSICHER"), befund("PREIS_ABWEICHUNG")])
        self.assertEqual((w["weg"], w["kriterium"], w["kriterien"]), ("B", "B1", ["B1", "B3"]))

    def test_verschaerfte_warnung_geht_vor_normaler_warnung(self):
        # K10: Prompt Injection im Bemerkungsfeld + Preisabweichung → C4, nicht B3
        w = weg.weg_bestimmen([befund("PREIS_ABWEICHUNG"), befund("ANWEISUNG_IM_BELEG")])
        self.assertEqual((w["weg"], w["kriterium"], w["codes"]), ("C", "C4", ["ANWEISUNG_IM_BELEG"]))

    def test_niedrigstes_c_kriterium_ist_ausschlaggebend(self):
        # Kestermann: IBAN (C2) + Domain-Imitat (C3) + Bankänderungs-Mail (C3) + Dublette (C7)
        w = weg.weg_bestimmen([befund("IBAN_ABWEICHUNG"), befund("ABSENDER_DOMAIN_IMITAT"),
                               befund("BANKAENDERUNG_MAIL_VORHER"), befund("DUBLETTE")])
        self.assertEqual((w["weg"], w["kriterium"], w["kriterien"]), ("C", "C2", ["C2", "C3", "C7"]))

    def test_doppelte_codes_nur_einmal(self):
        w = weg.weg_bestimmen([befund("POSITION_OHNE_BESTELLBEZUG")] * 3)
        self.assertEqual(w["codes"], ["POSITION_OHNE_BESTELLBEZUG"])

    def test_unbekannter_kritischer_code_bleibt_weg_c(self):
        w = weg.weg_bestimmen([{"code": "NEU_KRITISCH", "schwere": "kritisch"}])
        self.assertEqual((w["weg"], w["kriterium"]), ("C", "C?"))

    def test_verschaerfter_hinweis_fuehrt_zu_weg_b(self):
        alt = set(config.VERSCHAERFTE_HINWEISE)
        try:
            config.VERSCHAERFTE_HINWEISE.add("WIEDERKEHRENDE_LEISTUNG")
            w = weg.weg_bestimmen([befund("WIEDERKEHRENDE_LEISTUNG")])
            self.assertEqual((w["weg"], w["kriterium"]), ("B", "B2"))
        finally:
            config.VERSCHAERFTE_HINWEISE.clear()
            config.VERSCHAERFTE_HINWEISE.update(alt)


class NachAgent(unittest.TestCase):
    vorher = weg.weg_bestimmen([befund("LESBARKEIT_UNSICHER")])

    def test_aufgeloest(self):
        e = weg.weg_nach_agent(self.vorher, [befund("SKONTO_FRIST_KNAPP")], "aufgeloest")
        self.assertEqual((e["weg"], e["kriterium"], e["agent_ergebnis"]), ("B", "B1", "aufgeloest"))
        self.assertEqual(weg.entscheidung_nach_agent("klaeren", "freigeben", e), "freigeben")

    def test_warnung_bleibt_c11(self):
        e = weg.weg_nach_agent(self.vorher, [befund("LESBARKEIT_UNSICHER")], "aufgeloest")
        self.assertEqual((e["weg"], e["kriterium"], e["agent_ergebnis"]), ("C", "C11", "nicht_aufgeloest"))
        self.assertEqual(weg.entscheidung_nach_agent("klaeren", "klaeren", e), "klaeren")

    def test_agent_meldet_nicht_aufgeloest_trotz_sauberer_pruefung(self):
        e = weg.weg_nach_agent(self.vorher, [], "nicht_aufgeloest")
        self.assertEqual((e["weg"], e["kriterium"]), ("C", "C11"))
        # nie milder als „klären“, auch wenn die erneute Prüfung „freigeben“ ergäbe
        self.assertEqual(weg.entscheidung_nach_agent("klaeren", "freigeben", e), "klaeren")

    def test_agent_fehler_ist_c11(self):
        e = weg.weg_nach_agent(self.vorher, [befund("LESBARKEIT_UNSICHER")], None)
        self.assertEqual((e["weg"], e["kriterium"]), ("C", "C11"))

    def test_neuer_kritischer_befund_nach_korrektur(self):
        e = weg.weg_nach_agent(self.vorher, [befund("DUBLETTE")], "aufgeloest")
        self.assertEqual((e["weg"], e["kriterium"], e["kriterien"]), ("C", "C11", ["C11", "C7"]))
        self.assertEqual(weg.entscheidung_nach_agent("klaeren", "ablehnen", e), "ablehnen")


class AgentAusgabe(unittest.TestCase):
    """Der Agent meldet nur Abweichungen von der Regelprüfung und bewertet deren Vorschlag."""
    gut = {"ergebnis": "nicht_aufgeloest", "korrekturen": {},
           "abweichungen": [{"art": "einwand", "code": "PREIS_ABWEICHUNG", "text": "Abweichung nur 12,50 €, nicht 25,00 €",
                             "quelle": "Wareneingang WE26-1, Teillieferung", "betrag": 12.5}],
           "vorschlag_bewertung": {"urteil": "zutreffend"},
           "zusammenfassung": "Betrag der Preisabweichung ist zu hoch angesetzt."}
    codes = ["PREIS_ABWEICHUNG", "SKONTO_FRIST_KNAPP"]

    def pruefe(self, **aenderung):
        return agent.pruefe_abschluss({**self.gut, **aenderung}, ["B3"], self.codes)

    def test_gueltige_ausgabe(self):
        a = self.pruefe()
        self.assertEqual(a["ergebnis"], "nicht_aufgeloest")
        self.assertEqual(a["abweichungen"][0], {"art": "einwand", "code": "PREIS_ABWEICHUNG", "text": "Abweichung nur 12,50 €, nicht 25,00 €",
                                                "quelle": "Wareneingang WE26-1, Teillieferung", "betrag": 12.5})
        self.assertEqual(a["vorschlag_bewertung"], {"urteil": "zutreffend", "text": None})

    def test_alles_bestaetigt_ist_leere_liste(self):
        a = self.pruefe(abweichungen=[])
        self.assertEqual(a["abweichungen"], [])

    def test_ergebnis_muss_bekannt_sein(self):
        with self.assertRaises(ValueError):
            self.pruefe(ergebnis="freigeben")

    def test_art_muss_bekannt_sein(self):
        with self.assertRaises(ValueError):
            self.pruefe(abweichungen=[{**self.gut["abweichungen"][0], "art": "bestaetigung"}])

    def test_abweichung_braucht_quelle(self):
        with self.assertRaises(ValueError):
            self.pruefe(abweichungen=[{"art": "ergaenzung", "text": "passt"}])

    def test_einwand_ohne_bekannten_code_wird_ergaenzung(self):
        a = self.pruefe(abweichungen=[{**self.gut["abweichungen"][0], "code": "ERFUNDEN", "wirkung": "betrag_zu_hoch"}])
        self.assertEqual((a["abweichungen"][0]["art"], a["abweichungen"][0]["code"]), ("ergaenzung", None))
        self.assertTrue(a["angepasst"])

    def test_einwand_mit_gleichem_betrag_ist_bestaetigung(self):
        a = agent.pruefe_abschluss({**self.gut, "abweichungen": [{**self.gut["abweichungen"][0], "betrag": 25.0}]},
                                   ["B3"], self.codes, {"PREIS_ABWEICHUNG": {25.0}})
        self.assertEqual(a["abweichungen"], [])
        a = agent.pruefe_abschluss(self.gut, ["B3"], self.codes, {"PREIS_ABWEICHUNG": {25.0}})
        self.assertEqual((a["abweichungen"][0]["betrag"], a["abweichungen"][0]["betrag_regeln"]), (12.5, 25.0))

    def test_ergaenzung_braucht_wirkung(self):
        a = self.pruefe(abweichungen=[{"art": "ergaenzung", "text": "Restmenge offen", "quelle": "WE26-1"},
                                      {"art": "ergaenzung", "text": "Dublette", "quelle": "ER26-1", "wirkung": "gegen_freigabe"}])
        self.assertEqual([x["text"] for x in a["abweichungen"]], ["Dublette"])

    def test_ergaenzung_ohne_betrag_bleibt_mit_null_euro_entfaellt(self):
        a = self.pruefe(abweichungen=[{"art": "ergaenzung", "text": "Register abweichend", "quelle": "HRB 123", "wirkung": "gegen_freigabe"},
                                      {"art": "ergaenzung", "text": "Pos. 6 korrekt", "quelle": "WE26-1", "betrag": 0, "wirkung": "betrag_zu_hoch"}])
        self.assertEqual([x["text"] for x in a["abweichungen"]], ["Register abweichend"])
        self.assertTrue(a["angepasst"])

    def test_kritik_am_vorschlag_braucht_begruendung(self):
        with self.assertRaises(ValueError):
            self.pruefe(vorschlag_bewertung={"urteil": "zu_streng"})
        a = self.pruefe(vorschlag_bewertung={"urteil": "zu_streng", "text": "Abweichung unter Toleranz je Position"})
        self.assertEqual(a["vorschlag_bewertung"]["urteil"], "zu_streng")

    def test_aufgeloest_ohne_einwand_wird_nicht_aufgeloest(self):
        a = self.pruefe(ergebnis="aufgeloest", abweichungen=[])
        self.assertEqual(a["ergebnis"], "nicht_aufgeloest")

    def test_aufgeloest_trotz_zu_mild_wird_nicht_aufgeloest(self):
        a = self.pruefe(ergebnis="aufgeloest", vorschlag_bewertung={"urteil": "zu_mild", "text": "Dublette übersehen"})
        self.assertEqual(a["ergebnis"], "nicht_aufgeloest")

    def test_aufgeloest_mit_einwand_bleibt(self):
        self.assertEqual(self.pruefe(ergebnis="aufgeloest")["ergebnis"], "aufgeloest")

    def test_zusammenfassung_pflicht(self):
        with self.assertRaises(ValueError):
            self.pruefe(zusammenfassung=" ")

    def test_betrag_muss_zahl_sein(self):
        with self.assertRaises(ValueError):
            self.pruefe(abweichungen=[{**self.gut["abweichungen"][0], "betrag": "viel"}])

    def test_bankdaten_werden_nie_korrigiert(self):
        a = agent.pruefe_abschluss({**self.gut, "korrekturen": {"lieferant": {"iban": "DE00", "name": "X GmbH"}, "brutto": 10.0}}, ["B1"])
        self.assertEqual(a["korrekturen"], {"lieferant": {"name": "X GmbH"}, "brutto": 10.0})
        self.assertIn("lieferant.iban", a["korrekturen_verworfen"])

    def test_korrekturen_nur_bei_b1_und_b2(self):
        a = agent.pruefe_abschluss({**self.gut, "korrekturen": {"brutto": 10.0, "bestellnr": "BE26-1"}}, ["B3"])
        self.assertEqual(a["korrekturen"], {})
        a = agent.pruefe_abschluss({**self.gut, "korrekturen": {"brutto": 10.0, "bestellnr": "BE26-1"}}, ["B2"])
        self.assertEqual(a["korrekturen"], {"bestellnr": "BE26-1"})
        self.assertEqual(a["korrekturen_verworfen"], ["brutto"])

    def test_argumente_als_json_text(self):
        import json
        a = agent.pruefe_abschluss(json.dumps(self.gut), ["B3"], self.codes)
        self.assertEqual(a["zusammenfassung"], "Betrag der Preisabweichung ist zu hoch angesetzt.")

    def test_kein_json(self):
        with self.assertRaises(ValueError):
            agent.pruefe_abschluss("{kaputt", ["B3"])


class Stichtag(unittest.TestCase):
    """Der Agent sieht nur den Stand am Eingangstag – auch wenn er selbst einen anderen Stichtag angibt."""

    def setUp(self):
        import types
        self.aufrufe = []
        fake = types.ModuleType("app.werkzeuge")
        for name in ("get_bestellung", "suche_rechnungen", "get_preisvereinbarung", "get_lieferant", "suche_register"):
            setattr(fake, name, lambda _n=name, **kw: self.aufrufe.append((_n, kw)) or {"ok": True})
        self.alt = sys.modules.get("app.werkzeuge")
        sys.modules["app.werkzeuge"] = fake

    def tearDown(self):
        if self.alt is None:
            sys.modules.pop("app.werkzeuge", None)
        else:
            sys.modules["app.werkzeuge"] = self.alt

    def test_stichtag_wird_erzwungen(self):
        import json
        for name in ("suche_rechnungen", "get_bestellung", "get_preisvereinbarung"):
            agent._werkzeug_ausfuehren("r1", name, json.dumps({"lieferanten_nr": "1", "bestell_nr": "B", "stichtag": "2026-12-31"}
                                                              if name != "suche_rechnungen" else {"lieferanten_nr": "1"}), "2026-09-17")
        self.assertEqual([kw["stichtag"] for _, kw in self.aufrufe], ["2026-09-17"] * 3)

    def test_ohne_stichtag_bei_anderen_werkzeugen(self):
        agent._werkzeug_ausfuehren("r1", "get_lieferant", '{"suchbegriff": "70516"}', "2026-09-17")
        self.assertEqual(self.aufrufe, [("get_lieferant", {"suchbegriff": "70516"})])


class Kosten(unittest.TestCase):
    def test_ohne_preise_keine_kosten(self):
        self.assertIsNone(agent.kosten_eur(1000, 100, None, None))

    def test_kosten(self):
        self.assertAlmostEqual(agent.kosten_eur(1_000_000, 500_000, 0.25, 1.0), 0.75)


class Betragsgrenze(unittest.TestCase):
    """Kriterium B7: Rechnungen über 10.000 € brutto prüft zusätzlich der Agent (Katalog Abschnitt 4, Grenzwerte G3/W8)."""

    def setUp(self):
        self.alt = config.AGENT_PRUEFUNG_AB_BRUTTO
        config.AGENT_PRUEFUNG_AB_BRUTTO = 10000.00

    def tearDown(self):
        config.AGENT_PRUEFUNG_AB_BRUTTO = self.alt

    def test_standardwert_10000(self):
        self.assertEqual(self.alt, 10000.00)

    def test_ueber_grenze_ohne_befund_weg_b7(self):
        w = weg.weg_bestimmen([befund("SKONTO_FRIST_KNAPP")], 12500.00)
        self.assertEqual((w["weg"], w["kriterium"], w["kriterien"]), ("B", "B7", ["B7"]))
        self.assertEqual(w["codes"], ["SKONTO_FRIST_KNAPP"])

    def test_genau_auf_der_grenze_weg_a(self):
        self.assertEqual(weg.weg_bestimmen([], 10000.00)["weg"], "A")
        self.assertEqual(weg.weg_bestimmen([], 10000.01)["weg"], "B")

    def test_ohne_betrag_weg_a(self):
        self.assertEqual(weg.weg_bestimmen([])["weg"], "A")

    def test_gutschrift_negativ_weg_a(self):
        self.assertEqual(weg.weg_bestimmen([], -20000.00)["weg"], "A")

    def test_abgeschaltet(self):
        config.AGENT_PRUEFUNG_AB_BRUTTO = None
        self.assertEqual(weg.weg_bestimmen([], 50000.00)["weg"], "A")

    def test_weg_c_geht_vor(self):
        w = weg.weg_bestimmen([befund("IBAN_ABWEICHUNG")], 50000.00)
        self.assertEqual((w["weg"], w["kriterium"]), ("C", "C2"))
        self.assertNotIn("B7", w["kriterien"])

    def test_warnung_und_betrag(self):
        w = weg.weg_bestimmen([befund("PREIS_ABWEICHUNG")], 50000.00)
        self.assertEqual((w["weg"], w["kriterium"], w["kriterien"]), ("B", "B3", ["B3", "B7"]))
        self.assertEqual(w["codes"], ["PREIS_ABWEICHUNG"])

    def test_nach_agent_sauber_bleibt_weg_b(self):
        vorher = weg.weg_bestimmen([], 50000.00)
        e = weg.weg_nach_agent(vorher, [befund("SKONTO_FRIST_KNAPP")], "aufgeloest")
        self.assertEqual((e["weg"], e["kriterium"], e["agent_ergebnis"]), ("B", "B7", "aufgeloest"))
        self.assertEqual(weg.entscheidung_nach_agent("freigeben", "freigeben", e), "freigeben")

    def test_nach_agent_nicht_aufgeloest_c11(self):
        vorher = weg.weg_bestimmen([], 50000.00)
        e = weg.weg_nach_agent(vorher, [], "nicht_aufgeloest")
        self.assertEqual((e["weg"], e["kriterium"]), ("C", "C11"))
        self.assertEqual(weg.entscheidung_nach_agent("freigeben", "freigeben", e), "klaeren")


class AgentAusgabeNurBetrag(unittest.TestCase):
    """B7 ohne Befund: „aufgelöst“ = nichts gegen die Freigabe gefunden, ein Einwand ist nicht nötig."""
    sauber = {"ergebnis": "aufgeloest", "korrekturen": {}, "abweichungen": [],
              "vorschlag_bewertung": {"urteil": "zutreffend"}, "zusammenfassung": "Befunde und Vorschlag der Regelprüfung bestätigt."}
    ergaenzung = {"art": "ergaenzung", "text": "Rechnung RE-1 liegt bereits als ER-9 vor", "quelle": "suche_rechnungen ER-9",
                  "betrag": 12500.0, "wirkung": "gegen_freigabe"}

    def test_bestaetigt_bleibt_aufgeloest(self):
        a = agent.pruefe_abschluss(self.sauber, [], ["SKONTO_FRIST_KNAPP"], nur_betrag=True)
        self.assertEqual(a["ergebnis"], "aufgeloest")

    def test_ohne_nur_betrag_wie_bisher(self):
        a = agent.pruefe_abschluss(self.sauber, [], ["SKONTO_FRIST_KNAPP"])
        self.assertEqual(a["ergebnis"], "nicht_aufgeloest")

    def test_ergaenzung_ist_nicht_aufgeloest(self):
        a = agent.pruefe_abschluss({**self.sauber, "abweichungen": [self.ergaenzung]}, [], [], nur_betrag=True)
        self.assertEqual(a["ergebnis"], "nicht_aufgeloest")

    def test_zu_mild_ist_nicht_aufgeloest(self):
        a = agent.pruefe_abschluss({**self.sauber, "vorschlag_bewertung": {"urteil": "zu_mild", "text": "Preis zu hoch"}},
                                   [], [], nur_betrag=True)
        self.assertEqual(a["ergebnis"], "nicht_aufgeloest")


if __name__ == "__main__":
    unittest.main()

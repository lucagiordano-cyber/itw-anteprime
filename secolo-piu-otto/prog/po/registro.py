"""Registro locale (SQLite) di tutto quello che il programma ha visto, proposto e scritto.

- `registrate`: una riga per ogni incasso scritto in Fatture in Cloud. La chiave (codice transazione PayPal
  o impronta del bonifico) è PRIMARY KEY: lo stesso incasso non può essere registrato due volte.
- Si scrive riga per riga, subito dopo ogni scrittura riuscita in FIC (mai a fine giro).
"""
import json
import sqlite3
from datetime import date, datetime
from decimal import Decimal

SCHEMA = """
CREATE TABLE IF NOT EXISTS ordini (numero TEXT PRIMARY KEY, dati TEXT NOT NULL, aggiornato TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS movimenti (chiave TEXT PRIMARY KEY, sorgente TEXT NOT NULL, dati TEXT NOT NULL,
    primo_file TEXT, visto TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS chiavi (chiave TEXT PRIMARY KEY, sorgente TEXT NOT NULL, stato TEXT NOT NULL,
    lotto TEXT, aggiornato TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lotti (codice TEXT PRIMARY KEY, creato TEXT NOT NULL, stato TEXT NOT NULL,
    impronta TEXT NOT NULL, html TEXT, xlsx TEXT, file_letti TEXT);
CREATE TABLE IF NOT EXISTS righe (lotto TEXT NOT NULL, n INTEGER NOT NULL, dati TEXT NOT NULL,
    stato TEXT NOT NULL, PRIMARY KEY (lotto, n));
CREATE TABLE IF NOT EXISTS registrate (chiave TEXT PRIMARY KEY, sorgente TEXT NOT NULL, ordine TEXT, lotto TEXT,
    n INTEGER, data TEXT, lordo TEXT, fic_corrispettivo_id TEXT, commissione TEXT, fic_commissione_id TEXT,
    come TEXT NOT NULL, registrato TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ordini_usati (numero TEXT PRIMARY KEY, chiave TEXT NOT NULL, come TEXT NOT NULL,
    quando TEXT NOT NULL);
"""

# stati di una chiave (incasso PayPal o bonifico)
# ALTRO = bonifico in entrata non legato a ordini: si riguarda nei giri dopo (l'ordine può arrivare in ritardo
# nell'export) finché ha meno di `giorni_bonifico` giorni, poi si chiude da solo.
IN_LISTA, APERTA, REGISTRATA, CHIUSA, ALTRO = "in_lista", "aperta", "registrata", "chiusa", "altro"


def _json(o):
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    if isinstance(o, Decimal):
        return str(o)
    raise TypeError(type(o))


def dumps(d):
    return json.dumps(d, default=_json, ensure_ascii=False, sort_keys=True)


def ora():
    return datetime.now().isoformat(timespec="seconds")


class Registro:
    def __init__(self, percorso):
        self.db = sqlite3.connect(percorso)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA secure_delete=ON")   # quello che si cancella non resta leggibile nel file
        self.db.executescript(SCHEMA)
        self.db.commit()

    def chiudi(self):
        self.db.close()

    # --- ordini e movimenti visti ---
    def salva_ordini(self, ordini):
        for o in ordini:
            self.db.execute("INSERT INTO ordini(numero,dati,aggiornato) VALUES(?,?,?) "
                            "ON CONFLICT(numero) DO UPDATE SET dati=excluded.dati, aggiornato=excluded.aggiornato",
                            (o["numero"], dumps(o), ora()))

    def ordini(self):
        from .base import euro, giorno
        out = []
        for r in self.db.execute("SELECT dati FROM ordini"):
            o = json.loads(r["dati"])
            o["data"] = giorno(o["data"])
            o["data_pagamento"] = giorno(o["data_pagamento"]) if o.get("data_pagamento") else None
            o["totale"] = euro(o["totale"])
            for a in o["articoli"]:
                a["totale"] = euro(a["totale"]) if a.get("totale") not in (None, "") else None
            out.append(o)
        return out

    def salva_movimento(self, chiave, sorgente, dati, file):
        nuovo = self.db.execute("SELECT 1 FROM movimenti WHERE chiave=?", (chiave,)).fetchone() is None
        if nuovo:
            self.db.execute("INSERT INTO movimenti(chiave,sorgente,dati,primo_file,visto) VALUES(?,?,?,?,?)",
                            (chiave, sorgente, dumps(dati), file, ora()))
        return nuovo

    def movimento(self, chiave):
        r = self.db.execute("SELECT sorgente, dati FROM movimenti WHERE chiave=?", (chiave,)).fetchone()
        return (r["sorgente"], json.loads(r["dati"])) if r else (None, None)

    # --- stato delle chiavi ---
    def stato(self, chiave):
        r = self.db.execute("SELECT stato, lotto FROM chiavi WHERE chiave=?", (chiave,)).fetchone()
        return (r["stato"], r["lotto"]) if r else (None, None)

    def imposta_stato(self, chiave, sorgente, stato, lotto):
        self.db.execute("INSERT INTO chiavi(chiave,sorgente,stato,lotto,aggiornato) VALUES(?,?,?,?,?) "
                        "ON CONFLICT(chiave) DO UPDATE SET stato=excluded.stato, lotto=excluded.lotto, "
                        "aggiornato=excluded.aggiornato", (chiave, sorgente, stato, lotto, ora()))

    def chiavi_da_riproporre(self):
        return [(r["chiave"], r["sorgente"], r["stato"]) for r in
                self.db.execute("SELECT chiave, sorgente, stato FROM chiavi WHERE stato IN (?,?,?) ORDER BY chiave",
                                (IN_LISTA, APERTA, ALTRO))]

    # --- ordini già abbinati a un incasso (registrato o chiuso da Fabrizia) ---
    def usa_ordine(self, numero, chiave, come):
        if numero:
            self.db.execute("INSERT OR IGNORE INTO ordini_usati(numero,chiave,come,quando) VALUES(?,?,?,?)",
                            (numero, chiave, come, ora()))

    def libera_ordine(self, chiave):
        self.db.execute("DELETE FROM ordini_usati WHERE chiave=?", (chiave,))

    def ordini_usati(self):
        return {r["numero"]: r["chiave"] for r in self.db.execute("SELECT numero, chiave FROM ordini_usati")}

    # --- lotti (liste da approvare) ---
    def nuovo_lotto(self, codice, impronta, righe, file_letti):
        for r in self.db.execute("SELECT codice FROM lotti WHERE stato='proposta'").fetchall():
            self.db.execute("UPDATE lotti SET stato='superata' WHERE codice=?", (r["codice"],))
        self.db.execute("INSERT INTO lotti(codice,creato,stato,impronta,file_letti) VALUES(?,?,?,?,?)",
                        (codice, ora(), "proposta", impronta, dumps(file_letti)))
        for r in righe:
            self.db.execute("INSERT INTO righe(lotto,n,dati,stato) VALUES(?,?,?,?)", (codice, r["n"], dumps(r), "proposta"))

    def lotto(self, codice):
        r = self.db.execute("SELECT * FROM lotti WHERE codice=?", (codice,)).fetchone()
        return dict(r) if r else None

    def ultimo_lotto(self):
        r = self.db.execute("SELECT * FROM lotti ORDER BY creato DESC, codice DESC LIMIT 1").fetchone()
        return dict(r) if r else None

    def righe_lotto(self, codice):
        return [dict(json.loads(r["dati"]), _stato=r["stato"])
                for r in self.db.execute("SELECT dati, stato FROM righe WHERE lotto=? ORDER BY n", (codice,))]

    def stato_riga(self, lotto, n, stato):
        self.db.execute("UPDATE righe SET stato=? WHERE lotto=? AND n=?", (stato, lotto, n))

    def stato_lotto(self, codice, stato, html=None, xlsx=None):
        self.db.execute("UPDATE lotti SET stato=? WHERE codice=?", (stato, codice))
        if html:
            self.db.execute("UPDATE lotti SET html=?, xlsx=? WHERE codice=?", (html, xlsx, codice))

    # --- incassi scritti in FIC ---
    def registrata(self, chiave):
        r = self.db.execute("SELECT * FROM registrate WHERE chiave=?", (chiave,)).fetchone()
        return dict(r) if r else None

    def segna_corrispettivo(self, riga, lotto, fic_id, come):
        """Subito dopo la scrittura del corrispettivo: da qui in poi quell'incasso non si riscrive più.
        Registro, stato della chiave e ordine usato si salvano insieme, in un colpo solo."""
        self.db.execute("INSERT INTO registrate(chiave,sorgente,ordine,lotto,n,data,lordo,fic_corrispettivo_id,"
                        "commissione,fic_commissione_id,come,registrato) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                        (riga["chiave"], riga["sorgente"], riga.get("ordine"), lotto, riga["n"], riga["data"],
                         str(riga["lordo"]), str(fic_id), str(riga.get("commissione") or "0"), None, come, ora()))
        self.imposta_stato(riga["chiave"], riga["sorgente"], REGISTRATA, lotto)
        self.usa_ordine(riga.get("ordine"), riga["chiave"], "registrato")
        self.stato_riga(lotto, riga["n"], "registrata")
        self.db.commit()

    def commissioni_in_sospeso(self):
        return [dict(r) for r in self.db.execute(
            "SELECT * FROM registrate WHERE sorgente='paypal' AND fic_commissione_id IS NULL AND CAST(commissione AS REAL) > 0")]

    def segna_commissione(self, chiave, fic_id):
        self.db.execute("UPDATE registrate SET fic_commissione_id=? WHERE chiave=?", (str(fic_id), chiave))
        self.db.commit()

    def registrate_lotto(self, lotto):
        return [dict(r) for r in self.db.execute("SELECT * FROM registrate WHERE lotto=? ORDER BY n", (lotto,))]

    def togli_registrata(self, chiave):
        self.db.execute("DELETE FROM registrate WHERE chiave=?", (chiave,))

    def tutte_registrate(self):
        return [dict(r) for r in self.db.execute("SELECT * FROM registrate")]

    def salva(self):
        self.db.commit()

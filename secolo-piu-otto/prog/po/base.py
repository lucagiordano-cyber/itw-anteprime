"""Pezzi comuni: errori che fermano il giro, numeri e date all'italiana, nomi, lettura file CSV/XLSX.

Regola: niente indovinare. Un numero, una data o un'intestazione che non si capisce ferma il giro
con un messaggio chiaro (FormatoErrore), mai un valore di ripiego.
"""
import csv
import hashlib
import io
import json
import os
import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

QUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class FormatoErrore(Exception):
    """Un file non è come ce lo aspettiamo: il giro si ferma, niente viene scritto."""


class FICErrore(Exception):
    """Fatture in Cloud ha risposto male o non ha risposto: il giro si ferma e dice dove."""

    def __init__(self, messaggio, codice=None):
        super().__init__(messaggio)
        self.codice = codice


class ApprovazioneErrore(Exception):
    """La lista approvata non torna con quella proposta: non si registra niente."""


# ---------- cartella di lavoro ----------

def cartella_non_sicura(base):
    """Motivo per cui la cartella di lavoro non va bene per dati veri, o None.
    I dati degli abbonati non devono finire nel vault, in un repository git (anche sopra) o in una cartella sincronizzata."""
    vera = os.path.realpath(base)
    vault = os.path.realpath(os.path.expanduser("~/Desktop/CLAUDE MEDIA/SECONDO-CERVELLO"))
    if vera.startswith(vault):
        return "è dentro il vault (si salva da solo su GitHub)"
    p = vera
    while True:
        if os.path.exists(os.path.join(p, ".git")):
            return f"è dentro un repository git ({p})"
        su = os.path.dirname(p)
        if su == p:
            break
        p = su
    for pezzo in ("/Library/Mobile Documents/", "/Library/CloudStorage/", "/Dropbox/", "/iCloud"):
        if pezzo in vera + "/":
            return "è in una cartella sincronizzata (iCloud, Google Drive, Dropbox)"
    return None


# ---------- configurazione ----------

def carica_config(cartella_lavoro=None):
    """config.json del programma, con sopra (se c'è) il config.json della cartella di lavoro."""
    with open(os.path.join(QUI, "config.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    if cartella_lavoro:
        locale = os.path.join(cartella_lavoro, "config.json")
        if os.path.exists(locale):
            with open(locale, encoding="utf-8") as f:
                _unisci(cfg, json.load(f))
    return cfg


def _unisci(base, sopra):
    for k, v in sopra.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _unisci(base[k], v)
        else:
            base[k] = v


# ---------- numeri e date ----------

CENT = Decimal("0.01")


def euro(v):
    """'3,50' · '1.234,56' · '-0,47' · '3.50' · 3.5 -> Decimal. Formati ambigui fermano il giro."""
    if isinstance(v, Decimal):
        return v.quantize(CENT, ROUND_HALF_UP)
    if isinstance(v, (int, float)):
        return Decimal(str(v)).quantize(CENT, ROUND_HALF_UP)
    s = str(v or "").strip().replace("€", "").replace(" ", "").replace(" ", "")
    if s == "":
        raise FormatoErrore("importo vuoto")
    if s.endswith("-") or s.endswith("+"):
        raise FormatoErrore(f"importo col segno in fondo, non lo interpreto: {v!r}")
    neg = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = s.strip("-()+")
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        if s.count(",") > 1 or len(s.split(",")[-1]) == 3:
            raise FormatoErrore(f"importo non chiaro (virgola delle migliaia o dei decimali?): {v!r}")
        s = s.replace(",", ".")
    elif "." in s:
        dec = s.split(".")[-1]
        if s.count(".") > 1 or len(dec) == 3:
            raise FormatoErrore(f"importo non chiaro (punto delle migliaia o dei decimali?): {v!r}")
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise FormatoErrore(f"importo non leggibile: {v!r}")
    return (-d if neg else d).quantize(CENT, ROUND_HALF_UP)


def giorno(v):
    """'23/11/2026' · '2026-11-23' · '2026-11-23 10:15:02' · datetime -> date."""
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v or "").strip()
    if not s:
        raise FormatoErrore("data vuota")
    s = s.split(" ")[0].split("T")[0]
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise FormatoErrore(f"data non leggibile: {v!r}")


def fmt_euro(d):
    d = Decimal(d).quantize(CENT, ROUND_HALF_UP)
    s = f"{abs(d):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("-" if d < 0 else "") + "€ " + s


def fmt_data(d):
    return d.strftime("%d/%m/%Y") if d else ""


def scorporo(lordo, iva):
    """Lordo IVA compresa -> (netto, iva) arrotondati al centesimo, netto + iva = lordo."""
    lordo = euro(lordo)
    netto = (lordo / (Decimal(100) + Decimal(iva)) * 100).quantize(CENT, ROUND_HALF_UP)
    return netto, lordo - netto


# ---------- nomi ----------

PAROLE_VUOTE = {"DI", "DE", "DA", "DEL", "DELLA", "DELLO", "DEI", "LA", "LO", "LE", "IL", "E", "SIG", "SIGRA", "DOTT",
                "SRL", "SRLS", "SPA", "SNC", "SAS", "SS", "S", "R", "L", "SOCIETA"}


def parole_nome(s):
    """'Rossi, Mario' -> {'ROSSI', 'MARIO'} (senza accenti, senza parole vuote)."""
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().upper()
    return {p for p in re.findall(r"[A-Z0-9]{2,}", s.replace("'", " ")) if p not in PAROLE_VUOTE}


def chiave_breve(*parti):
    return hashlib.sha1("|".join(str(p) for p in parti).encode()).hexdigest()[:10]


def impronta_file(percorso):
    h = hashlib.sha256()
    with open(percorso, "rb") as f:
        for blocco in iter(lambda: f.read(65536), b""):
            h.update(blocco)
    return h.hexdigest()


# ---------- lettura file ----------

def semplifica(intestazione):
    s = unicodedata.normalize("NFKD", str(intestazione or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def leggi_tabella(percorso):
    """CSV (virgola, punto e virgola o tab; UTF-8 con o senza BOM, o Latin-1) o XLSX -> (intestazioni, righe dict)."""
    est = os.path.splitext(percorso)[1].lower()
    if est in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(percorso, read_only=True, data_only=True)
        ws = wb.worksheets[0]
        righe = [list(r) for r in ws.iter_rows(values_only=True)]
        wb.close()
    elif est in (".csv", ".txt"):
        grezzo = open(percorso, "rb").read()
        try:
            testo = grezzo.decode("utf-8-sig")
        except UnicodeDecodeError:
            testo = grezzo.decode("latin-1")
        prima = testo.splitlines()[0] if testo.strip() else ""
        sep = max([",", ";", "\t"], key=prima.count)
        righe = list(csv.reader(io.StringIO(testo), delimiter=sep))
    else:
        raise FormatoErrore(f"tipo di file non gestito: {os.path.basename(percorso)} (servono CSV o XLSX)")
    righe = [r for r in righe if any(str(c or "").strip() for c in r)]
    if not righe:
        raise FormatoErrore(f"file vuoto: {os.path.basename(percorso)}")
    intest = [str(c or "").strip() for c in righe[0]]
    out = []
    for n, r in enumerate(righe[1:], start=2):
        if est in (".csv", ".txt") and len(r) < len(intest):
            raise FormatoErrore(f"{os.path.basename(percorso)} riga {n}: {len(r)} colonne invece di {len(intest)}. "
                                f"File scaricato a metà o rovinato: mi fermo.")
        r = list(r) + [""] * (len(intest) - len(r))
        d = {intest[i]: r[i] for i in range(len(intest))}
        d["_riga"] = n
        out.append(d)
    return intest, out


def trova_colonne(intest, alias, obbligatorie, nome_file):
    """Associa i nomi logici alle colonne vere. Una colonna obbligatoria che manca ferma il giro."""
    semp = {semplifica(h): h for h in intest}
    mappa = {}
    for logico, nomi in alias.items():
        for n in nomi:
            if semplifica(n) in semp:
                mappa[logico] = semp[semplifica(n)]
                break
    mancano = [c for c in obbligatorie if c not in mappa]
    if mancano:
        raise FormatoErrore(
            f"{nome_file}: mancano le colonne {', '.join(mancano)}. Il formato del file è cambiato o non è il file giusto: "
            f"mi fermo senza toccare niente. Colonne trovate: {', '.join(intest[:25])}")
    return mappa

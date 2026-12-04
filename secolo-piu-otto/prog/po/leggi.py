"""Lettura dei tre file di Fabrizia: report PayPal, export ordini del gestionale, estratto bonifici BPM.

Ogni lettore controlla il formato e si ferma (FormatoErrore) se qualcosa non torna: colonne mancanti,
numeri o date illeggibili, lordo + commissione diverso dal netto, stato d'ordine sconosciuto.
"""
import os
import re
from collections import OrderedDict
from decimal import Decimal

from .base import FormatoErrore, euro, giorno, leggi_tabella, semplifica, trova_colonne, chiave_breve

# ---------- PayPal: report «Attività» scaricato in CSV (italiano o inglese) ----------
ALIAS_PAYPAL = {
    "data": ["Data", "Date"],
    "ora": ["Ora", "Time"],
    "nome": ["Nome", "Name"],
    "tipo": ["Tipo", "Type", "Descrizione", "Description"],
    "stato": ["Stato", "Status"],
    "valuta": ["Valuta", "Currency"],
    "lordo": ["Lordo", "Gross"],
    "tariffa": ["Tariffa", "Commissione", "Fee"],
    "netto": ["Netto", "Net"],
    "email": ["Indirizzo email mittente", "From Email Address"],
    "codice": ["Codice transazione", "ID transazione", "Transaction ID"],
    "codice_rif": ["Codice transazione di riferimento", "Reference Txn ID"],
    "numero_fattura": ["Numero fattura", "Invoice Number"],
    "oggetto": ["Titolo oggetto", "Item Title"],
    "impatto": ["Impatto sul saldo", "Balance Impact"],
}
OBBL_PAYPAL = ["data", "nome", "tipo", "lordo", "tariffa", "netto", "codice"]

# ---------- Ordini del gestionale del sito (formato da fissare nella call di avvio) ----------
ALIAS_ORDINI = {
    "numero": ["Numero ordine", "N. ordine", "ID ordine", "Ordine", "Ordine n.", "Ordine n", "Order #", "Order ID", "Order Number"],
    "data": ["Data ordine", "Data", "Order Date"],
    "data_pagamento": ["Data pagamento", "Paid Date", "Data completamento", "Completed Date"],
    "stato": ["Stato ordine", "Stato", "Order Status"],
    "nome": ["Nome (fatturazione)", "Nome", "Billing First Name"],
    "cognome": ["Cognome (fatturazione)", "Cognome", "Billing Last Name"],
    "cliente": ["Cliente", "Nome cliente", "Customer"],
    "email": ["Email (fatturazione)", "Email", "E-mail", "Billing Email"],
    "azienda": ["Azienda (fatturazione)", "Azienda", "Società", "Ragione sociale", "Billing Company"],
    "piva": ["Partita IVA", "P.IVA", "P. IVA", "VAT Number"],
    "metodo": ["Metodo di pagamento", "Pagamento", "Payment Method Title", "Payment Method"],
    "articolo": ["Articolo", "Prodotto", "Voce", "Nome articolo", "Item Name", "Product Name", "Prodotto/prodotti", "Product(s)"],
    "descrizione": ["Descrizione articolo", "Descrizione", "Item Meta"],
    "quantita": ["Quantità", "Qtà", "Quantity", "Qty", "Elementi venduti", "Items Sold"],
    "totale_articolo": ["Totale articolo", "Totale riga", "Item Total", "Line Total"],
    "totale": ["Totale ordine", "Totale", "Order Total", "Vendite nette", "Net Sales"],
}
OBBL_ORDINI = ["numero", "data", "stato", "totale", "articolo"]

# ---------- Bonifici Banco BPM (estratto YouBusiness, CSV col «;») ----------
ALIAS_BPM = {
    "data": ["Data contabile", "Data operazione", "Data"],
    "valuta_data": ["Data valuta"],
    "importo": ["Importo"],
    "divisa": ["Divisa"],
    "descrizione": ["Descrizione", "Causale"],
    "rapporto": ["Rapporto", "Conto"],
}
OBBL_BPM = ["data", "importo", "descrizione"]


def riconosci(percorso):
    """'paypal' | 'ordini' | 'bpm' dal contenuto (le intestazioni), mai dal nome del file."""
    intest, _ = leggi_tabella(percorso)
    s = {semplifica(h) for h in intest}
    if {"lordo", "tariffa", "netto"} <= s or {"gross", "fee", "net"} <= s:
        return "paypal"
    if "data contabile" in s or ("data valuta" in s and "importo" in s):
        return "bpm"
    if any(semplifica(a) in s for a in ALIAS_ORDINI["numero"]) and any(semplifica(a) in s for a in ALIAS_ORDINI["stato"]):
        return "ordini"
    raise FormatoErrore(f"non riconosco il file {os.path.basename(percorso)}: non è un report PayPal, un export ordini "
                        f"o un estratto BPM. Colonne: {', '.join(intest[:15])}")


def _testo(r, m, k):
    return str(r.get(m[k], "") or "").strip() if k in m else ""


def leggi_paypal(percorso, cfg):
    nome_file = os.path.basename(percorso)
    intest, righe = leggi_tabella(percorso)
    m = trova_colonne(intest, ALIAS_PAYPAL, OBBL_PAYPAL, nome_file)
    inglese = m["data"] == "Date"
    out, visti = [], set()
    for r in righe:
        if inglese and "/" in str(r[m["data"]]):
            raise FormatoErrore(f"{nome_file}: report PayPal in inglese con date «{r[m['data']]}»: giorno/mese o "
                                f"mese/giorno? Non indovino: scarica il report in italiano o con date AAAA-MM-GG.")
        try:
            lordo, tariffa, netto = euro(r[m["lordo"]]), euro(r[m["tariffa"]] or "0"), euro(r[m["netto"]])
            d = giorno(r[m["data"]])
        except FormatoErrore as e:
            raise FormatoErrore(f"{nome_file} riga {r['_riga']}: {e}")
        if lordo + tariffa != netto:
            raise FormatoErrore(f"{nome_file} riga {r['_riga']}: lordo {lordo} + commissione {tariffa} ≠ netto {netto}. "
                                f"Formato cambiato (segno della commissione?): mi fermo.")
        codice = _testo(r, m, "codice")
        if not re.fullmatch(r"[A-Z0-9]{17}", codice):
            raise FormatoErrore(f"{nome_file} riga {r['_riga']}: codice transazione «{codice}» non valido "
                                f"(PayPal usa 17 lettere e cifre). File tagliato o rovinato: mi fermo.")
        if codice in visti:
            raise FormatoErrore(f"{nome_file}: il codice transazione {codice} compare due volte nello stesso file")
        visti.add(codice)
        out.append({
            "codice": codice, "data": d, "ora": _testo(r, m, "ora"), "nome": _testo(r, m, "nome"),
            "tipo": _testo(r, m, "tipo"), "stato": _testo(r, m, "stato") if "stato" in m else "completata", "valuta": _testo(r, m, "valuta") or "EUR",
            "lordo": lordo, "tariffa": tariffa, "netto": netto, "email": _testo(r, m, "email").lower(),
            "codice_rif": _testo(r, m, "codice_rif"), "numero_fattura": _testo(r, m, "numero_fattura"),
            "oggetto": _testo(r, m, "oggetto"), "impatto": _testo(r, m, "impatto"), "riga": r["_riga"],
        })
    return out


def stato_ordine(testo, cfg, nome_file, riga):
    t = (testo or "").strip().lower()
    for gruppo, nomi in cfg["stati_ordine"].items():
        if t in [n.lower() for n in nomi]:
            return gruppo
    raise FormatoErrore(f"{nome_file} riga {riga}: stato ordine «{testo}» che non conosco. Mi fermo: va detto come "
                        f"trattarlo (aggiungerlo in config.json, stati_ordine).")


def leggi_ordini(percorso, cfg):
    """Raggruppa le righe per numero d'ordine (l'export può avere una riga per articolo)."""
    nome_file = os.path.basename(percorso)
    intest, righe = leggi_tabella(percorso)
    m = trova_colonne(intest, ALIAS_ORDINI, OBBL_ORDINI, nome_file)
    if "cliente" not in m and "nome" not in m and "cognome" not in m:
        raise FormatoErrore(f"{nome_file}: manca il nome del cliente (colonne Nome/Cognome o Cliente)")
    ordini = OrderedDict()
    for r in righe:
        num = _testo(r, m, "numero")
        if not num:
            raise FormatoErrore(f"{nome_file} riga {r['_riga']}: numero d'ordine vuoto")
        try:
            d = giorno(r[m["data"]])
            dp = giorno(r[m["data_pagamento"]]) if _testo(r, m, "data_pagamento") else None
            tot = euro(r[m["totale"]])
            qta = int(euro(_testo(r, m, "quantita") or "1"))
            tot_art = euro(r[m["totale_articolo"]]) if _testo(r, m, "totale_articolo") else None
        except (FormatoErrore, ValueError) as e:
            raise FormatoErrore(f"{nome_file} riga {r['_riga']}: {e}")
        nome = " ".join(x for x in (_testo(r, m, "nome"), _testo(r, m, "cognome")) if x) or _testo(r, m, "cliente")
        o = ordini.get(num)
        if o is None:
            o = ordini[num] = {
                "numero": num, "data": d, "data_pagamento": dp, "stato_testo": _testo(r, m, "stato"),
                "stato": stato_ordine(_testo(r, m, "stato"), cfg, nome_file, r["_riga"]),
                "nome": nome, "email": _testo(r, m, "email").lower(), "azienda": _testo(r, m, "azienda"),
                "piva": re.sub(r"\D", "", _testo(r, m, "piva")), "metodo": _testo(r, m, "metodo"),
                "totale": tot, "articoli": [], "riga": r["_riga"],
            }
        elif o["totale"] != tot or o["data"] != d:
            raise FormatoErrore(f"{nome_file} riga {r['_riga']}: l'ordine {num} ha totale o data diversi su righe diverse")
        o["articoli"].append({"nome": _testo(r, m, "articolo"), "descrizione": _testo(r, m, "descrizione"),
                              "quantita": qta, "totale": tot_art})
    return list(ordini.values())


def leggi_bpm(percorso, cfg):
    nome_file = os.path.basename(percorso)
    intest, righe = leggi_tabella(percorso)
    m = trova_colonne(intest, ALIAS_BPM, OBBL_BPM, nome_file)
    out = []
    for r in righe:
        try:
            d = giorno(r[m["data"]])
            imp = euro(r[m["importo"]])
        except FormatoErrore as e:
            raise FormatoErrore(f"{nome_file} riga {r['_riga']}: {e}")
        desc = _testo(r, m, "descrizione")
        divisa = _testo(r, m, "divisa") or "EUR"
        dv = _testo(r, m, "valuta_data")
        out.append({"data": d, "importo": imp, "descrizione": desc, "divisa": divisa, "riga": r["_riga"],
                    "chiave": "BPM-" + chiave_breve(d.isoformat(), dv, imp, desc, _testo(r, m, "rapporto"))})
    # Due righe identiche nello stesso estratto (stesso giorno, importo e causale) avrebbero la stessa chiave:
    # le numero, così nessuna si perde e nessuna si registra due volte.
    viste = {}
    for b in out:
        n = viste.get(b["chiave"], 0)
        viste[b["chiave"]] = n + 1
        if n:
            b["chiave"] += f"-{n + 1}"
    return out


def ordinante_bonifico(desc):
    """'BONIF. VS. FAVORE - BON.DA ROSSI MARIO - ABBONAMENTO ORDINE 1234' -> 'ROSSI MARIO'."""
    mm = re.search(r"BON\.?\s*DA\s+(.+?)\s+-\s+", desc + " - ", re.I) or re.search(r"\bDA\s+(.+?)\s+-\s+", desc + " - ", re.I)
    return mm.group(1).strip() if mm else ""

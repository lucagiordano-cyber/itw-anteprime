"""La lista «Da registrare»: una pagina da leggere (HTML) e il file da approvare (Excel, si apre anche in Google Fogli).

Come approva Fabrizia (Excel): cella B3 = SI. Colonna «Registra»: SI registro · NO non registro · vuoto resta aperta.
Per un dubbio che vuole registrare sceglie prima il «Tipo». Il programma rilegge il file e controlla che righe,
chiavi e importi siano gli stessi della lista proposta: se qualcosa è cambiato non registra niente.
"""
import html
import os

from .base import ApprovazioneErrore, euro, fmt_data, fmt_euro, giorno, semplifica
from .abbina import PRONTA, DUBBIO, NON_ABB, SOCIETA

ETICHETTE = {PRONTA: "Pronta", DUBBIO: "Dubbio", NON_ABB: "Non è un abbonamento", SOCIETA: "Società a fattura unica"}
COLONNE = ["N", "Esito", "Data", "Nome", "Ordine", "Voce", "Tipo (per i dubbi)", "IVA", "Lordo", "Commissione", "Netto",
           "Motivo", "Registra", "Chiave"]
RIGA_INTESTAZIONE = 6


def _voce_testo(r):
    return " + ".join(v["descrizione_fic"].replace("Incasso ", "") for v in r["voci"]) if r["voci"] else ""


def _iva_testo(r):
    return " + ".join(f"{v['iva']}%" for v in r["voci"]) if r["voci"] else ""


def approvata_nel_file(percorso):
    import openpyxl
    if not os.path.exists(percorso):
        return False
    wb = openpyxl.load_workbook(percorso, read_only=True, data_only=True)
    try:
        return e_si(wb["Da registrare"]["B3"].value)
    finally:
        wb.close()


def leggi_scelte(percorso):
    """Scelte già fatte da Fabrizia in una lista non ancora approvata: {chiave: (registra, tipo)}.
    Servono a non perderle quando un giro nuovo sostituisce la lista. None se il file non si legge."""
    import openpyxl
    try:
        wb = openpyxl.load_workbook(percorso, read_only=True, data_only=True)
        ws = wb["Da registrare"]
        out = {}
        for row in ws.iter_rows(min_row=RIGA_INTESTAZIONE + 1, values_only=True):
            if len(row) >= 14 and row[13]:
                out[str(row[13])] = (str(row[12] or "").strip().upper(), str(row[6] or "").strip())
        wb.close()
        return out
    except Exception:
        return None


def scrivi_xlsx(percorso, lotto, righe, cfg, precedenti=None):
    precedenti = precedenti or {}
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.worksheet.datavalidation import DataValidation
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Da registrare"
    ws["A1"] = "Più Otto · Da registrare · Secolo d'Italia"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"], ws["B2"] = "Lista", lotto
    ws["A3"], ws["B3"] = "Approvo (scrivi SI)", ""
    ws["A3"].font = Font(bold=True)
    ws["B3"].fill = PatternFill("solid", fgColor="FFF2CC")
    ws["A4"] = ("Colonna Registra: SI = registro in Fatture in Cloud · NO = non registro (ci pensi tu) · vuota = resta aperta "
                "e torna nella prossima lista. Per un dubbio da registrare scegli prima il Tipo.")
    for i, c in enumerate(COLONNE, start=1):
        cell = ws.cell(row=RIGA_INTESTAZIONE, column=i, value=c)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0F5F5A")
    da_approvare = [r for r in righe if r["esito"] in (PRONTA, DUBBIO)]
    for k, r in enumerate(da_approvare, start=RIGA_INTESTAZIONE + 1):
        registra, tipo = ("SI" if r["esito"] == PRONTA else ""), r.get("suggerito_testo", "")
        if r["chiave"] in precedenti:          # la scelta già fatta da Fabrizia sulla lista sostituita resta
            registra, tipo_prec = precedenti[r["chiave"]]
            tipo = tipo_prec if r["esito"] == DUBBIO else ""
        valori = [r["n"], ETICHETTE[r["esito"]], giorno(r["data"]).strftime("%d/%m/%Y"), r["nome"], r["ordine"],
                  _voce_testo(r), tipo, _iva_testo(r), float(euro(r["lordo"])),
                  float(euro(r["commissione"])), float(euro(r["netto"])), r["motivo"], registra, r["chiave"]]
        for i, v in enumerate(valori, start=1):
            c = ws.cell(row=k, column=i, value=v)
            if i in (9, 10, 11):
                c.number_format = '#,##0.00 "€"'
            if r["esito"] == DUBBIO:
                c.fill = PatternFill("solid", fgColor="FDE9E7")
    ultima = RIGA_INTESTAZIONE + max(len(da_approvare), 1)
    dv = DataValidation(type="list", formula1='"SI,NO"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"M{RIGA_INTESTAZIONE + 1}:M{ultima}")
    dv3 = DataValidation(type="list", formula1='"SI,NO"', allow_blank=True)
    ws.add_data_validation(dv3)
    dv3.add("B3")
    tipi = ",".join(v["chiave"] for v in cfg["voci"])
    dvt = DataValidation(type="list", formula1=f'"{tipi}"', allow_blank=True)
    ws.add_data_validation(dvt)
    dvt.add(f"G{RIGA_INTESTAZIONE + 1}:G{ultima}")
    for col, larg in zip("ABCDEFGHIJKLMN", (5, 12, 11, 24, 10, 26, 18, 7, 10, 12, 10, 60, 9, 22)):
        ws.column_dimensions[col].width = larg
    for row in ws.iter_rows(min_row=RIGA_INTESTAZIONE + 1, max_row=ultima, min_col=12, max_col=12):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = f"A{RIGA_INTESTAZIONE + 1}"
    info = wb.create_sheet("Solo da leggere")
    info.append(["Esito", "Data", "Nome", "Ordine", "Lordo", "Motivo"])
    for r in righe:
        if r["esito"] in (NON_ABB, SOCIETA):
            info.append([ETICHETTE[r["esito"]], giorno(r["data"]).strftime("%d/%m/%Y"), r["nome"], r["ordine"],
                         float(euro(r["lordo"])), r["motivo"]])
    wb.save(percorso)


def leggi_approvazione(percorso, lotto, righe_db, cfg):
    """-> (approvata: bool, decisioni {n: ('si', voce|None) | ('no', None) | ('aperta', None)})."""
    import openpyxl
    if not os.path.exists(percorso):
        raise ApprovazioneErrore(f"file di approvazione non trovato: {percorso}")
    wb = openpyxl.load_workbook(percorso, data_only=True)
    ws = wb["Da registrare"] if "Da registrare" in wb.sheetnames else None
    if ws is None:
        raise ApprovazioneErrore("nel file manca il foglio «Da registrare»")
    if str(ws["B2"].value or "").strip() != lotto:
        raise ApprovazioneErrore(f"il file è della lista {ws['B2'].value}, non della {lotto}")
    intest = [str(c.value or "").strip() for c in ws[RIGA_INTESTAZIONE]]
    if intest[:len(COLONNE)] != COLONNE:
        raise ApprovazioneErrore("le colonne del file sono state spostate o rinominate: non registro niente")
    approvata = e_si(ws["B3"].value)
    per_n = {r["n"]: r for r in righe_db if r["esito"] in (PRONTA, DUBBIO)}
    viste, decisioni, problemi = set(), {}, []
    for row in ws.iter_rows(min_row=RIGA_INTESTAZIONE + 1, values_only=True):
        if row[0] in (None, ""):
            continue
        try:
            n = int(row[0])
        except (TypeError, ValueError):
            raise ApprovazioneErrore(f"numero di riga non valido: {row[0]!r}")
        r = per_n.get(n)
        if r is None:
            raise ApprovazioneErrore(f"riga {n}: non è nella lista proposta")
        if n in viste:
            raise ApprovazioneErrore(f"la riga {n} compare due volte nel file: non so quale scelta vale. Non registro niente")
        try:
            uguale = str(row[13] or "") == r["chiave"] and euro(row[8]) == euro(r["lordo"])
        except Exception:
            uguale = False
        if not uguale:
            raise ApprovazioneErrore(f"riga {n}: codice o importo cambiati rispetto alla lista proposta. Non registro niente: "
                                     f"le correzioni si fanno con un nuovo giro")
        viste.add(n)
        scelta = str(row[12] or "").strip().upper()
        if r["esito"] == PRONTA and str(row[6] or "").strip():
            problemi.append(f"riga {n}: il Tipo si sceglie solo per i dubbi; per una riga pronta scrivi NO e registrala a mano")
        if e_si(scelta):
            if r["esito"] == PRONTA:
                decisioni[n] = ("si", None)
            else:
                voce = trova_voce(row[6], cfg)
                if not r.get("registrabile", True) or euro(r["lordo"]) <= 0:
                    problemi.append(f"riga {n}: {r['motivo']}. Questa riga non si registra dalla lista: va fatta a mano")
                elif voce is None:
                    problemi.append(f"riga {n} (dubbio): per registrarla scegli il Tipo")
                else:
                    decisioni[n] = ("si", voce)
        elif scelta in ("NO", "N"):
            decisioni[n] = ("no", None)
        elif scelta == "":
            decisioni[n] = ("aperta", None)
        else:
            problemi.append(f"riga {n}: in «Registra» c'è «{row[12]}», servono SI, NO o vuoto")
    mancano = set(per_n) - viste
    if mancano:
        raise ApprovazioneErrore(f"righe tolte dal file: {', '.join(str(x) for x in sorted(mancano))}. "
                                 f"Per non registrarle si scrive NO, non si cancellano")
    if problemi:
        raise ApprovazioneErrore("; ".join(problemi))
    return approvata, decisioni


def e_si(valore):
    """«SI», «Sì» (correttore di Mac e iPhone), «si», «ok»."""
    import unicodedata
    t = unicodedata.normalize("NFKD", str(valore or "")).encode("ascii", "ignore").decode().strip().upper()
    return t in ("SI", "S", "OK")


def trova_voce(testo, cfg):
    t = semplifica(testo)
    if not t:
        return None
    for v in cfg["voci"]:
        if t in (semplifica(v["chiave"]), semplifica(v["descrizione_fic"]), semplifica(v["descrizione_fic"].replace("Incasso ", ""))) \
                or t in [semplifica(p) for p in v["parole"]]:
            return v
    return None


# ---------- pagina da leggere ----------

CSS = """
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Inter,Arial,sans-serif;color:#1c1c28;margin:0;background:#f6f6f2}
main{max-width:1000px;margin:0 auto;padding:28px 20px 60px}
h1{font-size:22px;margin:0 0 4px} h2{font-size:16px;margin:28px 0 8px;border-bottom:2px solid #0f5f5a;padding-bottom:4px}
.sotto{color:#666;font-size:13px;margin-bottom:18px}
.box{display:flex;gap:10px;flex-wrap:wrap;margin:14px 0}
.b{background:#fff;border:1px solid #ddd;border-radius:10px;padding:10px 14px;min-width:130px}
.b strong{display:block;font-size:22px} .b span{font-size:12px;color:#555}
.b.ok strong{color:#0f5f5a} .b.dub strong{color:#b3261e}
table{border-collapse:collapse;width:100%;background:#fff;font-size:13px}
th{background:#0f5f5a;color:#fff;text-align:left;padding:6px 8px;font-weight:600}
td{border-bottom:1px solid #eee;padding:6px 8px;vertical-align:top} td.n{text-align:right;white-space:nowrap}
.app{background:#fff8e1;border:1px solid #e8c766;border-radius:10px;padding:12px 14px;margin:12px 0;font-size:14px}
.vuoto{color:#777;font-style:italic;font-size:13px} .ok{color:#0f5f5a} .ko{color:#b3261e}
.tab{overflow-x:auto;max-width:100%} .app,.sotto,h1{overflow-wrap:anywhere}
@media (max-width:600px){main{padding:16px 10px 40px} table{font-size:11.5px} th,td{padding:4px 5px}
.b{min-width:0;flex:1 1 40%} .b strong{font-size:19px}}
"""


def _t(x):
    return html.escape(str(x if x is not None else ""))


def _tabella(colonne, righe, numeriche=()):
    if not righe:
        return '<p class="vuoto">Nessuna.</p>'
    h = '<div class="tab"><table><tr>' + "".join(f"<th>{_t(c)}</th>" for c in colonne) + "</tr>"
    for r in righe:
        h += "<tr>" + "".join(f'<td class="{"n" if i in numeriche else ""}">{_t(v)}</td>' for i, v in enumerate(r)) + "</tr>"
    return h + "</table></div>"


def scrivi_html(percorso, lotto, righe, totali_file, altri_bonifici, note, nome_xlsx):
    pronte = [r for r in righe if r["esito"] == PRONTA]
    dubbi = [r for r in righe if r["esito"] == DUBBIO]
    attivare = [r for r in righe if r.get("attivare")]
    non_abb = [r for r in righe if r["esito"] == NON_ABB]
    soc = [r for r in righe if r["esito"] == SOCIETA]
    tot_l = sum(euro(r["lordo"]) for r in pronte)
    tot_c = sum(euro(r["commissione"]) for r in pronte)
    d = lambda r: fmt_data(giorno(r["data"]))
    h = f"""<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Più Otto · Da registrare · {_t(lotto)}</title><style>{CSS}</style></head><body><main>
<h1>Da registrare</h1><div class="sotto">Più Otto · Secolo d'Italia · lista {_t(lotto)}</div>
<div class="box">
<div class="b ok"><strong>{len(pronte)}</strong><span>pronte · {_t(fmt_euro(tot_l))} lordo · {_t(fmt_euro(tot_c))} commissioni</span></div>
<div class="b dub"><strong>{len(dubbi)}</strong><span>dubbi da guardare</span></div>
<div class="b"><strong>{len(attivare)}</strong><span>abbonamenti da attivare (bonifico arrivato)</span></div>
<div class="b"><strong>{len(non_abb) + len(soc)}</strong><span>da non registrare nei corrispettivi</span></div>
</div>
<div class="app"><b>Per approvare:</b> apri <b>{_t(nome_xlsx)}</b>, scrivi <b>SI</b> nella cella B3 e salva.
Una riga che non vuoi: <b>NO</b> nella colonna Registra. Niente entra in Fatture in Cloud senza questo ok.</div>
"""
    h += "<h2>Pronte da registrare</h2>" + _tabella(
        ["N", "Data", "Nome", "Ordine", "Voce", "IVA", "Lordo", "Commissione", "Netto"],
        [[r["n"], d(r), r["nome"], r["ordine"], _voce_testo(r), _iva_testo(r), fmt_euro(euro(r["lordo"])),
          fmt_euro(euro(r["commissione"])), fmt_euro(euro(r["netto"]))] for r in pronte], numeriche=(6, 7, 8))
    h += "<h2>Dubbi: decidi tu</h2>" + _tabella(
        ["N", "Data", "Nome", "Ordine", "Lordo", "Perché è un dubbio"],
        [[r["n"], d(r), r["nome"], r["ordine"], fmt_euro(euro(r["lordo"])), r["motivo"]] for r in dubbi], numeriche=(4,))
    h += "<h2>Abbonamenti da attivare sul sito (bonifico arrivato)</h2>" + _tabella(
        ["Ordine", "Nome", "Importo", "Bonifico del"],
        [[r["ordine"], r.get("nome_ordine") or r["nome"], fmt_euro(euro(r["lordo"])), d(r)] for r in attivare], numeriche=(2,))
    h += "<h2>Società a fattura unica (vanno sulla fattura, non nei corrispettivi)</h2>" + _tabella(
        ["Data", "Nome", "Ordine", "Lordo", "Nota"], [[d(r), r["nome"], r["ordine"], fmt_euro(euro(r["lordo"])), r["motivo"]]
                                                     for r in soc], numeriche=(3,))
    h += "<h2>Non sono abbonamenti (non si registrano)</h2>" + _tabella(
        ["Data", "Nome", "Lordo", "Perché"], [[d(r), r["nome"], fmt_euro(euro(r["lordo"])), r["motivo"]] for r in non_abb],
        numeriche=(2,))
    h += "<h2>I totali tornano con i file PayPal</h2>" + _tabella(
        ["File", "Movimenti", "Incassi lordi", "Uscite", "Commissioni", "Netto del file", "In questa lista",
         "Già trattati prima", "Torna"],
        [[t["file"], t["movimenti"], fmt_euro(t["entrate"]), fmt_euro(t["uscite"]), fmt_euro(t["tariffa"]),
          fmt_euro(t["netto"]), t["in_lista"], t["gia_trattati"], "sì" if t["torna"] else "NO"] for t in totali_file],
        numeriche=(1, 2, 3, 4, 5))
    if altri_bonifici:
        h += (f'<p class="sotto">Altri bonifici in entrata non legati a ordini: {altri_bonifici[0]} '
              f'({_t(fmt_euro(altri_bonifici[1]))}). Non sono in lista.</p>')
    for n in note:
        h += f'<p class="sotto">{_t(n)}</p>'
    h += "</main></body></html>"
    with open(percorso, "w", encoding="utf-8") as f:
        f.write(h)

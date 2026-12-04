"""Controllo di fine mese (chiesto da Fabrizia nella call del 26/11/2026).

Fabrizia carica l'export del gestionale di TUTTO il mese (dall'1 al 30/31) in «arrivi/fine-mese».
Il programma riprende da solo da Fatture in Cloud i corrispettivi del mese e confronta voce per voce:
- ordine completato ↔ corrispettivo (stesso importo, stessa voce, data dell'incasso da 0 a N giorni dopo l'ordine);
- le differenze con un motivo si mettono a parte: bonifici e società con abbonamento mensile e fattura unica;
- quello che resta senza motivo è un errore da guardare (ordine senza corrispettivo, corrispettivo senza ordine,
  tipo diverso).
"""
import calendar
import json
import os
import re
from datetime import date, timedelta
from decimal import Decimal

from . import abbina, fic as ficmod, registro as R
from .base import FICErrore, FormatoErrore, euro, fmt_data, fmt_euro, giorno, impronta_file, semplifica
from .esito import ERRORE, FATTO, FATTO_CON_ERRORI, FERMO_FIC, FERMO_FORMATO, Esito
from .leggi import leggi_ordini, riconosci

ERR, VERIFICA, SPIEGATA, OK = "errore", "da verificare", "spiegata", "ok"


def firma_ordine(o, cfg):
    """Voci dell'ordine (insieme di chiavi) o None se dall'export non si capisce (es. copia da 1 €)."""
    voci, problema, _ = abbina.voci_ordine(o, cfg)
    if voci and not problema:
        return frozenset(v["chiave"] for v in voci)
    chiavi = set()
    for a in o["articoli"]:
        t = abbina._voci_che_combaciano(f"{a['nome']} {a.get('descrizione') or ''}", cfg)
        if len(t) != 1:
            return None
        chiavi.add(t[0]["chiave"])
    return frozenset(chiavi) or None


def firma_corrispettivo(desc, cfg):
    t = semplifica(desc)
    trovate = {v["chiave"] for v in cfg["voci"] if any(re.search(r"\b" + re.escape(semplifica(p)) + r"\b", t)
                                                       for p in v["parole"])}
    return frozenset(trovate) or None


def lordo_corrispettivo(c):
    if c.get("amount_gross") not in (None, ""):
        return euro(c["amount_gross"])
    return euro(c.get("amount_net") or 0) + euro(c.get("amount_vat") or 0)


def conto_corrispettivo(c, cfg):
    """'paypal' | 'banca' | None dal conto d'incasso del corrispettivo."""
    pa = c.get("payment_account") or {}
    f = cfg["fic"]
    nome = (pa.get("name") or "").lower()
    if (f.get("conto_paypal_id") and pa.get("id") == f["conto_paypal_id"]) or "paypal" in nome:
        return "paypal"
    if (f.get("conto_bpm_id") and pa.get("id") == f["conto_bpm_id"]) or any(x in nome for x in ("bpm", "banco", "banca")):
        return "banca"
    return None


def conto_ordine(o):
    m = (o.get("metodo") or "").lower()
    if "bonific" in m:
        return "banca"
    if "paypal" in m or "carta" in m:
        return "paypal"
    return None


def e_di_abbonamenti(c, cfg):
    f = cfg["fic"]
    if f.get("centro_ricavo") and semplifica(c.get("rc_center")) == semplifica(f["centro_ricavo"]):
        return True
    d = semplifica(c.get("description"))
    return any(semplifica(p) in d for p in cfg["fine_mese"]["parole_corrispettivi_abbonamenti"])


def fine_mese(base, cfg, mese, fic_json=None):
    es = Esito(base, f"fine-mese {mese}")
    reg = None
    try:
        reg = R.Registro(os.path.join(base, "registro.sqlite"))
        try:
            anno, m = (int(x) for x in mese.split("-"))
            dal, al = date(anno, m, 1), date(anno, m, calendar.monthrange(anno, m)[1])
        except ValueError:
            raise FormatoErrore(f"mese «{mese}» non valido: si scrive AAAA-MM, es. 2026-11")
        cart = os.path.join(base, "arrivi", "fine-mese")
        os.makedirs(cart, exist_ok=True)
        file = sorted(p for p in (os.path.join(cart, x) for x in os.listdir(cart))
                      if os.path.isfile(p) and not os.path.basename(p).startswith((".", "~$")))
        if not file:
            return es.chiudi("FERMO: MANCA IL FILE", FERMO_FORMATO, f"Nessun export del mese in {cart}: carica l'export "
                                                                    f"ordini dal {fmt_data(dal)} al {fmt_data(al)}.")
        if len(file) > 1:
            raise FormatoErrore(f"in {cart} ci sono {len(file)} file: ne serve uno solo, l'export di tutto il mese")
        p = file[0]
        if riconosci(p) != "ordini":
            raise FormatoErrore(f"{os.path.basename(p)} non è un export ordini del gestionale")
        ordini = leggi_ordini(p, cfg)
        es.file_letto(os.path.basename(p), "ordini del mese", impronta_file(p), len(ordini))

        # 1. l'export copre davvero il mese?
        fuori = [o for o in ordini if not dal <= o["data"] <= al]
        if fuori:
            raise FormatoErrore(f"l'export contiene {len(fuori)} ordini fuori da {mese} (es. {fuori[0]['numero']} del "
                                f"{fmt_data(fuori[0]['data'])}): serve l'export dall'1 al {al.day} del mese")
        cop = cfg["fine_mese"]["copertura_minima_giorni"]
        prima, ultima = min(o["data"] for o in ordini), max(o["data"] for o in ordini)
        if (prima - dal).days >= cop or (al - ultima).days >= cop:
            raise FormatoErrore(f"l'export va dal {fmt_data(prima)} al {fmt_data(ultima)}: sembra non coprire tutto il "
                                f"mese ({fmt_data(dal)}–{fmt_data(al)}). Mi fermo: rifai l'export di tutto il mese")

        # 2. corrispettivi da Fatture in Cloud (con qualche giorno prima e dopo per gli incassi a cavallo)
        g = cfg["fine_mese"]["giorni_margine"]
        if fic_json:
            corrispettivi = json.load(open(fic_json, encoding="utf-8"))
            es.nota(f"corrispettivi letti dal file {os.path.basename(fic_json)}, non da Fatture in Cloud")
        else:
            fic = ficmod.FIC(cfg, base, live=False)
            if not fic.collegato:
                raise FICErrore("Fatture in Cloud non è collegato (manca il token): non posso riprendere i corrispettivi")
            corrispettivi = fic.corrispettivi(dal - timedelta(days=g), al + timedelta(days=g))
        abb = [c for c in corrispettivi if e_di_abbonamenti(c, cfg)]
        es.conta("corrispettivi letti", len(corrispettivi))
        es.conta("di cui di abbonamenti", len(abb))
        for c in abb:
            c["_data"], c["_lordo"] = giorno(c["date"]), lordo_corrispettivo(c)
            c["_firma"] = firma_corrispettivo(c.get("description"), cfg)
            c["_conto"] = conto_corrispettivo(c, cfg)

        completati = [o for o in ordini if o["stato"] == "completato"]
        es.conta("ordini completati nel mese", len(completati))
        for o in completati:
            o["_firma"] = firma_ordine(o, cfg)
            o["_conto"] = conto_ordine(o)

        # le società a fattura unica non devono avere corrispettivi: si mettono a parte prima di abbinare,
        # così un corrispettivo dello stesso importo nello stesso giorno non le «copre» per sbaglio
        societa = abbina.carica_societa(os.path.join(base, "societa_fattura_unica.csv"))
        if societa is None:
            es.nota("elenco società a fattura unica non caricato: nessun ordine spiegato come «società»")
        voci = []
        da_abbinare = []
        for o in completati:
            s = abbina.e_societa(societa, o["nome"], o.get("email"), o.get("piva"), o.get("azienda"))
            if s:
                voci.append((SPIEGATA, "società a fattura unica", o, None, f"«{s['nome']}»: l'incasso sta nella fattura"))
            else:
                da_abbinare.append(o)

        # 3. abbinamento: prima le registrazioni fatte da Più Otto (sappiamo quale corrispettivo è di quale ordine)
        per_id = {str(c.get("id")): c for c in abb}
        coppie, usati_c, usati_o = [], set(), set()
        for x in reg.tutte_registrate():
            c, o = per_id.get(str(x["fic_corrispettivo_id"])), next((o for o in da_abbinare if o["numero"] == x["ordine"]), None)
            if c and o and id(c) not in usati_c and o["numero"] not in usati_o:   # un ordine, un corrispettivo solo
                coppie.append((o, c, "Più Otto"))
                usati_c.add(id(c))
                usati_o.add(o["numero"])
        mancanti_nostri = [x for x in reg.tutte_registrate() if dal <= giorno(x["data"]) <= al
                           and str(x["fic_corrispettivo_id"]) not in per_id]

        # 4. poi per importo + voce + conto, a scalini di distanza: prima TUTTI gli abbinamenti dello stesso giorno,
        #    poi quelli a 1 giorno, ecc. I corrispettivi non hanno nomi: abbinando ordine per ordine, un ordine senza
        #    corrispettivo prenderebbe quello del giorno dopo di un altro ordine (errore del 24/09 in altra forma).
        def compatibile(o, c, stessa_voce):
            if c["_lordo"] != o["totale"]:
                return False
            if o["_conto"] and c["_conto"] and o["_conto"] != c["_conto"]:
                return False
            if o["_firma"] and c["_firma"]:
                return (o["_firma"] == c["_firma"]) == stessa_voce
            return stessa_voce

        tipo_diverso, a_distanza = [], []
        ordinati = sorted(da_abbinare, key=lambda o: (o["data"], o["numero"]))
        abb_ord = sorted(abb, key=lambda c: (c["_data"], str(c.get("id"))))
        for stessa in (True, False):
            for gap in range(0, g + 1):
                for o in ordinati:
                    if o["numero"] in usati_o:
                        continue
                    c = next((c for c in abb_ord if id(c) not in usati_c and (c["_data"] - o["data"]).days == gap
                              and compatibile(o, c, stessa)), None)
                    if c:
                        usati_c.add(id(c))
                        usati_o.add(o["numero"])
                        if stessa:
                            coppie.append((o, c, "importo, voce e data"))
                            if gap:
                                # abbinati solo per importo a qualche giorno di distanza: si mostrano a parte, perché
                                # un ordine senza corrispettivo e un corrispettivo doppio vicini si coprirebbero a vicenda
                                a_distanza.append((o, c, gap))
                        else:
                            tipo_diverso.append((o, c))

        # 5. ordini senza corrispettivo: c'è un motivo?
        bonifici_in_corrispettivi = bool(cfg["bonifici"].get("registra_corrispettivo"))
        for o in da_abbinare:
            if o["numero"] in usati_o:
                continue
            if o["_conto"] == "banca" and not bonifici_in_corrispettivi:
                voci.append((SPIEGATA, "bonifico", o, None, "pagato con bonifico: non va nei corrispettivi"))
            elif o["_conto"] == "banca":
                voci.append((VERIFICA, "bonifico senza corrispettivo", o, None,
                             "pagato con bonifico ma senza corrispettivo: con la regola di oggi anche i bonifici vanno nei "
                             "corrispettivi (da confermare con Fabrizia)"))
            elif o.get("azienda") or o.get("piva"):
                voci.append((VERIFICA, "società non in elenco", o, None,
                             f"ordine di {o.get('azienda') or o['piva']}: non è nell'elenco fattura unica e non ha corrispettivo"))
            else:
                voci.append((ERR, "ordine senza corrispettivo", o, None, "ordine completato ma nessun corrispettivo in Fatture "
                                                                         "in Cloud con lo stesso importo e voce"))
        for o, c in tipo_diverso:
            voci.append((ERR, "tipo diverso", o, c, f"ordine «{', '.join(sorted(o['_firma'] or ['?']))}» ma corrispettivo "
                                                    f"«{c.get('description')}»"))

        # 6. corrispettivi senza ordine (solo quelli del mese: gli altri sono del controllo del mese prima o dopo)
        ordini_prec = [o for o in reg.ordini() if o["stato"] == "completato" and o["data"] < dal]
        prec_usati = set()
        for c in abb:
            if id(c) in usati_c or not dal <= c["_data"] <= al:
                continue
            if (c["_data"] - dal).days < g:
                # ogni ordine del mese prima spiega UN corrispettivo solo, con la stessa voce
                prec = [o for o in ordini_prec if o["numero"] not in prec_usati and o["totale"] == c["_lordo"]
                        and 0 <= (c["_data"] - o["data"]).days <= g
                        and not (c["_firma"] and firma_ordine(o, cfg) and firma_ordine(o, cfg) != c["_firma"])]
                if prec:
                    prec_usati.add(prec[0]["numero"])
                    voci.append((SPIEGATA, "ordine del mese prima", None, c, f"incasso del {fmt_data(c['_data'])} per "
                                                                             f"l'ordine {prec[0]['numero']} del mese prima"))
                    continue
                voci.append((VERIFICA, "inizio mese", None, c, "corrispettivo dei primi giorni senza ordine nel mese: "
                                                              "forse un ordine di fine mese prima"))
                continue
            voci.append((ERR, "corrispettivo senza ordine", None, c, "nessun ordine completato con questo importo e voce: "
                                                                    "registrato due volte o con importo/data sbagliati?"))
        for x in mancanti_nostri:
            voci.append((ERR, "corrispettivo sparito", None, None, f"Più Otto aveva registrato il corrispettivo "
                                                                   f"{x['fic_corrispettivo_id']} (lista {x['lotto']}, riga "
                                                                   f"{x['n']}) ma in Fatture in Cloud non c'è più"))

        # 7. riepilogo per voce
        per_voce = {}
        nome_voce = lambda f: " + ".join(sorted(x.replace("_", " ") for x in f))
        for o in completati:
            k = nome_voce(o["_firma"]) if o["_firma"] else "da capire (copie da 1 €)"
            d = per_voce.setdefault(k, {"ordini": 0, "ordini_eur": Decimal(0), "corr": 0, "corr_eur": Decimal(0)})
            d["ordini"] += 1
            d["ordini_eur"] += o["totale"]
        for c in abb:
            if not dal <= c["_data"] <= al:
                continue
            k = nome_voce(c["_firma"]) if c["_firma"] else "descrizione non riconosciuta"
            d = per_voce.setdefault(k, {"ordini": 0, "ordini_eur": Decimal(0), "corr": 0, "corr_eur": Decimal(0)})
            d["corr"] += 1
            d["corr_eur"] += c["_lordo"]

        n_err = sum(1 for v in voci if v[0] == ERR)
        n_ver = sum(1 for v in voci if v[0] == VERIFICA)
        n_spi = sum(1 for v in voci if v[0] == SPIEGATA)
        es.conta("abbinati", len(coppie))
        es.conta("di cui con qualche giorno di distanza", len(a_distanza))
        es.conta("spiegati (bonifici, società, mese prima)", n_spi)
        es.conta("da verificare", n_ver)
        es.conta("errori", n_err)
        cart_out = os.path.join(base, "fine-mese")
        os.makedirs(cart_out, exist_ok=True)
        p_html = os.path.join(cart_out, f"Controllo-fine-mese_{mese}.html")
        p_xlsx = os.path.join(cart_out, f"Controllo-fine-mese_{mese}.xlsx")
        _scrivi(p_html, p_xlsx, mese, dal, al, completati, abb, coppie, voci, per_voce, es.note, a_distanza)
        reg.salva()
        msg = (f"Controllo di {mese}: {len(coppie)} ordini tornano con i corrispettivi · {n_spi} spiegati · "
               f"{n_ver} da verificare · {n_err} errori. Pagina: {p_html}")
        if n_err:
            return es.chiudi("FATTO, CON ERRORI DA GUARDARE", FATTO_CON_ERRORI, msg)
        return es.chiudi("FATTO", FATTO, msg)
    except FormatoErrore as e:
        return es.chiudi("FERMO: FORMATO", FERMO_FORMATO, f"{e}")
    except FICErrore as e:
        return es.chiudi("FERMO: FATTURE IN CLOUD", FERMO_FIC, f"{e}")
    except Exception as e:
        from .esito import traccia
        return es.chiudi("ERRORE", ERRORE, f"Errore inatteso: {e}", traccia())
    finally:
        if reg:
            reg.chiudi()


def _scrivi(p_html, p_xlsx, mese, dal, al, completati, abb, coppie, voci, per_voce, note, a_distanza=()):
    from .lista import CSS, _t, _tabella
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    righe = []
    for gravita, tipo, o, c, motivo in sorted(voci, key=lambda v: ({ERR: 0, VERIFICA: 1, SPIEGATA: 2}[v[0]], v[1])):
        righe.append([gravita, tipo, o["numero"] if o else "", fmt_data(o["data"]) if o else "", o["nome"] if o else "",
                      fmt_euro(o["totale"]) if o else "", fmt_data(c["_data"]) if c else "",
                      (c.get("description") or "") if c else "", fmt_euro(c["_lordo"]) if c else "", motivo])
    err = [r for r in righe if r[0] == ERR]
    ver = [r for r in righe if r[0] == VERIFICA]
    spi = [r for r in righe if r[0] == SPIEGATA]
    col = ["Tipo", "Ordine", "Data ordine", "Nome", "Importo", "Data corrisp.", "Corrispettivo", "Lordo", "Perché"]
    tot_o = sum((o["totale"] for o in completati), Decimal(0))
    tot_c = sum((c["_lordo"] for c in abb if dal <= c["_data"] <= al), Decimal(0))
    h = f"""<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Più Otto · Controllo di fine mese {mese}</title><style>{CSS}</style></head><body><main>
<h1>Controllo di fine mese</h1><div class="sotto">Più Otto · Secolo d'Italia · {fmt_data(dal)} – {fmt_data(al)}</div>
<div class="box">
<div class="b {'dub' if err else 'ok'}"><strong>{len(err)}</strong><span>errori da guardare</span></div>
<div class="b"><strong>{len(ver)}</strong><span>da verificare</span></div>
<div class="b"><strong>{len(spi)}</strong><span>differenze spiegate (bonifici, società)</span></div>
<div class="b ok"><strong>{len(coppie)}</strong><span>ordini che tornano con i corrispettivi</span></div>
</div>
<p class="sotto">Gestionale: {len(completati)} ordini completati, {_t(fmt_euro(tot_o))} · Fatture in Cloud: corrispettivi di
abbonamenti del mese {_t(fmt_euro(tot_c))}</p>
"""
    h += "<h2>Errori: differenze senza motivo</h2>" + _tabella(col, [r[1:] for r in err], numeriche=(4, 7))
    h += "<h2>Da verificare</h2>" + _tabella(col, [r[1:] for r in ver], numeriche=(4, 7))
    h += "<h2>Differenze spiegate</h2>" + _tabella(col, [r[1:] for r in spi], numeriche=(4, 7))
    h += ("<h2>Abbinati con qualche giorno di distanza</h2><p class=\"sotto\">Tornano per importo e voce ma con date diverse: "
          "guardali se un totale del mese non ti torna.</p>" + _tabella(
              ["Ordine", "Data ordine", "Nome", "Importo", "Data corrisp.", "Giorni"],
              [[o["numero"], fmt_data(o["data"]), o["nome"], fmt_euro(o["totale"]), fmt_data(c["_data"]), gap]
               for o, c, gap in a_distanza], numeriche=(3, 5)))
    h += "<h2>Per voce</h2>" + _tabella(
        ["Voce", "Ordini", "Totale ordini", "Corrispettivi", "Totale corrispettivi"],
        [[k, v["ordini"], fmt_euro(v["ordini_eur"]), v["corr"], fmt_euro(v["corr_eur"])] for k, v in sorted(per_voce.items())],
        numeriche=(1, 2, 3, 4))
    for n in note:
        h += f'<p class="sotto">{_t(n)}</p>'
    h += "</main></body></html>"
    with open(p_html, "w", encoding="utf-8") as f:
        f.write(h)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"Controllo {mese}"
    ws.append(["Gravità"] + col)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="0F5F5A")
    for r in righe:
        ws.append(r)
    for col_, larg in zip("ABCDEFGHIJ", (12, 24, 10, 12, 24, 10, 12, 40, 10, 60)):
        ws.column_dimensions[col_].width = larg
    wb.save(p_xlsx)

"""Abbinamento incassi ↔ ordini. Solo regole, nessuna AI (vincolo privacy: i nomi non escono dal Mac).

Regole (call 06/11/2026, nota di progetto §2):
- solo ordini «completato»; gli «in attesa di pagamento» restano fuori (salvo i bonifici);
- certo = nome + importo + data (stesso giorno o 1-2 giorni dopo l'ordine);
- tipo e IVA dalla voce dell'ordine, mai dal solo importo;
- nel dubbio non si registra: copie da 1 € finché l'export non dice se è giornale o foto, ogni foto,
  movimenti che non sono abbonamenti (DLVR…), società a fattura unica, stesso importo in giorni vicini
  senza nome che combacia (errore del 24/09), rimborsi e storni.
"""
import re
from decimal import Decimal

from .base import euro, fmt_data, fmt_euro, parole_nome, semplifica
from .leggi import ordinante_bonifico

PRONTA, DUBBIO, NON_ABB, SOCIETA = "pronta", "dubbio", "non_abbonamento", "societa"

MESI = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()


# ---------- società a fattura unica ----------

def carica_societa(percorso):
    """CSV col «;»: nome;email;piva (elenco dato da Fabrizia nella call di avvio). Manca il file -> elenco vuoto, detto nell'esito."""
    import csv
    import os
    if not percorso or not os.path.exists(percorso):
        return None
    out = []
    with open(percorso, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f, delimiter=";"):
            out.append({"nome": (r.get("nome") or "").strip(), "parole": parole_nome(r.get("nome")),
                        "email": (r.get("email") or "").strip().lower(), "piva": re.sub(r"\D", "", r.get("piva") or "")})
    return out


def e_societa(societa, nome="", email="", piva="", azienda=""):
    for s in societa or []:
        if s["piva"] and piva and s["piva"] == piva:
            return s
        if s["email"] and email and s["email"] == email:
            return s
        for testo in (azienda, nome):
            if s["parole"] and parole_nome(testo) == s["parole"]:
                return s
    return None


# ---------- voci dell'ordine -> tipo e IVA ----------

def _voci_che_combaciano(testo, cfg):
    t = semplifica(testo)
    trovate = []
    for v in cfg["voci"]:
        if any(re.search(r"\b" + re.escape(semplifica(p)) + r"\b", t) for p in v["parole"]):
            trovate.append(v)
    return trovate


def _sembra_edizione(testo):
    t = semplifica(testo)
    return bool(re.search(r"\b(19|20)\d\d\b", t) and any(m in t for m in MESI)) or "edizione" in t


def voci_ordine(o, cfg):
    """-> (voci [{chiave, descrizione_fic, iva, lordo}], problema o None, tipo suggerito o None)."""
    voci, problemi, suggerito = [], [], None
    for a in o["articoli"]:
        testo = f"{a['nome']} {a.get('descrizione') or ''}"
        trovate = _voci_che_combaciano(testo, cfg)
        if a.get("totale") is not None:
            lordo = a["totale"]
        elif len(o["articoli"]) == 1:
            lordo = o["totale"]
        elif len(trovate) == 1 and trovate[0].get("prezzo") is not None:
            lordo = euro(trovate[0]["prezzo"]) * a["quantita"]
        elif len(trovate) == 1 and trovate[0].get("prezzo_unitario") is not None:
            lordo = euro(trovate[0]["prezzo_unitario"]) * a["quantita"]
        else:
            return [], f"articolo «{a['nome']}»: non riesco a ricavare il suo importo dall'export", None
        if len(trovate) > 1:
            problemi.append(f"articolo «{a['nome']}» combacia con più voci ({', '.join(v['chiave'] for v in trovate)})")
            continue
        if not trovate:
            if lordo == lordo.to_integral_value() and lordo > 0:
                problemi.append(f"articolo «{a['nome']}» da {fmt_euro(lordo)}: giornale storico (IVA 4%) o foto (IVA 22%)? "
                                f"L'export non lo dice")
                if _sembra_edizione(testo):
                    suggerito = "giornale_storico"
            else:
                problemi.append(f"articolo «{a['nome']}» che non conosco: va aggiunto alle regole")
            continue
        v = trovate[0]
        if v.get("sempre_dubbio"):
            problemi.append(f"fotografia ({fmt_euro(lordo)}): IVA 22%, da confermare")
            suggerito = v["chiave"]
        elif v.get("copia") and not cfg.get("descrizione_articolo_affidabile"):
            problemi.append(f"copia da 1 € «{a['nome']}»: giornale storico o foto? L'export non lo dice ancora")
            suggerito = v["chiave"]
        if v.get("prezzo") is not None and lordo != euro(v["prezzo"]) * a["quantita"]:
            problemi.append(f"«{v['chiave']}» a {fmt_euro(lordo)} invece di {fmt_euro(euro(v['prezzo']) * a['quantita'])} "
                            f"(prezzo diverso dal listino)")
        voci.append({"chiave": v["chiave"], "descrizione_fic": v["descrizione_fic"], "iva": v["iva"], "lordo": lordo})
    if not problemi and sum((v["lordo"] for v in voci), Decimal("0")) != o["totale"]:
        problemi.append(f"la somma degli articoli non fa il totale dell'ordine ({fmt_euro(o['totale'])})")
    if problemi:
        return voci, "; ".join(problemi), suggerito
    # una riga sola per voce (es. 4 copie di giornale storico = una riga da 4 €)
    unite = {}
    for v in voci:
        if v["chiave"] in unite:
            unite[v["chiave"]]["lordo"] += v["lordo"]
        else:
            unite[v["chiave"]] = dict(v)
    return list(unite.values()), None, None


def descrizione(voci):
    return " + ".join(v["descrizione_fic"] for v in voci)


# ---------- PayPal ----------

def tipo_movimento_paypal(m, cfg):
    """-> (esito, motivo) per i movimenti che NON sono incassi da abbinare; (None, None) per gli incassi."""
    p = cfg["paypal"]
    tipo, stato = m["tipo"].lower(), m["stato"].lower()
    if any(t in tipo for t in p["tipi_rimborso"]) or any(t in stato for t in ("stornat", "rimborsat", "reversed", "refunded")):
        return DUBBIO, f"rimborso o storno ({m['tipo']}, {m['stato']}): va stornato il corrispettivo?"
    if (m.get("impatto") or "").lower() == "memo":
        return NON_ABB, f"solo promemoria PayPal ({m['tipo']}), non cambia il saldo"
    if m["lordo"] < 0:
        return NON_ABB, f"uscita da PayPal ({m['tipo']}): non è un incasso"
    if any(t in tipo for t in p["tipi_non_incasso"]):
        return NON_ABB, f"movimento interno di PayPal ({m['tipo']})"
    if parole_nome(m["nome"]) & {semplifica(n).upper() for n in p["nomi_non_abbonamenti"]}:
        return NON_ABB, f"«{m['nome']}» non è un abbonamento"
    if m["lordo"] == 0:
        return NON_ABB, "movimento da € 0"
    if (m["valuta"] or "EUR").upper() != p["valuta"]:
        return DUBBIO, f"pagamento in {m['valuta']}: da registrare a mano"
    if stato not in p["stati_completati"]:
        return DUBBIO, f"pagamento non ancora completato su PayPal (stato «{m['stato']}»)"
    if not any(t in tipo for t in p["tipi_incasso"]):
        return DUBBIO, f"tipo di movimento PayPal che non conosco: «{m['tipo']}»"
    return None, None


def _nome_ok(o, nome, email):
    po = parole_nome(o["nome"])
    if po and po == parole_nome(nome):
        return True
    if o.get("email") and email and o["email"] == email:
        return True
    if o.get("azienda") and parole_nome(o["azienda"]) and parole_nome(o["azienda"]) == parole_nome(nome):
        return True
    return False


def _gap(m_data, o_data):
    return (m_data - o_data).days


def abbina_paypal(movimenti, ordini, usati, cfg, societa, periodo_export):
    """movimenti: incassi PayPal da valutare. usati: numeri d'ordine già abbinati (si aggiorna)."""
    a = cfg["abbinamento"]
    righe = []
    completati = [o for o in ordini if o["stato"] == "completato"]
    for m in sorted(movimenti, key=lambda x: (x["data"], x.get("ora") or "", x["codice"])):
        base = {"sorgente": "paypal", "chiave": m["codice"], "data": m["data"], "nome": m["nome"], "email": m["email"],
                "lordo": m["lordo"], "commissione": -m["tariffa"], "netto": m["netto"], "conto": "paypal",
                "ordine": "", "voci": [], "motivo": "", "suggerito": "", "attivare": False, "registrabile": True}
        esito, motivo = tipo_movimento_paypal(m, cfg)
        if esito:
            # rimborsi, valute estere, pagamenti non completati: mai registrabili dalla lista, nemmeno con un Tipo
            righe.append(dict(base, esito=esito, motivo=motivo, registrabile=False))
            continue

        def finestra(o, prima=a["giorni_prima_ordine"], dopo=a["giorni_dopo_ordine"]):
            return -prima <= _gap(m["data"], o["data"]) <= dopo

        cand = [o for o in completati if o["numero"] not in usati and o["totale"] == m["lordo"] and finestra(o)]
        certi = [o for o in cand if _nome_ok(o, m["nome"], m["email"])]
        scelto, dubbio = None, None
        num = re.sub(r"\D", "", m.get("numero_fattura") or "")
        per_numero = [o for o in cand if num and re.sub(r"\D", "", o["numero"]) == num]
        if per_numero:
            o = per_numero[0]
            if o in certi:
                scelto = o
            else:
                dubbio = (f"numero d'ordine {o['numero']} uguale ma il nome nell'ordine è «{o['nome']}»", o)
        elif len(certi) == 1:
            scelto = certi[0]
        elif len(certi) > 1:
            stesso_giorno = [o for o in certi if o["data"] == m["data"]]
            if len(stesso_giorno) == 1:
                scelto = stesso_giorno[0]
            else:
                dubbio = (f"{len(certi)} ordini uguali dello stesso cliente ({', '.join(o['numero'] for o in certi)}): "
                          f"quale è pagato da questo movimento?", None)
        else:
            dubbio = (_perche_nessuno(m, completati, ordini, usati, cand, a, periodo_export), None)

        if dubbio:
            testo, o = dubbio
            righe.append(dict(base, esito=DUBBIO, motivo=testo, ordine=o["numero"] if o else ""))
            continue
        usati.add(scelto["numero"])
        riga = dict(base, ordine=scelto["numero"], nome_ordine=scelto["nome"])
        s = e_societa(societa, scelto["nome"], scelto.get("email"), scelto.get("piva"), scelto.get("azienda")) \
            or e_societa(societa, m["nome"], m["email"])
        if s:
            righe.append(dict(riga, esito=SOCIETA, motivo=f"«{s['nome']}» ha la fattura unica: l'incasso va sulla fattura, "
                                                          f"non nei corrispettivi"))
            continue
        if scelto.get("piva") or scelto.get("azienda"):
            righe.append(dict(riga, esito=DUBBIO, motivo=f"ordine di una società ({scelto.get('azienda') or scelto['piva']}) "
                                                         f"che non è nell'elenco fattura unica: corrispettivo o fattura?"))
            continue
        voci, problema, sugg = voci_ordine(scelto, cfg)
        if problema:
            righe.append(dict(riga, esito=DUBBIO, motivo=problema, suggerito=sugg or "", voci=voci))
        else:
            righe.append(dict(riga, esito=PRONTA, voci=voci))
    return righe


def _perche_nessuno(m, completati, ordini, usati, cand, a, periodo):
    vicini = lambda o, g: abs(_gap(m["data"], o["data"])) <= g
    simili = [o for o in cand if parole_nome(o["nome"]) & parole_nome(m["nome"])]
    if simili:
        o = simili[0]
        return f"nome simile ma non uguale: ordine {o['numero']} di «{o['nome']}»"
    stesso_importo = [o for o in completati if o["numero"] not in usati and o["totale"] == m["lordo"]
                      and vicini(o, a["giorni_stesso_importo"])]
    if stesso_importo:
        o = stesso_importo[0]
        return (f"stesso importo ma nome diverso: ordine {o['numero']} di «{o['nome']}» del {fmt_data(o['data'])}. "
                f"Non lo abbino da solo (errore del 24/09: importi uguali in giorni vicini si scambiano)")
    gia = [o for o in completati if o["numero"] in usati and o["totale"] == m["lordo"] and _nome_ok(o, m["nome"], m["email"])
           and vicini(o, a["giorni_stesso_importo"])]
    if gia:
        return f"l'ordine {gia[0]['numero']} è già abbinato a un altro pagamento: possibile pagamento doppio"
    stesso_nome = [o for o in completati if o["numero"] not in usati and _nome_ok(o, m["nome"], m["email"])
                   and vicini(o, a["giorni_stesso_importo"])]
    if stesso_nome:
        o = stesso_nome[0]
        return f"c'è l'ordine {o['numero']} dello stesso cliente ma di {fmt_euro(o['totale'])}, non {fmt_euro(m['lordo'])}"
    attesa = [o for o in ordini if o["stato"] == "attesa" and o["totale"] == m["lordo"] and _nome_ok(o, m["nome"], m["email"])]
    if attesa:
        return f"l'ordine {attesa[0]['numero']} nel gestionale è ancora «{attesa[0]['stato_testo']}»"
    if periodo and (m["data"] < periodo[0] or m["data"] > periodo[1]):
        return (f"nessun ordine trovato: il pagamento è del {fmt_data(m['data'])}, gli export ordini letti coprono "
                f"dal {fmt_data(periodo[0])} al {fmt_data(periodo[1])}")
    return "nessun ordine nel gestionale con questo nome, importo e data"


# ---------- Bonifici BPM ----------

def e_bonifico_in_entrata(b, cfg):
    return b["importo"] > 0 and cfg["bonifici"]["parola_bonifico"].upper() in b["descrizione"].upper()


def abbina_bonifici(bonifici, ordini, usati, cfg, societa):
    """-> righe (pronte/dubbi/società) e altri (bonifici non legati a ordini: solo contati)."""
    g = cfg["abbinamento"]["giorni_bonifico"]
    righe, altri = [], []
    for b in sorted(bonifici, key=lambda x: (x["data"], x["chiave"])):
        ordinante = ordinante_bonifico(b["descrizione"])
        parole_desc = parole_nome(b["descrizione"])
        base = {"sorgente": "bonifico", "chiave": b["chiave"], "data": b["data"], "nome": ordinante or b["descrizione"][:60],
                "email": "", "lordo": b["importo"], "commissione": Decimal("0"), "netto": b["importo"], "conto": "bpm",
                "ordine": "", "voci": [], "motivo": "", "suggerito": "", "attivare": False, "registrabile": True}
        if (b["divisa"] or "EUR").upper() != "EUR":
            altri.append(b)
            continue
        cand = [o for o in ordini if o["numero"] not in usati and o["totale"] == b["importo"]
                and 0 <= _gap(b["data"], o["data"]) <= g
                and (o["stato"] == "attesa" or (o["stato"] == "completato" and "bonific" in (o.get("metodo") or "").lower()))]
        per_numero = [o for o in cand if re.search(r"(?<!\d)" + re.escape(re.sub(r"\D", "", o["numero"])) + r"(?!\d)",
                                                   b["descrizione"])]
        per_nome = [o for o in cand if parole_nome(o["nome"]) and parole_nome(o["nome"]) <= parole_desc]
        # certo solo col nome dell'ordine nella causale; il numero d'ordine da solo (es. «1022» di un'altra ditta) è un dubbio
        certi = [o for o in per_numero if o in per_nome] if per_numero else per_nome
        if per_numero and not certi:
            o = per_numero[0]
            righe.append(dict(base, esito=DUBBIO, ordine=o["numero"], motivo=f"la causale cita l'ordine {o['numero']} ma "
                                                                              f"l'ordinante non è «{o['nome']}»"))
            continue
        if len(certi) == 1:
            o = certi[0]
            usati.add(o["numero"])
            riga = dict(base, ordine=o["numero"], nome_ordine=o["nome"], attivare=o["stato"] == "attesa")
            s = e_societa(societa, o["nome"], o.get("email"), o.get("piva"), o.get("azienda"))
            if s:
                righe.append(dict(riga, esito=SOCIETA, motivo=f"«{s['nome']}» ha la fattura unica: l'incasso va sulla fattura"))
                continue
            if not cfg["bonifici"]["registra_corrispettivo"]:
                righe.append(dict(riga, esito=NON_ABB, motivo="bonifico abbinato: niente corrispettivo (regola in config)"))
                continue
            voci, problema, sugg = voci_ordine(o, cfg)
            if problema:
                righe.append(dict(riga, esito=DUBBIO, motivo=problema, suggerito=sugg or "", voci=voci))
            else:
                righe.append(dict(riga, esito=PRONTA, voci=voci))
        elif len(certi) > 1:
            righe.append(dict(base, esito=DUBBIO, motivo=f"bonifico che può pagare {len(certi)} ordini "
                                                         f"({', '.join(o['numero'] for o in certi)})"))
        elif cand:
            o = cand[0]
            righe.append(dict(base, esito=DUBBIO, motivo=f"importo uguale all'ordine {o['numero']} di «{o['nome']}» "
                                                         f"(in attesa), ma l'ordinante è diverso", ordine=o["numero"]))
        else:
            altri.append(b)
    return righe, altri

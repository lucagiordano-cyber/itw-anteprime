"""I comandi giornalieri: giro (legge i file e prepara la lista), registra (dopo l'ok di Fabrizia), annulla, configura."""
import glob
import json
import os
import shutil
from datetime import date, datetime, timedelta
from decimal import Decimal

from . import abbina, fic as ficmod, lista, pulizia, registro as R
from .base import ApprovazioneErrore, FICErrore, FormatoErrore, euro, fmt_euro, giorno, impronta_file, chiave_breve
from .esito import ERRORE, FATTO, FERMO_APPROVAZIONE, FERMO_FIC, FERMO_FORMATO, Esito
from .leggi import leggi_bpm, leggi_ordini, leggi_paypal, riconosci


def cartelle(base):
    c = {k: os.path.join(base, k) for k in ("arrivi", "elaborati", "liste", "prove-a-vuoto", "fine-mese")}
    c["arrivi_fine_mese"] = os.path.join(c["arrivi"], "fine-mese")
    for p in c.values():
        os.makedirs(p, exist_ok=True)
    return c


def file_in_arrivo(cartella):
    out = []
    for p in sorted(glob.glob(os.path.join(cartella, "*"))):
        nome = os.path.basename(p)
        if os.path.isdir(p) or nome.startswith((".", "~$", ".~lock")):
            continue
        out.append(p)
    return out


def _seriale(r):
    """Riga del lotto come la salva il registro (date e importi in testo)."""
    return json.loads(R.dumps(r))


# =====================================================================================
# GIRO
# =====================================================================================

def giro(base, cfg, oggi=None):
    es = Esito(base, "giro")
    reg = None
    try:
        c = cartelle(base)
        reg = R.Registro(os.path.join(base, "registro.sqlite"))
        pulizia.pulisci(base, cfg, reg, es, oggi)
        file = file_in_arrivo(c["arrivi"])
        if not file:
            return es.chiudi("NIENTE DI NUOVO", FATTO, "Nessun file nuovo nella cartella: niente da fare.")
        # una lista già approvata da Fabrizia non si scavalca mai: prima si registra, poi si fa il giro nuovo
        precedente = reg.ultimo_lotto()
        precedenti_scelte = {}
        if precedente and precedente["stato"] == "proposta" and precedente.get("xlsx"):
            # con la scrittura spenta (prova affiancata) una lista approvata non verrà mai scritta: si sostituisce
            # riportando le scelte; con la scrittura accesa si ferma, perché l'ok di Fabrizia vale per quella lista
            if cfg["fic"].get("scrittura_abilitata") and lista.approvata_nel_file(precedente["xlsx"]):
                return es.chiudi("FERMO: LISTA APPROVATA DA REGISTRARE", FERMO_APPROVAZIONE,
                                 f"La lista {precedente['codice']} è approvata (B3 = SI) ma non ancora registrata: prima "
                                 f"«registra», poi il giro sui file nuovi. I file restano in «arrivi».")
            precedenti_scelte = lista.leggi_scelte(precedente["xlsx"])
            if precedenti_scelte is None:
                raise FormatoErrore(f"non riesco a leggere le scelte già fatte nella lista {precedente['codice']} "
                                    f"(file aperto o rovinato?): non la sostituisco per non perderle")
        # 1. riconosco e leggo TUTTI i file prima di toccare qualsiasi cosa
        letti = {"paypal": [], "ordini": [], "bpm": []}
        for p in file:
            tipo = riconosci(p)
            dati = {"paypal": leggi_paypal, "ordini": leggi_ordini, "bpm": leggi_bpm}[tipo](p, cfg)
            letti[tipo].append((p, dati))
            es.file_letto(os.path.basename(p), tipo, impronta_file(p), len(dati))
        if letti["paypal"] and not letti["ordini"] and not reg.ordini():
            raise FormatoErrore("c'è il report PayPal ma nessun export ordini (né oggi né nei giri prima): "
                                "senza ordini non posso abbinare. Carica anche l'export del gestionale.")

        # 2. ordini: salvo l'ultima versione di ognuno (lo stato può cambiare: in attesa -> completato)
        for _, ordini in letti["ordini"]:
            reg.salva_ordini(ordini)
        ordini = reg.ordini()
        periodo = (min(o["data"] for o in ordini), max(o["data"] for o in ordini)) if ordini else None

        # 3. movimenti PayPal: nuovi o ancora aperti; i già trattati si contano e basta
        totali, da_valutare_pp, chiavi_file = [], {}, {}
        for p, movimenti in letti["paypal"]:
            t = {"file": os.path.basename(p), "movimenti": len(movimenti), "lordo": Decimal(0), "tariffa": Decimal(0),
                 "netto": Decimal(0), "entrate": Decimal(0), "uscite": Decimal(0), "in_lista": 0, "gia_trattati": 0,
                 "_lordo_lista": Decimal(0), "_lordo_gia": Decimal(0)}
            for m in movimenti:
                t["lordo"] += m["lordo"]
                t["entrate" if m["lordo"] > 0 else "uscite"] += m["lordo"]
                t["tariffa"] += m["tariffa"]
                t["netto"] += m["netto"]
                stato, _ = reg.stato(m["codice"])
                if stato in (R.REGISTRATA, R.CHIUSA) or reg.registrata(m["codice"]):
                    t["gia_trattati"] += 1
                    t["_lordo_gia"] += m["lordo"]
                    continue
                reg.salva_movimento(m["codice"], "paypal", m, t["file"])
                da_valutare_pp[m["codice"]] = m
                chiavi_file.setdefault(m["codice"], t)
            totali.append(t)

        # 4. bonifici BPM in entrata
        da_valutare_bon, non_bonifici = {}, 0
        for p, movimenti in letti["bpm"]:
            for b in movimenti:
                if not abbina.e_bonifico_in_entrata(b, cfg):
                    non_bonifici += 1
                    continue
                stato, _ = reg.stato(b["chiave"])
                if stato in (R.REGISTRATA, R.CHIUSA) or reg.registrata(b["chiave"]):
                    continue
                reg.salva_movimento(b["chiave"], "bonifico", b, os.path.basename(p))
                da_valutare_bon[b["chiave"]] = b

        # 5. le chiavi rimaste aperte dai giri prima si rivalutano con gli ordini di oggi
        limite_altro = date.today() - timedelta(days=cfg["abbinamento"]["giorni_bonifico"])
        for chiave, sorgente, stato in reg.chiavi_da_riproporre():
            src, dati = reg.movimento(chiave)
            if dati is None:
                raise FormatoErrore(f"registro: la chiave {chiave} è aperta ma il movimento non c'è più (registro rovinato?)")
            if sorgente == "paypal" and chiave not in da_valutare_pp:
                dati.update(data=giorno(dati["data"]), lordo=euro(dati["lordo"]), tariffa=euro(dati["tariffa"]),
                            netto=euro(dati["netto"]))
                da_valutare_pp[chiave] = dati
            elif sorgente == "bonifico" and chiave not in da_valutare_bon:
                dati.update(data=giorno(dati["data"]), importo=euro(dati["importo"]))
                if stato == R.ALTRO and dati["data"] < limite_altro:
                    reg.imposta_stato(chiave, "bonifico", R.CHIUSA, None)
                    es.nota(f"bonifico del {dati['data'].strftime('%d/%m/%Y')} di {fmt_euro(dati['importo'])} senza "
                            f"ordine da oltre {cfg['abbinamento']['giorni_bonifico']} giorni: non lo riguardo più")
                    continue
                da_valutare_bon[chiave] = dati

        # 6. abbinamento
        usati = set(reg.ordini_usati())
        societa = abbina.carica_societa(os.path.join(base, "societa_fattura_unica.csv"))
        if societa is None:
            es.nota("elenco società a fattura unica non caricato (societa_fattura_unica.csv): nessuna esclusione per società")
        righe = abbina.abbina_paypal(list(da_valutare_pp.values()), ordini, usati, cfg, societa, periodo)
        righe_b, altri = abbina.abbina_bonifici(list(da_valutare_bon.values()), ordini, usati, cfg, societa)
        righe += righe_b
        for n, r in enumerate(righe, start=1):
            r["n"] = n
            if r.get("suggerito"):
                v = next((v for v in cfg["voci"] if v["chiave"] == r["suggerito"]), None)
                r["suggerito_testo"] = v["chiave"] if v else ""

        # 7. i totali dei file PayPal devono tornare: ogni movimento è in lista o già trattato, nessuno perso
        in_lista = {r["chiave"]: r for r in righe if r["sorgente"] == "paypal"}
        for p, movimenti in letti["paypal"]:
            t = next(x for x in totali if x["file"] == os.path.basename(p))
            for m in movimenti:
                if m["codice"] in in_lista:
                    t["in_lista"] += 1
                    t["_lordo_lista"] += m["lordo"]
            t["torna"] = (t["in_lista"] + t["gia_trattati"] == t["movimenti"]
                          and t["_lordo_lista"] + t["_lordo_gia"] == t["lordo"])
            if not t["torna"]:
                raise FormatoErrore(f"{t['file']}: i totali non tornano ({t['in_lista']} in lista + {t['gia_trattati']} "
                                    f"già trattati su {t['movimenti']}). Mi fermo: un movimento si sarebbe perso.")

        conta = lambda e: sum(1 for r in righe if r["esito"] == e)
        es.conta("righe in lista", len(righe))
        es.conta("pronte", conta(abbina.PRONTA))
        es.conta("dubbi", conta(abbina.DUBBIO))
        es.conta("non abbonamenti", conta(abbina.NON_ABB))
        es.conta("società fattura unica", conta(abbina.SOCIETA))
        es.conta("abbonamenti da attivare", sum(1 for r in righe if r.get("attivare")))
        es.conta("movimenti BPM che non sono bonifici in entrata", non_bonifici)
        es.conta("altri bonifici in entrata (non legati a ordini)", len(altri))
        # bonifici non legati a ordini: si tengono (per l'ordine che arriva in ritardo) solo se l'importo è da
        # abbonamento; gli altri (pubblicità, clienti) non si salvano: solo contati (nomina art. 28, Allegato I)
        tetto = euro(cfg["bonifici"].get("importo_max_da_tenere") or 0)
        for b in altri:
            stato, _ = reg.stato(b["chiave"])
            if b["importo"] <= tetto:
                reg.salva_movimento(b["chiave"], "bonifico", b, "")
                if stato != R.ALTRO:
                    reg.imposta_stato(b["chiave"], "bonifico", R.ALTRO, None)
            elif stato == R.ALTRO:
                reg.imposta_stato(b["chiave"], "bonifico", R.CHIUSA, None)
        cons = cfg.get("conservazione") or {}
        subito = {p for p, _ in letti["bpm"]} if cons.get("cancella_automatica") and cons.get("estratto_bpm_subito") else set()

        if not righe:
            reg.salva()
            _sposta(file, c["elaborati"], subito)
            return es.chiudi("NIENTE DI NUOVO", FATTO, "File letti: tutti i movimenti erano già trattati. Nessuna lista nuova.")

        # 8. la lista: prima i file (Excel e pagina), poi il registro, poi sposto i file letti
        adesso = datetime.now()
        righe_s = [_seriale(r) for r in righe]
        impronta = chiave_breve(json.dumps(righe_s, sort_keys=True))
        codice = f"L-{adesso.strftime('%Y%m%d-%H%M%S')}-{impronta[:4]}"
        nome_xlsx = f"Da-registrare_{codice}.xlsx"
        p_xlsx = os.path.join(c["liste"], nome_xlsx)
        p_html = os.path.join(c["liste"], f"Da-registrare_{codice}.html")
        lista.scrivi_xlsx(p_xlsx, codice, righe_s, cfg, precedenti_scelte)
        if precedenti_scelte:
            es.nota(f"la lista {precedente['codice']} (non ancora approvata) è sostituita da questa: le scelte già "
                    f"fatte (SI, NO, Tipo) sono state riportate")
        tot_altri = sum((b["importo"] for b in altri), Decimal(0))
        note = list(es.note)
        lista.scrivi_html(p_html, codice, righe_s, totali, (len(altri), tot_altri) if altri else None, note, nome_xlsx)
        reg.nuovo_lotto(codice, impronta, righe_s, [f["file"] for f in es.file])
        reg.stato_lotto(codice, "proposta", p_html, p_xlsx)
        for r in righe_s:
            reg.imposta_stato(r["chiave"], r["sorgente"], R.IN_LISTA, codice)
        reg.salva()
        _sposta(file, c["elaborati"], subito)
        es.conta("lista", codice)
        return es.chiudi("FATTO", FATTO, f"Lista {codice} pronta da approvare: {p_xlsx}")
    except FormatoErrore as e:
        if reg:
            reg.db.rollback()
        return es.chiudi("FERMO: FORMATO", FERMO_FORMATO, f"{e} · Niente è stato scritto, i file restano in «arrivi».")
    except Exception as e:
        if reg:
            reg.db.rollback()
        from .esito import traccia
        return es.chiudi("ERRORE", ERRORE, f"Errore inatteso: {e}. Niente è stato scritto.", traccia())
    finally:
        if reg:
            reg.chiudi()


def _sposta(file, dest, da_cancellare=()):
    """File letti -> elaborati/. L'estratto BPM (tutto il conto) si cancella subito se la conservazione lo prevede."""
    pref = datetime.now().strftime("%Y%m%d-%H%M%S")
    for p in file:
        if p in da_cancellare:
            os.remove(p)
        else:
            shutil.move(p, os.path.join(dest, f"{pref}_{os.path.basename(p)}"))


# =====================================================================================
# REGISTRA (solo dopo l'ok di Fabrizia)
# =====================================================================================

def registra(base, cfg, lotto=None, live=False):
    es = Esito(base, "registra" + (" --live" if live else ""))
    reg = None
    try:
        reg = R.Registro(os.path.join(base, "registro.sqlite"))
        fic = ficmod.FIC(cfg, base, live=live)
        es.conta("Fatture in Cloud", fic.modo())
        if live and not fic.scrive:
            raise FICErrore("chiesta la scrittura (--live) ma non è permessa: "
                            + ("manca il token di Fatture in Cloud" if not fic.collegato
                               else "in config.json «fic.scrittura_abilitata» è false"))
        if fic.scrive and not cfg["fic"].get("codice_nella_descrizione"):
            raise FICErrore("scrittura vera solo con «fic.codice_nella_descrizione: true»: senza il codice nella descrizione "
                            "non si può controllare in FIC che un incasso non sia già registrato")
        # 0. commissioni rimaste indietro da un giro interrotto (corrispettivo scritto, commissione no)
        if fic.scrive:
            for x in reg.commissioni_in_sospeso():
                riga = {"chiave": x["chiave"], "data": x["data"], "commissione": x["commissione"], "sorgente": "paypal"}
                fid = _gia_o_crea_commissione(fic, cfg, riga)
                reg.segna_commissione(x["chiave"], fid)
                es.nota(f"commissione rimasta indietro scritta (lista {x['lotto']}, riga {x['n']})")

        L = reg.lotto(lotto) if lotto else reg.ultimo_lotto()
        if not L:
            return es.chiudi("NIENTE DA REGISTRARE", FATTO, "Nessuna lista proposta.")
        if L["stato"] != "proposta":
            return es.chiudi("NIENTE DA REGISTRARE", FATTO, f"La lista {L['codice']} è «{L['stato']}»: niente da fare.")
        righe = reg.righe_lotto(L["codice"])
        approvata, decisioni = lista.leggi_approvazione(L["xlsx"], L["codice"], righe, cfg)
        if not approvata:
            return es.chiudi("IN ATTESA DI OK", FATTO, f"La lista {L['codice']} non è ancora approvata (cella B3 ≠ SI): "
                                                       f"non registro niente.")
        # righe da scrivere, con la voce scelta da Fabrizia per i dubbi
        da_scrivere = []
        for r in righe:
            d = decisioni.get(r["n"])
            if d and d[0] == "si":
                r = dict(r)
                if d[1]:
                    r["voci"] = _voci_con_tipo(r, d[1], cfg)
                    r["scelta_fabrizia"] = d[1]["chiave"]
                da_scrivere.append(r)
        # un ordine paga un corrispettivo solo: due righe sullo stesso ordine (pagamento doppio) non si registrano
        visti = {}
        gia_usati = reg.ordini_usati()
        for r in da_scrivere:
            o = r.get("ordine")
            if not o:
                continue
            if o in visti:
                raise ApprovazioneErrore(f"righe {visti[o]} e {r['n']} sullo stesso ordine {o}: possibile pagamento doppio. "
                                         f"Non registro niente: scrivi NO su una delle due (il rimborso si fa a mano)")
            if o in gia_usati and gia_usati[o] != r["chiave"]:
                raise ApprovazioneErrore(f"riga {r['n']}: l'ordine {o} è già abbinato a un altro incasso: possibile "
                                         f"pagamento doppio. Non registro niente: scrivi NO su questa riga")
            visti[o] = r["n"]
        es.conta("righe approvate da registrare", len(da_scrivere))
        manca = ficmod.manca_configurazione(cfg, da_scrivere)
        if manca and fic.scrive:
            raise FICErrore("in config.json mancano: " + ", ".join(manca) + " (si fissano nella call di avvio)")
        if manca:
            es.nota("per scrivere davvero mancano in config: " + ", ".join(manca))

        # controllo doppioni in FIC: il codice dell'incasso è già nella descrizione di un corrispettivo?
        corrispettivi_fic, movimenti_fic = [], []
        if fic.collegato and da_scrivere and cfg["fic"].get("codice_nella_descrizione"):
            date_ = [giorno(r["data"]) for r in da_scrivere]
            dal, al = min(date_) - timedelta(days=5), max(date_) + timedelta(days=5)
            corrispettivi_fic = fic.corrispettivi(dal, al)
            movimenti_fic = fic.prima_nota(dal, al)
        elif not fic.collegato:
            es.nota("Fatture in Cloud non collegato: controllo dei doppioni in FIC non fatto (solo registro locale)")

        prova, scritti, saltati = [], 0, 0
        for r in da_scrivere:
            gia = reg.registrata(r["chiave"])
            if gia:
                saltati += 1
                es.nota(f"riga {r['n']}: già registrata il {gia['registrato'][:10]} (lista {gia['lotto']}), non la riscrivo")
                continue
            corpo = ficmod.corpo_corrispettivo(r, cfg)
            corpo_c = ficmod.corpo_commissione(r, cfg) if r["sorgente"] == "paypal" and euro(r["commissione"]) > 0 else None
            id_fic = ficmod.gia_in_fic(corrispettivi_fic, r["chiave"])
            if id_fic:
                saltati += 1
                es.nota(f"riga {r['n']}: il codice è già in un corrispettivo di Fatture in Cloud (id {id_fic}), non lo riscrivo")
                if not fic.scrive:
                    continue
                reg.segna_corrispettivo(r, L["codice"], id_fic, "trovato in FIC")
            elif not fic.scrive:
                prova.append({"riga": r["n"], "corrispettivo": corpo, "commissione": corpo_c})
                continue
            else:
                fid = fic.crea_corrispettivo(corpo)
                reg.segna_corrispettivo(r, L["codice"], fid, "scritto")
                scritti += 1
            if corpo_c:
                cid = ficmod.gia_in_fic(movimenti_fic, r["chiave"]) or fic.crea_movimento(corpo_c)
                reg.segna_commissione(r["chiave"], cid)

        if not fic.scrive:
            p = os.path.join(cartelle(base)["prove-a-vuoto"], f"{L['codice']}.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump(prova, f, ensure_ascii=False, indent=1)
            es.conta("corrispettivi che scriverei", len(prova))
            es.conta("commissioni che scriverei", sum(1 for x in prova if x["commissione"]))
            es.conta("saltate (già registrate)", saltati)
            return es.chiudi("PROVA A VUOTO", FATTO, f"Niente scritto in Fatture in Cloud ({fic.modo()}). "
                                                      f"Quello che scriverei è in {p}")

        # tutto scritto: chiudo la lista e le decisioni di Fabrizia
        for r in righe:
            d = decisioni.get(r["n"], ("info", None))[0]
            if d == "no":
                reg.imposta_stato(r["chiave"], r["sorgente"], R.CHIUSA, L["codice"])
                if r["esito"] == abbina.PRONTA:   # su un dubbio l'ordine è solo un sospetto: resta libero
                    reg.usa_ordine(r.get("ordine"), r["chiave"], "chiusa da Fabrizia")
                reg.stato_riga(L["codice"], r["n"], "non registrata (NO)")
            elif d == "aperta":
                reg.imposta_stato(r["chiave"], r["sorgente"], R.APERTA, L["codice"])
                reg.stato_riga(L["codice"], r["n"], "aperta")
            elif d == "info":
                reg.imposta_stato(r["chiave"], r["sorgente"], R.CHIUSA, L["codice"])
                reg.usa_ordine(r.get("ordine"), r["chiave"], r["esito"])
        reg.stato_lotto(L["codice"], "registrata")
        reg.salva()
        es.conta("corrispettivi scritti", scritti)
        es.conta("saltate (già registrate)", saltati)
        return es.chiudi("FATTO", FATTO, f"Lista {L['codice']} registrata: {scritti} corrispettivi scritti in Fatture in Cloud.")
    except ApprovazioneErrore as e:
        return es.chiudi("FERMO: APPROVAZIONE", FERMO_APPROVAZIONE, f"{e}")
    except FICErrore as e:
        n = len(reg.registrate_lotto(lotto or (reg.ultimo_lotto() or {}).get("codice"))) if reg else 0
        return es.chiudi("FERMO: FATTURE IN CLOUD", FERMO_FIC,
                         f"{e} · Registrate finora in questa lista: {n} (ognuna salvata nel registro subito dopo la "
                         f"scrittura). Le altre non sono state scritte: rilanciando riparte da dove si è fermato.")
    except Exception as e:
        from .esito import traccia
        return es.chiudi("ERRORE", ERRORE, f"Errore inatteso: {e}", traccia())
    finally:
        if reg:
            reg.chiudi()


def _voci_con_tipo(r, tipo, cfg):
    """Il Tipo scelto da Fabrizia per un dubbio vale solo per la parte in dubbio (copie da 1 €, foto, articoli non
    riconosciuti); le voci di abbonamento già riconosciute restano con la loro IVA (ordine misto = due aliquote)."""
    per_chiave = {v["chiave"]: v for v in cfg["voci"]}
    nuovo = lambda lordo: {"chiave": tipo["chiave"], "descrizione_fic": tipo["descrizione_fic"], "iva": tipo["iva"],
                           "lordo": str(euro(lordo))}
    voci, applicato = [], False
    for v in r.get("voci") or []:
        c = per_chiave.get(v["chiave"], {})
        if c.get("copia") or c.get("sempre_dubbio"):
            voci.append(nuovo(v["lordo"]))
            applicato = True
        else:
            voci.append(v)
    resto = euro(r["lordo"]) - sum((euro(v["lordo"]) for v in voci), Decimal(0))
    if resto < 0:
        raise ApprovazioneErrore(f"riga {r['n']}: le voci dell'ordine superano l'incasso: va registrata a mano")
    if resto > 0:
        voci.append(nuovo(resto))
        applicato = True
    if not applicato and tipo["chiave"] not in {v["chiave"] for v in voci}:
        raise ApprovazioneErrore(f"riga {r['n']}: il Tipo «{tipo['chiave']}» non corrisponde alle voci dell'ordine "
                                 f"({', '.join(v['chiave'] for v in voci)}): va registrata a mano")
    return voci


def _gia_o_crea_commissione(fic, cfg, riga):
    d = giorno(riga["data"])
    esistente = ficmod.gia_in_fic(fic.prima_nota(d - timedelta(days=3), d + timedelta(days=3)), riga["chiave"])
    return esistente or fic.crea_movimento(ficmod.corpo_commissione(riga, cfg))


# =====================================================================================
# ANNULLA (il tasto per annullare una lista registrata)
# =====================================================================================

def annulla(base, cfg, lotto, live=False):
    es = Esito(base, f"annulla {lotto}" + (" --live" if live else ""))
    reg = None
    try:
        reg = R.Registro(os.path.join(base, "registro.sqlite"))
        fic = ficmod.FIC(cfg, base, live=live)
        fatte = reg.registrate_lotto(lotto)
        if not fatte:
            return es.chiudi("NIENTE DA ANNULLARE", FATTO, f"Nella lista {lotto} non c'è niente registrato da Più Otto.")
        if not fic.scrive:
            for x in fatte:
                es.nota(f"riga {x['n']}: toglierei corrispettivo {x['fic_corrispettivo_id']}"
                        + (f" e commissione {x['fic_commissione_id']}" if x["fic_commissione_id"] else ""))
            return es.chiudi("PROVA A VUOTO", FATTO, f"Niente tolto ({fic.modo()}): {len(fatte)} registrazioni da annullare.")
        for x in fatte:
            if x["come"] == "scritto":
                _togli(fic.elimina_corrispettivo, x["fic_corrispettivo_id"], es)
                if x["fic_commissione_id"]:
                    _togli(fic.elimina_movimento, x["fic_commissione_id"], es)
            reg.togli_registrata(x["chiave"])
            reg.libera_ordine(x["chiave"])
            reg.imposta_stato(x["chiave"], x["sorgente"], R.APERTA, lotto)
            reg.salva()
        reg.stato_lotto(lotto, "annullata")
        reg.salva()
        return es.chiudi("FATTO", FATTO, f"Lista {lotto} annullata: {len(fatte)} registrazioni tolte da Fatture in Cloud; "
                                         f"tornano nella prossima lista.")
    except FICErrore as e:
        return es.chiudi("FERMO: FATTURE IN CLOUD", FERMO_FIC, f"{e} · Annullamento interrotto: rilanciare.")
    except Exception as e:
        from .esito import traccia
        return es.chiudi("ERRORE", ERRORE, f"Errore inatteso: {e}", traccia())
    finally:
        if reg:
            reg.chiudi()


def _togli(elimina, fid, es):
    """Annullamento ripreso dopo un'interruzione: se FIC dice «non trovato», era già stato tolto."""
    try:
        elimina(fid)
    except FICErrore as e:
        if e.codice != 404:
            raise
        es.nota(f"{fid} non c'era più in Fatture in Cloud (già tolto da un annullamento interrotto)")


# =====================================================================================
# CONFIGURA (call di avvio, sola lettura)
# =====================================================================================

def configura(base, cfg):
    es = Esito(base, "configura")
    try:
        fic = ficmod.FIC(cfg, base, live=False)
        if not fic.collegato:
            return es.chiudi("FERMO: FATTURE IN CLOUD", FERMO_FIC, "Manca il token di Fatture in Cloud nel file .env della "
                                                                   "cartella di lavoro (FIC_TOKEN, FIC_COMPANY_ID).")
        conti = fic.conti()
        aliquote = fic.aliquote()
        oggi = date.today()
        recenti = [r for r in fic.corrispettivi(oggi - timedelta(days=45), oggi)
                   if "abbonament" in (r.get("description") or "").lower()][-10:]
        proposta = {
            "conti": [{"id": x.get("id"), "nome": x.get("name")} for x in conti],
            "aliquote": [{"id": x.get("id"), "valore": x.get("value"), "descrizione": x.get("description")} for x in aliquote],
            "corrispettivi_di_esempio": [{"data": r.get("date"), "descrizione": r.get("description"), "tipo": r.get("type"),
                                          "centro_ricavo": r.get("rc_center"),
                                          "conto": (r.get("payment_account") or {}).get("name"),
                                          "conto_id": (r.get("payment_account") or {}).get("id"),
                                          "voci": [{"categoria": i.get("category"), "iva": (i.get("vat") or {}).get("value"),
                                                    "iva_id": (i.get("vat") or {}).get("id")}
                                                   for i in (r.get("items_list") or [])]} for r in recenti],
        }
        p = os.path.join(base, "configurazione-letta-da-fic.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(proposta, f, ensure_ascii=False, indent=1)
        es.conta("conti", len(conti))
        es.conta("aliquote", len(aliquote))
        es.conta("corrispettivi di esempio", len(recenti))
        return es.chiudi("FATTO", FATTO, f"Letto da Fatture in Cloud (sola lettura) in {p}: da qui si riempie la parte "
                                         f"«fic» di config.json, insieme a Fabrizia.")
    except FICErrore as e:
        return es.chiudi("FERMO: FATTURE IN CLOUD", FERMO_FIC, str(e))
    except Exception as e:
        from .esito import traccia
        return es.chiudi("ERRORE", ERRORE, f"Errore inatteso: {e}", traccia())

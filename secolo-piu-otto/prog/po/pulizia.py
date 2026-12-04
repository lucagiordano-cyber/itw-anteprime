"""Conservazione dei dati con i nomi (nomina art. 28, Allegato I «Per quanto»; rilettura assistenti-rischi 26/11/2026).

- Dopo `conservazione.giorni` (90): via ordini, movimenti e righe delle liste chiuse dal registro, e i file in
  elaborati/, liste/, prove-a-vuoto/, fine-mese/. Restano solo i registri senza nomi: chiavi, registrate, ordini_usati.
- Una chiave ancora aperta oltre i 90 giorni si chiude («scaduta senza decisione») e si dice nell'esito.
- Cancellazione vera (PRAGMA secure_delete + VACUUM), non Cestino.

ACCESA SOLO con `conservazione.cancella_automatica: true` (spenta di default: la regola R03 di ITW vieta di
cancellare in modo definitivo senza l'ok di Luca; serve un'eccezione scritta per la cartella dei dati del Secolo).
Da spenta conta cosa cancellerebbe e lo scrive nell'esito, così il ritardo non passa in silenzio.
"""
import os
from datetime import date, datetime, timedelta

from . import registro as R

CARTELLE = ("elaborati", "liste", "prove-a-vuoto", "fine-mese")


def pulisci(base, cfg, reg, es, oggi=None):
    c = cfg.get("conservazione") or {}
    giorni = int(c.get("giorni") or 90)
    attiva = bool(c.get("cancella_automatica"))
    oggi = oggi or date.today()
    limite = oggi - timedelta(days=giorni)
    lim_txt = limite.isoformat()
    db = reg.db

    vecchi_file = []
    for cart in CARTELLE:
        p = os.path.join(base, cart)
        if not os.path.isdir(p):
            continue
        for nome in os.listdir(p):
            f = os.path.join(p, nome)
            if os.path.isfile(f) and datetime.fromtimestamp(os.path.getmtime(f)).date() < limite:
                vecchi_file.append(f)
    n_ordini = db.execute("SELECT COUNT(*) FROM ordini WHERE substr(aggiornato,1,10) < ?", (lim_txt,)).fetchone()[0]
    n_mov = db.execute("SELECT COUNT(*) FROM movimenti WHERE substr(visto,1,10) < ?", (lim_txt,)).fetchone()[0]
    lotti_vecchi = [r[0] for r in db.execute("SELECT codice FROM lotti WHERE substr(creato,1,10) < ? AND stato != 'proposta'",
                                             (lim_txt,))]
    aperte_vecchie = [r[0] for r in db.execute(
        "SELECT k.chiave FROM chiavi k JOIN movimenti m ON m.chiave=k.chiave "
        "WHERE k.stato IN (?,?,?) AND substr(m.visto,1,10) < ?", (R.IN_LISTA, R.APERTA, R.ALTRO, lim_txt))]
    totale = len(vecchi_file) + n_ordini + n_mov + len(lotti_vecchi)
    if not totale:
        return 0
    if not attiva:
        es.nota(f"conservazione: {totale} elementi con nomi oltre {giorni} giorni da cancellare, ma la cancellazione "
                f"automatica è spenta (config conservazione.cancella_automatica)")
        return 0
    for k in aperte_vecchie:
        db.execute("UPDATE chiavi SET stato=?, aggiornato=? WHERE chiave=?", (R.CHIUSA, R.ora(), k))
    if aperte_vecchie:
        es.nota(f"conservazione: {len(aperte_vecchie)} incassi rimasti senza decisione oltre {giorni} giorni chiusi")
    db.execute("DELETE FROM ordini WHERE substr(aggiornato,1,10) < ?", (lim_txt,))
    db.execute("DELETE FROM movimenti WHERE substr(visto,1,10) < ?", (lim_txt,))
    for L in lotti_vecchi:
        db.execute("DELETE FROM righe WHERE lotto=?", (L,))
    db.commit()
    db.execute("VACUUM")
    for f in vecchi_file:
        os.remove(f)
    es.conta("cancellati per scadenza (90 giorni)", totale)
    return totale

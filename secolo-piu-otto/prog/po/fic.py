"""Collegamento a Fatture in Cloud (API v2 ufficiali, specifica openapi-fattureincloud letta il 26/11/2026).

Tre modi, dal più sicuro:
- scollegato: niente token -> nessuna chiamata; la registrazione è solo una prova a vuoto.
- sola lettura: token presente, scrittura spenta -> legge (corrispettivi, prima nota, conti), non scrive.
- scrittura: token + `scrittura_abilitata: true` in config + `--live` sulla riga di comando. Tutte e tre.

Ogni risposta diversa da 200 ferma il giro (FICErrore) con il codice e le prime righe della risposta.
Il token non si scrive mai nei log.
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from .base import FICErrore, euro, fmt_euro


def leggi_env(percorso):
    env = {}
    if percorso and os.path.exists(percorso):
        for riga in open(percorso, encoding="utf-8"):
            riga = riga.strip()
            if riga and not riga.startswith("#") and "=" in riga:
                k, v = riga.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


class FIC:
    def __init__(self, cfg, cartella_lavoro, live=False):
        f = cfg["fic"]
        env = leggi_env(os.path.join(cartella_lavoro, ".env"))
        self.token = env.get("FIC_TOKEN") or None
        self.company_id = env.get("FIC_COMPANY_ID") or f.get("company_id")
        self.base = (env.get("FIC_BASE_URL") or f["base_url"]).rstrip("/")
        self.cfg = f
        self.collegato = bool(self.token and self.company_id)
        self.scrive = bool(live and self.collegato and f.get("scrittura_abilitata"))
        self.chiamate = 0

    def modo(self):
        if self.scrive:
            return "scrittura"
        return "sola lettura" if self.collegato else "scollegato (prova a vuoto)"

    # ---------- chiamate ----------
    def _req(self, metodo, percorso, corpo=None, **q):
        if not self.collegato:
            raise FICErrore("Fatture in Cloud non è collegato (manca il token): chiamata non fatta")
        if metodo != "GET" and not self.scrive:
            raise FICErrore(f"scrittura in Fatture in Cloud non permessa in questo modo ({self.modo()})")
        url = f"{self.base}/c/{self.company_id}{percorso}" + ("?" + urllib.parse.urlencode(q) if q else "")
        dati = json.dumps(corpo).encode() if corpo is not None else None
        for tentativo in range(6):
            r = urllib.request.Request(url, data=dati, method=metodo, headers={
                "Authorization": f"Bearer {self.token}", "Accept": "application/json", "Content-Type": "application/json",
                "User-Agent": "PiuOtto/1"})
            self.chiamate += 1
            try:
                with urllib.request.urlopen(r, timeout=60) as resp:
                    testo = resp.read().decode() or "{}"
                    return json.loads(testo)
            except urllib.error.HTTPError as e:
                if e.code == 429 and tentativo < 5:
                    time.sleep(2 * (tentativo + 1))
                    continue
                raise FICErrore(f"{metodo} {percorso}: risposta {e.code} · {e.read().decode(errors='replace')[:300]}", e.code)
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                raise FICErrore(f"{metodo} {percorso}: Fatture in Cloud non risponde ({e})")
            except json.JSONDecodeError:
                raise FICErrore(f"{metodo} {percorso}: risposta non leggibile")
        raise FICErrore(f"{metodo} {percorso}: troppe richieste (429) anche dopo 6 tentativi")

    def _tutte_le_pagine(self, percorso, **q):
        out, pagina = [], 1
        while True:
            r = self._req("GET", percorso, page=pagina, per_page=100, **q)
            if "data" not in r:
                raise FICErrore(f"GET {percorso}: risposta senza «data»")
            out += r["data"]
            ultima = r.get("last_page") or 1
            if pagina >= ultima:
                return out
            pagina += 1
            if pagina > 500:
                raise FICErrore(f"GET {percorso}: più di 500 pagine, mi fermo")

    # ---------- letture ----------
    def corrispettivi(self, dal, al):
        return self._tutte_le_pagine("/receipts", fieldset="detailed",
                                     q=f"date >= '{dal.isoformat()}' and date <= '{al.isoformat()}'")

    def prima_nota(self, dal, al):
        r = self._req("GET", "/cashbook", date_from=dal.isoformat(), date_to=al.isoformat())
        if "data" not in r:
            raise FICErrore("GET /cashbook: risposta senza «data»")
        return r["data"]

    def conti(self):
        return self._req("GET", "/settings/payment_accounts").get("data", [])

    def aliquote(self):
        return self._req("GET", "/info/vat_types").get("data", [])

    # ---------- scritture ----------
    def crea_corrispettivo(self, corpo):
        r = self._req("POST", "/receipts", corpo)
        fid = (r.get("data") or {}).get("id")
        if not fid:
            raise FICErrore(f"POST /receipts: risposta senza id ({str(r)[:200]})")
        return fid

    def crea_movimento(self, corpo):
        r = self._req("POST", "/cashbook", corpo)
        fid = (r.get("data") or {}).get("id")
        if not fid:
            raise FICErrore(f"POST /cashbook: risposta senza id ({str(r)[:200]})")
        return fid

    def elimina_corrispettivo(self, fid):
        self._req("DELETE", f"/receipts/{fid}")

    def elimina_movimento(self, fid):
        self._req("DELETE", f"/cashbook/{fid}")


# ---------- corpi delle richieste (uguali in prova a vuoto e in scrittura) ----------

def _conto(cfg, conto):
    return cfg["fic"]["conto_paypal_id"] if conto == "paypal" else cfg["fic"]["conto_bpm_id"]


def manca_configurazione(cfg, righe):
    """Cosa manca in config per scrivere davvero (si sistema nella call di avvio con «configura»)."""
    f, manca = cfg["fic"], []
    if any(r["conto"] == "paypal" for r in righe) and not f.get("conto_paypal_id"):
        manca.append("conto PayPal (fic.conto_paypal_id)")
    if any(r["conto"] == "bpm" for r in righe) and not f.get("conto_bpm_id"):
        manca.append("conto Banco BPM (fic.conto_bpm_id)")
    for iva in sorted({str(v["iva"]) for r in righe for v in r["voci"]}):
        if not (f.get("iva_id") or {}).get(iva):
            manca.append(f"aliquota IVA {iva}% (fic.iva_id.{iva})")
    return manca


def corpo_corrispettivo(riga, cfg):
    from .base import scorporo
    f = cfg["fic"]
    voci, netto_tot, iva_tot = [], 0, 0
    for v in riga["voci"]:
        netto, iva = scorporo(v["lordo"], v["iva"])
        netto_tot += netto
        iva_tot += iva
        voce = {"amount_net": float(netto), "amount_gross": float(euro(v["lordo"])),
                "vat": {"id": (f.get("iva_id") or {}).get(str(v["iva"])), "value": v["iva"]}}
        if f.get("categoria_voce"):
            voce["category"] = f["categoria_voce"]
        voci.append(voce)
    desc = " + ".join(v["descrizione_fic"] for v in riga["voci"])
    if f.get("codice_nella_descrizione"):
        desc += f" · {'PayPal' if riga['sorgente'] == 'paypal' else 'bonifico'} {riga['chiave']}"
    corpo = {"date": riga["data"], "type": f["tipo_corrispettivo"], "description": desc,
             "use_gross_prices": True, "amount_net": float(netto_tot), "amount_vat": float(iva_tot),
             "amount_gross": float(euro(riga["lordo"])), "payment_account": {"id": _conto(cfg, riga["conto"])},
             "items_list": voci}
    if f.get("centro_ricavo"):
        corpo["rc_center"] = f["centro_ricavo"]
    return {"data": corpo}


def corpo_commissione(riga, cfg):
    f = cfg["fic"]
    desc = f["descrizione_commissione"]
    if f.get("codice_nella_descrizione"):
        desc += f" · PayPal {riga['chiave']}"
    return {"data": {"date": riga["data"], "description": desc, "kind": "cashbook", "type": "out",
                     "amount_out": float(euro(riga["commissione"])), "payment_account_out": {"id": _conto(cfg, "paypal")}}}


def gia_in_fic(lista, chiave):
    """Il codice dell'incasso compare già nella descrizione di un corrispettivo o movimento letto da FIC?"""
    import re
    schema = re.compile(r"(?<![\w-])" + re.escape(chiave) + r"(?![\w-])")   # codice intero: «K» non trova «K-2»
    for x in lista:
        if schema.search(x.get("description") or ""):
            return x.get("id")
    return None

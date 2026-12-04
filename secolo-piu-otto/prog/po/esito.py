"""Ogni giro scrive un esito, anche quando non c'è niente da fare o si ferma.

- esiti.jsonl: una riga per giro (storico, si legge col briefing del mattino);
- ESITO-ULTIMO.txt: l'ultimo esito in chiaro.
Niente nomi di abbonati qui dentro: solo conteggi, nomi dei file, codici delle liste e numeri di riga.
"""
import json
import os
import socket
import traceback
from datetime import datetime

# codici di uscita: chi lancia il programma (launchd, routine) capisce senza leggere il testo
FATTO, FERMO_FORMATO, FERMO_FIC, FERMO_APPROVAZIONE, ERRORE = 0, 2, 3, 4, 1
FATTO_CON_ERRORI = 5   # fine mese andato a buon fine ma con differenze senza motivo da guardare


class Esito:
    def __init__(self, cartella, comando):
        self.cartella = cartella
        self.comando = comando
        self.inizio = datetime.now()
        self.file = []
        self.conti = {}
        self.note = []
        self.stato = None
        self.messaggio = ""
        self.codice = None
        # subito «IN CORSO»: se il programma viene interrotto a metà, l'ultimo esito non resta un «FATTO» vecchio
        try:
            os.makedirs(cartella, exist_ok=True)
            with open(os.path.join(cartella, "ESITO-ULTIMO.txt"), "w", encoding="utf-8") as f:
                f.write(f"Più Otto · {comando} · {self.inizio.strftime('%d/%m/%Y %H:%M')}\nESITO: IN CORSO (o interrotto "
                        f"a metà se resta così)\n")
        except OSError:
            pass   # se non si scrive nemmeno qui, chiudi() fallirà e l'errore arriverà a chi ha lanciato il programma

    def file_letto(self, nome, tipo, impronta, righe):
        self.file.append({"file": nome, "tipo": tipo, "sha256": impronta[:16], "righe": righe})

    def conta(self, chiave, n):
        self.conti[chiave] = n

    def nota(self, testo):
        self.note.append(testo)

    def chiudi(self, stato, codice, messaggio, dettaglio=None):
        self.stato, self.codice, self.messaggio = stato, codice, messaggio
        riga = {"quando": self.inizio.isoformat(timespec="seconds"), "fine": datetime.now().isoformat(timespec="seconds"),
                "mac": socket.gethostname(), "comando": self.comando, "stato": stato, "codice_uscita": codice,
                "messaggio": messaggio, "file": self.file, "conti": self.conti, "note": self.note}
        if dettaglio:
            riga["dettaglio"] = dettaglio[-4000:]
        os.makedirs(self.cartella, exist_ok=True)
        with open(os.path.join(self.cartella, "esiti.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(riga, ensure_ascii=False) + "\n")
        testo = [f"Più Otto · {self.comando} · {self.inizio.strftime('%d/%m/%Y %H:%M')}",
                 f"ESITO: {stato} (codice {codice})", messaggio]
        for f_ in self.file:
            testo.append(f"  file {f_['file']} ({f_['tipo']}, {f_['righe']} righe)")
        for k, v in self.conti.items():
            testo.append(f"  {k}: {v}")
        for n in self.note:
            testo.append(f"  · {n}")
        with open(os.path.join(self.cartella, "ESITO-ULTIMO.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(testo) + "\n")
        print("\n".join(testo))
        return codice


def traccia():
    return traceback.format_exc()

/* Studio 9, anteprima: al posto del server risponde questo file. Quello che si scrive non esce dal dispositivo:
   nome, mail e telefono non vengono nemmeno tenuti; le prenotazioni finte spariscono chiudendo la scheda. */
(() => {
  const PRENOTA = new URL('.', document.currentScript.src).pathname;      // …/prenota/
  const CODICE = 'SANCTUARY-PROVA', CHIAVE = 'studio9-prova';
  const LEZIONI = [{"id": 1, "disciplina": "Pilates Mat", "giorno": "2027-01-24", "ora": "09:30", "prezzo_brunch": null, "prezzo": 2000, "versione": 1, "liberi": 10}, {"id": 2, "disciplina": "Running Club", "giorno": "2027-01-24", "ora": "09:45", "prezzo_brunch": null, "prezzo": 2000, "versione": 1, "liberi": 16}, {"id": 3, "disciplina": "Yoga", "giorno": "2027-01-24", "ora": "10:30", "prezzo_brunch": null, "prezzo": 2000, "versione": 1, "liberi": 0}, {"id": 4, "disciplina": "Yoga", "giorno": "2027-02-20", "ora": "09:30", "prezzo_brunch": null, "prezzo": 2000, "versione": 1, "liberi": 1}, {"id": 5, "disciplina": "Pilates Mat", "giorno": "2027-02-20", "ora": "10:30", "prezzo_brunch": null, "prezzo": 2000, "versione": 1, "liberi": 12}, {"id": 6, "disciplina": "Running Club", "giorno": "2027-02-20", "ora": "16:00", "prezzo_brunch": null, "prezzo": 2000, "versione": 1, "liberi": 25}];
  let memoria = [];                                                       // riserva, se il browser non lascia usare sessionStorage
  const leggi = () => { try { return JSON.parse(sessionStorage.getItem(CHIAVE)) || []; } catch { return memoria; } };
  const scrivi = v => { memoria = v; try { sessionStorage.setItem(CHIAVE, JSON.stringify(v)); } catch {} };
  const no = (tipo, messaggio, extra) => ({ ok: false, tipo, messaggio, ...extra });
  const occupa = p => p.stato === 'attiva';
  const lezione = id => LEZIONI.find(l => l.id === id);
  const pubblica = ({ liberi, ...l }) => l;
  const restano = l => Math.max(0, l.liberi - leggi().filter(p => p.lezione === l.id && occupa(p)).length);
  const cambia = (codice, come) => scrivi(leggi().map(p => p.codice === codice ? { ...p, ...come(p) } : p));
  const uguale = v => String(v || '').replace(/\s/g, '').toLowerCase() === CODICE.toLowerCase();
  const socio = d => uguale(d.codice) ? { ok: true } : no('socio', 'Il codice non risulta valido. Controlla di averlo scritto come lo hai ricevuto.');

  function trova(codice) { const p = leggi().find(x => x.codice === codice); return p && { p, l: lezione(p.lezione) }; }
  const linkNo = () => no('codice', 'Questo link non è valido. Aprilo di nuovo dalla mail di conferma.');

  function prenota(d) {
    if (d.nota) return no('errore', 'Non siamo riusciti a completare la prenotazione. Ricarica la pagina e riprova.');
    const campi = {}, t = v => String(v || '').trim();
    if (t(d.nome).length < 2) campi.nome = 'Manca questo dato.';
    if (!/^[^\s@]+@[a-z0-9]([a-z0-9.-]*[a-z0-9])?\.[a-z]{2,}$/i.test(t(d.mail))) campi.mail = 'Controlla la mail: così non è completa.';
    const cifre = t(d.telefono).replace(/\D/g, '');
    if (!/^\+?[\d\s./()-]+$/.test(t(d.telefono)) || cifre.length < 6 || cifre.length > 15) campi.telefono = 'Controlla il numero di telefono.';
    if (d.privacy !== true) campi.privacy = 'Serve per prenotare.';
    if (Object.keys(campi).length) return no('campi', 'Controlla i campi segnati.', { campi });
    const daSocio = d.modo === 'socio';
    if (daSocio && !uguale(d.codice)) return socio(d);
    const l = lezione(d.lezione);
    if (!l) return no('non_trovata', "Questa lezione non c'è più. Scegli un'altra lezione.");
    let p = leggi().find(x => x.richiesta === d.richiesta);              // doppio clic: stesso posto
    if (!p) {
      if (!restano(l)) return no('piena', "Questa lezione è al completo. Scegli un'altra lezione.");
      const totale = d.formula === 'brunch' ? l.prezzo_brunch : l.prezzo;
      if (totale == null) return no('formula', 'Questa lezione non prevede il brunch.');
      const importo = totale - (daSocio ? l.prezzo : 0);
      p = { codice: S9.richiesta(), richiesta: d.richiesta, lezione: l.id, formula: d.formula, importo, pagamento: importo ? 'attesa' : 'gratis', stato: 'attiva' };
      scrivi([...leggi(), p]);
    }
    const r = { ok: true, ...pubblica(l), codice: p.codice, importo: p.importo, formula: p.formula, pagamento: p.pagamento, mail: true };
    return p.pagamento === 'attesa' ? { ...r, url: PRENOTA + 'pagamento-prova/#' + p.codice } : r;
  }

  function ritorno(d, azione) {
    const x = trova(d.codice);
    if (!x) return linkNo();
    if (x.p.pagamento === 'attesa' && azione === 'paga') cambia(d.codice, () => ({ pagamento: 'pagato' }));
    if (x.p.pagamento === 'attesa' && azione === 'indietro') cambia(d.codice, () => ({ pagamento: 'scaduta', stato: 'disdetta' }));
    const { p, l } = trova(d.codice);
    return { ok: true, ...pubblica(l), pagamento: p.pagamento, importo: p.importo, formula: p.formula, attiva: occupa(p) };
  }

  function disdetta(d, fai) {
    const x = trova(d.codice);
    if (!x) return linkNo();
    if (x.p.pagamento === 'attesa') return no('attesa', 'Stiamo controllando il pagamento.');
    if (fai && occupa(x.p)) cambia(d.codice, p => ({ stato: 'disdetta', pagamento: p.pagamento === 'pagato' ? 'rimborso' : p.pagamento }));
    return { ok: true, ...pubblica(x.l), stato: trova(d.codice).p.stato, mail: true };
  }

  const ROTTE = {
    '/api/lezioni': () => ({ ok: true, prova: true, soci: true, online: true, sito_url: PRENOTA.replace(/prenota\/$/, ''), contatto: '', lezioni: LEZIONI.map(l => ({ ...l, liberi: restano(l) })) }),
    '/api/socio': socio, '/api/prenota': prenota,
    '/api/stato': d => ritorno(d, 'stato'), '/api/paga': d => ritorno(d, 'paga'), '/api/indietro': d => ritorno(d, 'indietro'),
    '/api/disdetta/vedi': d => disdetta(d, false), '/api/disdetta': d => disdetta(d, true),
  };
  S9.chiama = async (url, dati) => {
    await new Promise(r => setTimeout(r, url === '/api/lezioni' ? 0 : 350));      // il tempo di un server vero
    return ROTTE[url] ? ROTTE[url](dati || {}) : no('non_trovata', "Questa pagina non c'è.");
  };

  // chi prova non può conoscere il codice dei soci: glielo si dice sotto il campo
  addEventListener('DOMContentLoaded', () => {
    const casa = document.querySelector('#socio .cp');
    if (casa) casa.after(S9.el('p', { class: 'nota' }, 'Per provare scrivi ', S9.el('b', {}, CODICE), '.'));
  });
})();

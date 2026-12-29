/* Aprire il link non disdice niente: il codice sta dopo il # (non arriva nei log) e serve il clic sul tasto. */
(() => {
  const { $, quando, chiama } = S9;
  const tit = $('#tit'), che = $('#che'), testo = $('#testo'), avviso = $('#avviso'), si = $('#si'), torna = $('#torna');
  const codice = () => location.hash.slice(1);
  function mostra(titolo, riga, l, tasto) {
    tit.textContent = titolo; testo.textContent = riga; avviso.textContent = '';
    che.hidden = !l; if (l) che.textContent = `${l.disciplina}, ${quando(l)}`;
    si.hidden = !tasto; if (tasto) si.textContent = tasto;
    torna.hidden = !!tasto;
  }
  const STATI = {
    attiva: l => mostra('Disdici la prenotazione?', 'Il posto torna libero per qualcun altro.', l, 'Disdici'),
    disdetta: l => mostra('Prenotazione annullata.', 'Il posto è di nuovo libero.', l),
    lezione_annullata: l => mostra('Lezione annullata.', 'Studio 9 ha annullato questa lezione: non devi fare niente.', l),
    tardi: l => mostra('Non si può più disdire.', 'La lezione è già iniziata o sta per iniziare.', l),
  };
  async function apri() {
    if (!codice()) return mostra('Link non valido.', 'Aprilo di nuovo dalla mail di conferma.');
    const r = await chiama('/api/disdetta/vedi', { codice: codice() });
    if (r.ok) return STATI[r.stato](r);
    if (r.tipo === 'codice') return mostra('Link non valido.', 'Aprilo di nuovo dalla mail di conferma.');
    mostra('Riprova tra un momento.', r.messaggio, null, 'Riprova');
  }
  si.addEventListener('click', async () => {
    if (si.textContent === 'Riprova') return apri();
    si.disabled = true; si.textContent = 'Disdico…'; avviso.textContent = '';
    const r = await chiama('/api/disdetta', { codice: codice() });
    si.disabled = false; si.textContent = 'Disdici';
    if (r.ok) {
      mostra('Prenotazione annullata.', r.mail && !$('.prova') ? 'Ti abbiamo mandato la conferma.' : 'Il posto è di nuovo libero.', r);
      tit.focus();
    } else if (STATI[r.tipo]) apri();
    else avviso.textContent = r.messaggio + (r.tipo === 'rete' ? ' La prenotazione potrebbe essere ancora attiva.' : '');
  });
  addEventListener('hashchange', apri);
  apri();
})();

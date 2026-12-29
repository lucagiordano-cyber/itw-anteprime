(() => {
  const { $, el, chiama, euro, quando } = S9;
  const codice = location.hash.slice(1), prova = /\/pagamento-prova\/?$/.test(location.pathname);
  let tentativi = 0;
  async function mostra(azione) {
    $('#paga').disabled = $('#indietro').disabled = true;
    const r = await chiama('/api/' + azione, { codice });
    if (r.ok && prova && r.pagamento !== 'attesa') return location.replace('../grazie/#' + codice);
    const attesa = r.pagamento === 'attesa', confermata = r.attiva && !attesa;
    const checkout = prova && attesa;
    $('#tit').textContent = !r.ok ? r.messaggio
      : checkout ? 'Pagamento di prova.'
      : attesa ? 'Stiamo controllando il pagamento.'
      : confermata ? 'Posto prenotato.'
      : r.pagamento === 'scaduta' ? 'Non hai pagato: il posto non è prenotato.'
      : r.pagamento === 'rimborso' ? 'Studio 9 ti contatta per il rimborso.' : 'Prenotazione annullata.';
    const righe = r.ok ? [`${r.disciplina}, ${quando(r)}`, r.formula === 'brunch' ? 'Lezione e brunch' : 'Solo lezione', 'Totale ' + euro(r.importo)] : [];
    if (checkout) righe.push('Qui non si paga davvero.');
    if (confermata) righe.push('Ci vediamo a The\u00a0Sanctuary, Via\u00a0delle Terme di\u00a0Traiano\u00a04a.');
    $('#dati').replaceChildren(...righe.map(x => el('span', {}, x)));
    $('#paga').hidden = $('#indietro').hidden = !checkout;
    $('#paga').disabled = $('#indietro').disabled = false;
    $('#torna').hidden = checkout;
    $('#disdici').hidden = !confermata;
    $('#disdici').href = '../disdici/#' + codice;
    if (!prova && (attesa || r.tipo === 'rete') && ++tentativi < 30) setTimeout(() => mostra('stato'), 2000);
  }
  $('#paga').onclick = () => mostra('paga');
  $('#indietro').onclick = () => mostra('indietro');
  mostra(/\/indietro\/?$/.test(location.pathname) ? 'indietro' : 'stato');
})();

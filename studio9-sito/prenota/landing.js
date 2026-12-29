(() => {
  const { $, el, giorno, euro, quando, richiesta, chiama, segna } = S9;
  const fin = $('#fin'), modulo = $('#modulo'), esito = $('#esito'), avviso = $('#f-avviso'), invia = $('button[type=submit]', modulo);
  let online, valido;
  let prova = false, scelta = null, codiceRichiesta = '', occupato = false;
  const DA_HOME = { mat: 'Pilates Mat', yoga: 'Yoga', running: 'Running Club' };      // dalla home si arriva già sulla disciplina toccata: /?lezione=yoga#prenota
  let tutte = [], filtro = DA_HOME[new URLSearchParams(location.search).get('lezione')] || '';          // filtro = nome della disciplina scelta, vuoto = tutte

  /* ---------- le lezioni ---------- */
  async function carica() {
    const box = $('#lezioni'), r = await chiama('/api/lezioni');
    if (!r.ok) {
      box.replaceChildren(el('div', {}, el('p', { class: 'avv' }, 'Non riusciamo a mostrare le lezioni. Controlla la rete e riprova.'),
        el('p', {}, el('button', { class: 'bt2', type: 'button', onclick: carica }, 'Riprova'))));
      return;
    }
    prova = r.prova;
    online = r.online;
    $('#modi').hidden = $('#dom-socio').hidden = !r.soci;
    document.querySelectorAll('[data-sito]').forEach(a => { a.href = r.sito_url; });
    const ct = $('#contatto');
    ct.hidden = !r.contatto;
    if (r.contatto) { ct.textContent = r.contatto; ct.href = (r.contatto.includes('@') ? 'mailto:' : 'tel:') + r.contatto.replace(/\s/g, ''); }
    tutte = r.lezioni;
    mostra();
  }

  /* ---------- l'elenco, filtrato per disciplina ---------- */
  const TINTA = { 'Pilates Mat': 'd-mat', 'Yoga': 'd-yoga', 'Running Club': 'd-run' };
  function mostra() {
    const box = $('#lezioni');
    document.querySelectorAll('.ft').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.f === filtro)));
    if (!tutte.length) { box.replaceChildren(el('p', { class: 'vuoto' }, 'In questo momento non ci sono lezioni da prenotare.')); return; }
    const viste = filtro ? tutte.filter(l => l.disciplina === filtro) : tutte;
    if (!viste.length) {
      box.replaceChildren(el('div', { class: 'vuoto' }, el('p', {}, `Per ora non ci sono lezioni di ${filtro}.`),
        el('button', { class: 'bt2', type: 'button', onclick: () => scegli('') }, 'Vedi tutte le lezioni')));
      return;
    }
    const giorni = new Map();
    viste.forEach(l => giorni.set(l.giorno, [...(giorni.get(l.giorno) || []), l]));
    const qui = box.contains(document.activeElement) && document.activeElement.dataset.l;     // ridisegnando, il fuoco resta dov'era
    box.replaceChildren(...[...giorni].map(([g, ll]) => el('div', {}, el('h3', { class: 'disp' }, giorno(g)), el('ul', {}, ...ll.map(riga)))));
    if (qui) ($(`[data-l="${qui}"]`) || $('#h-pren')).focus({ preventScroll: true });
  }
  function scegli(d) { filtro = d; mostra(); }
  document.querySelectorAll('.ft').forEach(b => b.addEventListener('click', () => scegli(b.dataset.f)));
  document.querySelectorAll('.col').forEach(a => a.addEventListener('click', () => scegli(a.dataset.d)));   // poi il link scende da solo agli orari
  // «Prenota» in testata serve solo quando gli orari non sono sullo schermo
  if ('IntersectionObserver' in window) new IntersectionObserver(v => $('#su').classList.toggle('via', v[0].isIntersecting), { rootMargin: '-35% 0px -35% 0px' }).observe($('#prenota'));

  // «10 posti» poteva sembrare la capienza: si dice quanti ne restano; gli ultimi tre si notano
  const restano = n => n === 1 ? 'ultimo\u00a0posto' : n <= 3 ? `ultimi\u00a0${n}\u00a0posti` : `${n}\u00a0posti\u00a0liberi`;
  function riga(l) {
    const pieno = l.liberi === 0;
    // tutta la riga si tocca col dito; il tasto dentro serve alla tastiera e agli schermi parlanti (il clic risale alla riga)
    return el('li', { class: `lz ${TINTA[l.disciplina] || ''}${pieno ? ' piena' : ''}`, onclick: pieno ? null : () => apri(l) }, el('span', { class: 'o' }, l.ora),
      el('span', {}, el('b', {}, l.disciplina), el('small', {}, euro(l.prezzo) + (l.prezzo_brunch == null ? "" : " · con brunch " + euro(l.prezzo_brunch)), pieno ? null : el('span', { class: 'pt' }, ' · '), pieno ? null : el('span', { class: l.liberi <= 3 ? 'pochi' : null }, restano(l.liberi)))),
      pieno ? el('span', { class: 'pieno' }, 'Al completo')
        : el('button', { class: 'bt2', type: 'button', 'data-l': l.id, 'aria-label': `Prenota ${l.disciplina}, ${quando(l)}` }, 'Prenota'));
  }

  /* ---------- la finestra ---------- */
  function apri(l) {
    scelta = l; codiceRichiesta = richiesta();
    // Se la risposta si è persa, anche dopo una ricarica si riprende la stessa richiesta.
    try { codiceRichiesta = sessionStorage.getItem('tentativo-' + l.id) || codiceRichiesta; } catch {}
    $('#f-tit').textContent = l.disciplina;
    $('#f-che').textContent = maiuscola(quando(l));
    const d = modulo.elements;
    d.formula.value = 'lezione'; d.modo.value = 'carta'; d.codice.value = '';
    $('#formule').hidden = l.prezzo_brunch == null;
    $('#prezzo').textContent = l.prezzo_brunch == null ? euro(l.prezzo) : '';
    $('#base').textContent = euro(l.prezzo);
    $('#brunch').textContent = euro(l.prezzo_brunch);
    azzera();
    modulo.hidden = false; esito.hidden = true; avviso.textContent = '';
    modulo.elements.privacy.checked = false;
    segna(modulo);
    fin.showModal(); fin.scrollTop = 0;
    modulo.elements.nome.focus({ preventScroll: true });
  }
  const maiuscola = t => t[0].toUpperCase() + t.slice(1);

  function totale() {
    const d = modulo.elements, socio = d.modo.value === 'socio', brunch = d.formula.value === 'brunch';
    $('#socio').hidden = !socio;
    const sconto = socio && valido;
    const cifra = (brunch ? scelta.prezzo_brunch : scelta.prezzo) - (sconto ? scelta.prezzo : 0);
    $('#nota-pago').textContent = (sconto && brunch ? 'Con il codice paghi solo il brunch. ' : '') + (online ? '' : 'Si paga sul posto.');
    $('#f-pago').textContent = 'Totale ' + euro(cifra);
    invia.textContent = online && cifra ? 'Vai al pagamento' : 'Prenota il posto';
  }
  function azzera() {
    valido = false; $('#risposta').textContent = ''; $('#risposta').className = ''; totale();
  }
  modulo.addEventListener('input', e => {
    if (['modo', 'codice'].includes(e.target.name)) azzera();
    if (e.target.name === 'formula') totale();
  });
  $('#usa').onclick = async () => {
    const codice = modulo.elements.codice.value;
    $('#usa').disabled = true;
    const r = await chiama('/api/socio', { codice });
    $('#usa').disabled = false;
    if (modulo.elements.codice.value !== codice) return;
    valido = r.ok; $('#risposta').className = valido ? '' : 'no';
    $('#risposta').textContent = valido ? 'Codice valido: la lezione è gratuita.' : r.messaggio;
    totale();
  };

  modulo.addEventListener('submit', async ev => {
    ev.preventDefault();
    if (occupato) return;
    const d = modulo.elements, l = scelta, campi = {};
    for (const n of ['nome', 'mail', 'telefono']) if (!d[n].value.trim()) campi[n] = 'Manca questo dato.';
    if (!d.privacy.checked) campi.privacy = 'Serve per prenotare.';
    avviso.textContent = '';
    segna(modulo, campi);
    if (Object.keys(campi).length) return;
    occupato = true; invia.disabled = true; invia.textContent = 'Prenoto…';
    try { sessionStorage.setItem('tentativo-' + l.id, codiceRichiesta); } catch {}
    const r = await chiama('/api/prenota', {
      lezione: l.id, versione: l.versione, richiesta: codiceRichiesta, nome: d.nome.value, mail: d.mail.value, telefono: d.telefono.value,
      privacy: d.privacy.checked, formula: d.formula.value, modo: d.modo.value, codice: d.modo.value === 'socio' ? d.codice.value : '', nota: d.nota.value,
    });
    occupato = false; invia.disabled = false; totale();
    if (r.ok || r.tipo === 'richiesta') {
      try { sessionStorage.removeItem('tentativo-' + l.id); } catch {}
    }
    if (r.url) {
      try { sessionStorage.setItem('in-attesa', r.codice); } catch {}
      return location.assign(r.url);
    }
    if (r.tipo === 'socio') { azzera(); $('#risposta').className = 'no'; $('#risposta').textContent = r.messaggio; d.codice.focus(); return; }
    if (r.ok) return fatto(r);
    segna(modulo, r.campi);
    avviso.textContent = r.messaggio;
    if (!r.campi) avviso.scrollIntoView({ block: 'nearest' });
    if (['piena', 'annullata', 'passata', 'cambiata', 'non_trovata'].includes(r.tipo)) carica();   // l'elenco dietro si aggiorna
  });

  function fatto(r) {
    modulo.hidden = true; esito.hidden = false;
    $('#f-tit').textContent = 'Posto prenotato.';
    $('#f-che').textContent = `${r.disciplina}, ${quando(r)}`;
    const formula = r.formula === 'brunch' ? 'Lezione e brunch' : 'Solo lezione';
    $('#e-testo').replaceChildren('Ci vediamo a The\u00a0Sanctuary, Via\u00a0delle Terme di\u00a0Traiano\u00a04a.', el('br'),
      r.importo ? `${formula}, ${euro(r.importo)}: si\u00a0paga sul\u00a0posto.` : 'La lezione è gratuita con il tuo codice.');
    $('#e-nota').textContent = prova ? 'È una prova: la mail di conferma non parte davvero.'
      : r.mail ? 'Ti arriva la conferma per mail, con il link per disdire.'
        : 'La mail di conferma non è partita: salva il link qui sotto per disdire.';
    $('#e-disdici').href = 'disdici/#' + r.codice;
    fin.scrollTop = 0;
    $('#f-tit').focus();
    carica();
  }
  const chiudi = () => { if (!occupato) fin.close(); };
  $('#f-chiudi').addEventListener('click', chiudi);
  $('#e-chiudi').addEventListener('click', chiudi);
  fin.addEventListener('cancel', e => { if (occupato) e.preventDefault(); });
  fin.addEventListener('close', () => {
    const b = scelta && $(`[data-l="${scelta.id}"]`);      // l'elenco può essere stato ridisegnato: si torna alla stessa riga
    (b || $('#h-pren')).focus({ preventScroll: true });
  });
  document.addEventListener('visibilitychange', () => { if (!document.hidden && !fin.open) carica(); });

  /* Chi torna qui dal pagamento con «indietro» del browser libera il suo posto e può ripartire. Se ha pagato non cambia niente. */
  async function riparti() {
    let c = null;
    try { c = sessionStorage.getItem('in-attesa'); sessionStorage.removeItem('in-attesa'); } catch {}
    if (c) await chiama('/api/indietro', { codice: c });
    carica();
  }
  addEventListener('pageshow', e => { if (e.persisted) { if (fin.open) fin.close(); riparti(); } });
  riparti();
})();

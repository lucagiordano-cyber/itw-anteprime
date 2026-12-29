/* Studio 9 · funzioni comuni. I testi entrano in pagina solo con textContent: mai HTML interpretato. */
document.documentElement.className = 'js';
const S9 = (() => {
  const GIORNI = ['domenica', 'lunedì', 'martedì', 'mercoledì', 'giovedì', 'venerdì', 'sabato'];
  const MESI = ['gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno', 'luglio', 'agosto', 'settembre', 'ottobre', 'novembre', 'dicembre'];
  const $ = (s, d = document) => d.querySelector(s);
  function el(tag, attr = {}, ...figli) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attr)) {
      if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
      else if (v === true) e.setAttribute(k, '');
      else if (v !== false && v != null) e.setAttribute(k, v);
    }
    e.append(...figli.filter(f => f != null && f !== false));
    return e;
  }
  // «2027-01-23» è già il giorno di Roma: si legge come testo, il fuso del telefono non c'entra
  function giorno(g) {
    const [a, m, d] = g.split('-').map(Number);
    return `${GIORNI[new Date(Date.UTC(a, m - 1, d)).getUTCDay()]} ${d}\u00a0${MESI[m - 1]}`;
  }
  const euro = c => '€\u00a0' + (c % 100 ? (c / 100).toFixed(2).replace('.', ',') : c / 100);
  const quando = l => `${giorno(l.giorno)} alle\u00a0${l.ora}`;
  // crypto.randomUUID non c'è su http://: getRandomValues sì
  const richiesta = () => [...crypto.getRandomValues(new Uint8Array(16))].map(b => b.toString(16).padStart(2, '0')).join('');

  /* Torna sempre un oggetto con ok vero o falso: rete assente, attesa troppo lunga e risposte strane sono un «no» da mostrare. */
  async function chiama(url, dati, csrf) {
    const stop = new AbortController(), t = setTimeout(() => stop.abort(), 15000);
    try {
      const r = await fetch(url, dati === undefined ? { signal: stop.signal, cache: 'no-store' } : {
        method: 'POST', signal: stop.signal, body: JSON.stringify(dati),
        headers: { 'Content-Type': 'application/json', ...(csrf ? { 'X-Studio9': csrf } : {}) },
      });
      const j = await r.json();
      if (typeof j.ok !== 'boolean') throw new Error('risposta');
      return j;
    } catch {
      return { ok: false, tipo: 'rete', messaggio: 'Il collegamento non risponde. Controlla la rete e riprova.' };
    } finally { clearTimeout(t); }
  }

  /* Errori sotto i campi; il primo prende il fuoco. */
  function segna(modulo, campi = {}) {
    let primo = null;
    for (const c of modulo.elements) {
      if (!c.name) continue;
      const casa = c.closest('.cp,.ck');
      if (!casa) continue;
      const id = 'er-' + modulo.id + '-' + c.name;
      let e = document.getElementById(id);
      const testo = campi[c.name] || '';
      if (testo && !e) { e = el('span', { class: 'er', id }); casa.classList.contains('ck') ? casa.after(e) : casa.append(e); }
      if (e) e.textContent = testo;
      if (testo) { c.setAttribute('aria-invalid', 'true'); c.setAttribute('aria-describedby', id); primo = primo || c; }
      else { c.removeAttribute('aria-invalid'); c.removeAttribute('aria-describedby'); }
    }
    if (primo) primo.focus();
  }
  return { $, el, giorno, euro, quando, richiesta, chiama, segna };
})();

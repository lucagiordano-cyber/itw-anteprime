/* A capo ITW (07/11/2026, palestra giro 4: la home rifatta aveva 7 a capo sbagliati per larghezza).
   Lega con uno spazio che non va a capo, prima che la pagina si veda:
   1. ogni parola breve alla parola dopo («un gestionale», «il sistema», «dall'impasto»);
   2. le prime tre parole dopo una virgola, due punti o punto e virgola («, perché dovrebbe scegliere»);
   3. le ultime due parole di ogni frase («stessa decisione.»);
   4. le ultime due parole di ogni paragrafo, titolo e voce di elenco (mai una parola sola in fondo).
   5. le prime due parole di ogni frase («ripetitivo. Tu ti occupi»: mai una parola sola dopo il punto, Luca 12/10/2026).
   Sono le stesse regole che controlla itw-quality-gate/controlla-a-capo.py: dopo, quel controllo deve dare ✓.
   Uso: incollato in fondo alla pagina, prima della chiusura del body, oppure come file a parte con un tag script che punta ad a-capo.js.
   In questo file mai i tag di chiusura di body e script, nemmeno nei commenti: incollato nella pagina, il primo chiude lo
   script a metà e il secondo fa inserire il codice del controllo nel punto sbagliato (07/11/2026, due errori veri). */
(function () {
  var BREVI = ('il lo la i gli le un una uno di a da in con su per tra fra e ed o ma che non se al allo alla ai agli alle ' +
    'del dello della dei degli delle dal dallo dalla dai dagli dalle nel nello nella nei negli nelle sul sullo sulla ' +
    'sui sugli sulle col coi come anche più ogni ' +
    // in più del controllo: i pronomi brevi stanno col verbo («ti / occupi» no, «ti occupi» sì)
    'mi ti si ci vi ne li').split(' ');
  var NB = ' ';
  var SEL = 'h1,h2,h3,h4,p,li,dd,blockquote,figcaption,.lead';
  function pulita(w) { return w.toLowerCase().replace(/[«»"“”()]/g, ''); }
  function breve(w) { var p = pulita(w); return BREVI.indexOf(p) > -1 || /['’]$/.test(p); }
  function fineFrase(w) { return /[.!?…][»"”)]*$/.test(w); }
  function virgola(w) { return /[,:;][»"”)]*$/.test(w); }

  function sistema(t, ultimo, titolo) { /* titolo (KSolution 22/12): solo le parole brevi, altrimenti la riga legata supera la colonna */
    // a capo e rientri del sorgente valgono come uno spazio (fuori da pre e code): così «un⏎gestionale» si lega lo stesso
    var ws = t.replace(/[ \t\n\r\f]+/g, ' ').split(' '), n = ws.length, lega = [];
    for (var i = 0; i < n - 1; i++) {
      if (!ws[i]) continue;
      if (breve(ws[i])) lega[i] = true;                                         // 1
      if (titolo) continue;
      if (virgola(ws[i])) {                                                     // 2
        for (var j = i + 1, k = 0; j < n - 1 && k < 2; j++, k++) {
          if (!ws[j] || !ws[j + 1] || virgola(ws[j]) || fineFrase(ws[j])) break;
          lega[j] = true;
        }
      }
      if (ws[i + 1] && fineFrase(ws[i + 1]) && !fineFrase(ws[i])) lega[i] = true; // 3
      if (fineFrase(ws[i]) && ws[i + 1] && ws[i + 2]) lega[i + 1] = true;            // 5: mai una parola sola dopo il punto
    }
    if (ultimo && !titolo) {                                                               // 4
      var u = n - 1;
      while (u > 0 && !ws[u]) u--;
      if (u > 0 && ws[u - 1]) lega[u - 1] = true;
    }
    var out = ws[0];
    for (var x = 1; x < n; x++) out += (lega[x - 1] ? NB : ' ') + ws[x];
    return out;
  }

  function blocco(el) {
    if (el.querySelector(SEL)) return; // solo i blocchi più interni, come il controllo
    var w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, null), nodi = [], nd;
    while ((nd = w.nextNode())) {
      if (nd.parentElement && nd.parentElement.closest('script,style,code,pre,textarea')) continue;
      nodi.push(nd);
    }
    var ult = -1;
    for (var i = 0; i < nodi.length; i++) if (/\S/.test(nodi[i].nodeValue)) ult = i;
    for (var j = 0; j < nodi.length; j++) {
      var v = nodi[j].nodeValue, nuovo = sistema(v, j === ult, /^H[1-4]$/.test(el.tagName));
      if (nuovo !== v) nodi[j].nodeValue = nuovo;
    }
  }

  function tutto() { document.querySelectorAll(SEL).forEach(function (e) { if (!e.closest('.nac')) blocco(e); }); } /* .nac = legato già a mano nell'HTML (colonne strette) */
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', tutto); else tutto();
})();

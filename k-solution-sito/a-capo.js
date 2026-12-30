
(function () {
  var BREVI = ('il lo la i gli le un una uno di a da in con su per tra fra e ed o ma che non se al allo alla ai agli alle ' +
    'del dello della dei degli delle dal dallo dalla dai dagli dalle nel nello nella nei negli nelle sul sullo sulla ' +
    'sui sugli sulle col coi come anche più ogni ' +

    'mi ti si ci vi ne li').split(' ');
  var NB = ' ';
  var SEL = 'h1,h2,h3,h4,p,li,dd,blockquote,figcaption,.lead';
  function pulita(w) { return w.toLowerCase().replace(/[«»"“”()]/g, ''); }
  function breve(w) { var p = pulita(w); return BREVI.indexOf(p) > -1 || /['’]$/.test(p); }
  function fineFrase(w) { return /[.!?…][»"”)]*$/.test(w); }
  function virgola(w) { return /[,:;][»"”)]*$/.test(w); }

  function sistema(t, ultimo, titolo, max) { /* titolo (KSolution 22/12): solo le parole brevi, altrimenti la riga legata supera la colonna */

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



    for (var a = 0; a < n; a++) {
      var z = a; while (z < n - 1 && lega[z]) z++;
      if (z > a && ws.slice(a, z + 1).join(' ').length > max)
        for (var q = a; q < z; q++) if (!breve(ws[q]) && !(ultimo && !titolo && q === u - 1)) lega[q] = false;
      a = z;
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

    var perRiga = el.clientWidth / (parseFloat(getComputedStyle(el).fontSize) / 2), max = perRiga < 42 ? 20 : 34;
    var ult = -1;
    for (var i = 0; i < nodi.length; i++) if (/\S/.test(nodi[i].nodeValue)) ult = i;
    for (var j = 0; j < nodi.length; j++) {
      var v = nodi[j].nodeValue, nuovo = sistema(v, j === ult, /^H[1-4]$/.test(el.tagName), max);
      if (nuovo !== v) nodi[j].nodeValue = nuovo;
    }
  }

  function tutto() { document.querySelectorAll(SEL).forEach(function (e) { if (!e.closest('.nac')) blocco(e); }); } /* .nac = legato già a mano nell'HTML (colonne strette) */
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', tutto); else tutto();
})();

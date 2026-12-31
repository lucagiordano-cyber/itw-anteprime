
(function () {
  'use strict';
  var elenco = document.querySelector('.impianti');
  if (!elenco || !window.HTMLDialogElement || !HTMLDialogElement.prototype.showModal) return;
  var pagina = document.documentElement;
  elenco.classList.add('con-schede');

  elenco.querySelectorAll('[data-scheda]').forEach(function (tasto) {
    var scheda = document.getElementById(tasto.getAttribute('data-scheda'));
    if (!scheda) return;
    var grande = scheda.querySelector('.scheda-grande img');
    var miniature = scheda.querySelectorAll('[data-foto]');
    var partitaFuori = false;

    function mostra(scelta) {
      grande.src = scelta.getAttribute('data-foto');
      grande.alt = scelta.getAttribute('data-alt');
      miniature.forEach(function (m) { m.setAttribute('aria-pressed', String(m === scelta)); });
    }
    function fuori(e) {
      var r = scheda.getBoundingClientRect();
      return e.target === scheda && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom);
    }

    tasto.addEventListener('click', function () {
      mostra(miniature[0]);
      pagina.classList.add('ferma');
      scheda.showModal();
      scheda.querySelector('.scheda-corpo').scrollTop = 0;
    });
    miniature.forEach(function (m) { m.addEventListener('click', function () { mostra(m); }); });
    scheda.querySelector('.chiudi').addEventListener('click', function () { scheda.close(); });
    scheda.addEventListener('pointerdown', function (e) { partitaFuori = fuori(e); });
    scheda.addEventListener('click', function (e) { if (partitaFuori && fuori(e)) scheda.close(); });
    scheda.addEventListener('close', function () {
      pagina.classList.remove('ferma');
      tasto.focus({ preventScroll: true });
    });
  });
})();

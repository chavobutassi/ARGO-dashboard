/* Navegación por módulos: el hash elige qué bloques se ven (ver nav.css). */
(function () {
  function activar(modulo) {
    document.body.dataset.modulo = modulo;
    document.querySelectorAll('.argo-nav-link').forEach(function (a) {
      var esActivo = a.classList.contains('nav-' + modulo);
      a.classList.toggle('activo', esActivo);
      // En el celular el menú se desliza: dejar a la vista el módulo elegido
      if (esActivo) a.parentNode.scrollLeft = a.offsetLeft - a.parentNode.offsetLeft - 12;
    });
    // Los gráficos dibujados ocultos necesitan recalcular su ancho
    setTimeout(function () { window.dispatchEvent(new Event('resize')); }, 60);
  }
  function ir(hash) {
    var id = (hash || '').slice(1);
    if (!id) return activar(document.body.dataset.modulo || 'resumen');
    if (id.indexOf('mod-') === 0) { activar(id.slice(4)); window.scrollTo(0, 0); return; }
    var destino = document.getElementById(id);
    if (!destino) return;
    var bloque = destino.closest('.mod');
    if (bloque && !bloque.classList.contains('mod-' + document.body.dataset.modulo)) {
      var clase = Array.prototype.find.call(bloque.classList, function (c) { return c.indexOf('mod-') === 0; });
      activar(clase.slice(4));
    }
    setTimeout(function () { destino.scrollIntoView(); }, 80);
  }
  document.body ? (document.body.dataset.modulo = 'resumen') : null;
  window.addEventListener('hashchange', function () { ir(location.hash); });
  // Un segundo toque sobre el mismo enlace no dispara hashchange
  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('a[href^="#"]');
    if (a && a.getAttribute('href') === location.hash) ir(location.hash);
  });
  // Dash dibuja después de cargar: esperar a que existan los bloques
  var espera = setInterval(function () {
    if (document.querySelector('.argo-nav') && document.querySelector('.mod')) {
      clearInterval(espera);
      if (!document.body.dataset.modulo) activar('resumen');
      location.hash ? ir(location.hash) : activar('resumen');
    }
  }, 100);
})();

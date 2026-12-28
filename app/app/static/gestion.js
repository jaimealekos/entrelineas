// Gestión de búsquedas y grupos en /busquedas: arrastrar, teclado, edición.
(function () {
  "use strict";

  var panel = document.getElementById("panel");
  var estado = document.getElementById("gestion-estado");
  var ultimaActividad = 0;
  var guardadoEnCurso = false;
  var guardadoPendiente = false;
  var guardadoFallido = false;
  var timerGuardado = null;
  var arrastre = null;

  if (!panel) {
    window.gestionOcupada = function () { return false; };
    return;
  }

  // Al volver a esta página tras enviar un formulario, se recupera el scroll
  // una sola vez.
  try {
    var scrollGuardado = sessionStorage.getItem("busquedas-scroll");
    if (scrollGuardado !== null) {
      sessionStorage.removeItem("busquedas-scroll");
      window.scrollTo(0, parseInt(scrollGuardado, 10) || 0);
    }
  } catch (err) {
    scrollGuardado = null;
  }

  // La dirección queda limpia en cuanto la página está pintada.
  window.requestAnimationFrame(function () {
    if (window.location.search) {
      try {
        history.replaceState(history.state, "", "/busquedas");
      } catch (err) {
        history.replaceState(null, "", "/busquedas");
      }
    }
  });

  function decir(texto, esError) {
    if (!estado) return;
    estado.textContent = texto;
    if (esError) estado.className = "order-error";
    else estado.className = "";
  }

  function secciones() {
    return Array.prototype.slice.call(panel.querySelectorAll(".bq-grupo"));
  }

  function filasDe(seccion) {
    return Array.prototype.slice.call(seccion.querySelectorAll(".bq-fila"));
  }

  function tituloGrupo(seccion) {
    var input = seccion.querySelector(".bq-titulo");
    return ((input && input.value) || "").trim() || "Sin título";
  }

  function nombreBusqueda(fila) {
    var enlace = fila.querySelector(".search-name");
    return enlace ? enlace.textContent : "";
  }

  function construirItems() {
    var items = [];
    secciones().forEach(function (seccion) {
      var input = seccion.querySelector(".bq-titulo");
      items.push({
        type: "group",
        id: parseInt(seccion.getAttribute("data-id"), 10),
        label: input ? input.value : ""
      });
      filasDe(seccion).forEach(function (fila) {
        items.push({
          type: "search",
          id: parseInt(fila.getAttribute("data-id"), 10)
        });
      });
    });
    return items;
  }

  function mandarOrden() {
    return fetch("/panel/order", {
      method: "POST",
      credentials: "same-origin",
      keepalive: true,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ items: construirItems() })
    });
  }

  // Al salir de la página no se espera ni a la demora ni a la petición en vuelo.
  function guardarAntesDeSalir() {
    if (!guardadoPendiente) return;
    if (timerGuardado) clearTimeout(timerGuardado);
    timerGuardado = null;
    guardadoPendiente = false;
    mandarOrden().catch(function () {
      guardadoFallido = true;
      decir("No se pudo guardar el orden. Recargar la página y repetir el cambio.", true);
    });
  }
  window.addEventListener("pagehide", guardarAntesDeSalir);

  function enviarGuardado() {
    if (guardadoEnCurso) {
      guardadoPendiente = true;
      return;
    }
    if (!guardadoPendiente) return;
    guardadoPendiente = false;
    guardadoEnCurso = true;
    mandarOrden()
      .then(function (res) {
        if (!res.ok || res.redirected) throw new Error(res.status);
        guardadoEnCurso = false;
        guardadoFallido = false;
        decir("Guardado", false);
        if (guardadoPendiente && !timerGuardado) enviarGuardado();
      })
      .catch(function () {
        guardadoEnCurso = false;
        guardadoFallido = true;
        decir("No se pudo guardar el orden. Recargar la página y repetir el cambio.", true);
        if (guardadoPendiente && !timerGuardado) enviarGuardado();
      });
  }

  function pedirGuardado(demora) {
    guardadoPendiente = true;
    if (timerGuardado) clearTimeout(timerGuardado);
    timerGuardado = null;
    if (demora) {
      timerGuardado = setTimeout(function () {
        timerGuardado = null;
        enviarGuardado();
      }, demora);
    } else {
      enviarGuardado();
    }
  }

  function sincronizarNombres() {
    var titulos = {};
    secciones().forEach(function (seccion) {
      var id = seccion.getAttribute("data-id");
      var titulo = tituloGrupo(seccion);
      titulos[id] = titulo;
      var asa = seccion.querySelector(".bq-cab .bq-asa");
      if (asa) asa.setAttribute("aria-label", "Mover «" + titulo + "». Flechas arriba y abajo.");
      // La confirmación depende de si el grupo tiene búsquedas AHORA, no al cargar.
      var papelera = seccion.querySelector(".bq-cab .bq-papelera");
      if (papelera) {
        papelera.setAttribute("aria-label", "Quitar el grupo «" + titulo + "»");
        if (filasDe(seccion).length) {
          papelera.form.setAttribute(
            "data-confirma",
            "¿Quitar el grupo «" + titulo + "»? Sus búsquedas pasan a «Sin grupo»."
          );
        } else {
          papelera.form.removeAttribute("data-confirma");
        }
      }
    });
    Array.prototype.forEach.call(
      document.querySelectorAll('select[name="group_id"]'),
      function (select) {
        Array.prototype.forEach.call(select.options, function (opcion) {
          if (Object.prototype.hasOwnProperty.call(titulos, opcion.value)) {
            opcion.textContent = titulos[opcion.value];
          }
        });
      }
    );
  }

  function actualizarLateral() {
    var lateral = document.getElementById("lateral");
    if (!lateral) return;
    secciones().forEach(function (seccion) {
      var id = seccion.getAttribute("data-id");
      var bloque = lateral.querySelector('.bloque[data-grupo="' + id + '"]');
      if (!bloque) return;
      lateral.appendChild(bloque);
      var enlace = bloque.querySelector(".g");
      if (enlace) enlace.textContent = tituloGrupo(seccion);
      var cuenta = bloque.querySelector("summary.banda small");
      if (cuenta) cuenta.textContent = String(filasDe(seccion).length);
      filasDe(seccion).forEach(function (fila) {
        // En todo el lateral: la búsqueda puede venir de otro grupo.
        var enlaceBusqueda = lateral.querySelector(
          '[data-busqueda="' + fila.getAttribute("data-id") + '"]'
        );
        if (enlaceBusqueda) bloque.appendChild(enlaceBusqueda);
      });
    });
  }

  function actualizarPagina() {
    secciones().forEach(function (seccion) {
      var n = filasDe(seccion).length;
      var cuenta = seccion.querySelector(".bq-cuenta");
      if (cuenta) cuenta.textContent = n + (n === 1 ? " búsqueda" : " búsquedas");
      filasDe(seccion).forEach(function (fila) {
        var select = fila.querySelector('select[name="group_id"]');
        if (!select) return;
        var destino = seccion.getAttribute("data-id");
        var partida = Array.prototype.filter.call(select.options, function (opcion) {
          return opcion.defaultSelected;
        })[0];
        // Si no ha cambiado de grupo, se respeta lo elegido y aún sin guardar.
        if (partida && partida.value === destino) return;
        // También el valor de partida: si no, `reset()` (Cancelar) devolvería
        // el grupo anterior y guardar después desharía el movimiento.
        Array.prototype.forEach.call(select.options, function (opcion) {
          opcion.defaultSelected = opcion.value === destino;
        });
        select.value = destino;
      });
    });
    sincronizarNombres();
    actualizarLateral();
  }

  // --- diálogos de confirmación y scroll al enviar --------------------------
  document.addEventListener("submit", function (e) {
    var form = e.target;
    if (!form || !form.getAttribute) return;
    var mensaje = form.getAttribute("data-confirma");
    if (mensaje && !window.confirm(mensaje)) {
      e.preventDefault();
      return;
    }
    guardarAntesDeSalir();
    if (panel.contains(form)) {
      try {
        sessionStorage.setItem("busquedas-scroll", String(window.scrollY));
      } catch (err) {
        // sin almacenamiento de sesión, el envío sigue igual
      }
    }
  });

  // --- renombrar grupo ------------------------------------------------------
  panel.addEventListener("change", function (e) {
    var input = e.target && e.target.closest ? e.target.closest(".bq-titulo") : null;
    if (!input || !panel.contains(input)) return;
    actualizarPagina();
    pedirGuardado(0);
  });

  panel.addEventListener("keydown", function (e) {
    if (e.key !== "Enter") return;
    var input = e.target && e.target.closest ? e.target.closest(".bq-titulo") : null;
    if (!input) return;
    e.preventDefault();
    input.blur();
  });

  // --- paneles de edición ---------------------------------------------------
  function cerrarPanel(panelEditar, devolverFoco) {
    var fila = panelEditar.closest(".bq-fila");
    var form = panelEditar.querySelector("form");
    if (form && form.reset) form.reset();
    panelEditar.hidden = true;
    var boton = fila ? fila.querySelector(".bq-editar-btn") : null;
    if (boton) boton.setAttribute("aria-expanded", "false");
    if (devolverFoco && boton) boton.focus();
  }

  function abrirPanel(panelEditar) {
    panelEditar.hidden = false;
    var fila = panelEditar.closest(".bq-fila");
    var boton = fila ? fila.querySelector(".bq-editar-btn") : null;
    if (boton) boton.setAttribute("aria-expanded", "true");
    var primero = panelEditar.querySelector("input:not([type=hidden]), select, textarea");
    if (primero) primero.focus();
  }

  function panelesAbiertos() {
    return Array.prototype.slice.call(panel.querySelectorAll(".bq-editar")).filter(
      function (p) { return !p.hidden; }
    );
  }

  panel.addEventListener("click", function (e) {
    if (!e.target || !e.target.closest) return;
    var boton = e.target.closest(".bq-editar-btn");
    if (boton) {
      if (e.button !== 0 || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
      e.preventDefault();
      var panelEditar = document.getElementById(boton.getAttribute("aria-controls"));
      if (!panelEditar) return;
      if (!panelEditar.hidden) {
        cerrarPanel(panelEditar, true);
      } else {
        panelesAbiertos().forEach(function (otro) { cerrarPanel(otro, false); });
        abrirPanel(panelEditar);
      }
      return;
    }
    var cancelar = e.target.closest(".bq-cancelar");
    if (cancelar) {
      if (e.button !== 0 || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
      e.preventDefault();
      var suyo = cancelar.closest(".bq-editar");
      if (suyo) cerrarPanel(suyo, true);
    }
  });

  // --- teclado en las asas --------------------------------------------------
  function moverConTeclado(asa, delta) {
    var fila = asa.closest(".bq-fila");
    var seccion = asa.closest(".bq-grupo");
    if (fila) {
      var filas = filasDe(seccion);
      var indice = filas.indexOf(fila);
      var destino = seccion;
      var movida = false;
      var ul = seccion.querySelector(".bq-lista");
      if (delta < 0) {
        if (indice > 0) {
          ul.insertBefore(fila, filas[indice - 1]);
          movida = true;
        } else {
          var anterior = seccion.previousElementSibling;
          while (anterior && !anterior.classList.contains("bq-grupo")) {
            anterior = anterior.previousElementSibling;
          }
          if (anterior) {
            anterior.querySelector(".bq-lista").appendChild(fila);
            destino = anterior;
            movida = true;
          }
        }
      } else if (indice < filas.length - 1) {
        ul.insertBefore(fila, filas[indice + 1].nextElementSibling);
        movida = true;
      } else {
        var siguiente = seccion.nextElementSibling;
        while (siguiente && !siguiente.classList.contains("bq-grupo")) {
          siguiente = siguiente.nextElementSibling;
        }
        if (siguiente) {
          var ulSiguiente = siguiente.querySelector(".bq-lista");
          var primera = filasDe(siguiente)[0];
          if (primera) ulSiguiente.insertBefore(fila, primera);
          else ulSiguiente.appendChild(fila);
          destino = siguiente;
          movida = true;
        }
      }
      if (!movida) return;
      actualizarPagina();
      asa.focus();
      var enDestino = filasDe(destino);
      decir(
        nombreBusqueda(fila) + ": puesto " + (enDestino.indexOf(fila) + 1) +
        " de " + enDestino.length + " en " + tituloGrupo(destino),
        false
      );
      pedirGuardado(400);
      return;
    }

    if (!seccion) return;
    var todas = secciones();
    var pos = todas.indexOf(seccion);
    if (delta < 0) {
      if (pos <= 0) return;
      panel.insertBefore(seccion, todas[pos - 1]);
    } else {
      if (pos >= todas.length - 1) return;
      panel.insertBefore(seccion, todas[pos + 1].nextElementSibling);
    }
    actualizarPagina();
    asa.focus();
    var ahora = secciones();
    decir(
      tituloGrupo(seccion) + ": puesto " + (ahora.indexOf(seccion) + 1) +
      " de " + ahora.length,
      false
    );
    pedirGuardado(400);
  }

  panel.addEventListener("keydown", function (e) {
    if (!e.target || !e.target.classList || !e.target.classList.contains("bq-asa")) return;
    if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
    if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault();
    moverConTeclado(e.target, e.key === "ArrowUp" ? -1 : 1);
  });

  // --- arrastrar con puntero ------------------------------------------------
  function colocarMarca(left, width, top) {
    if (!arrastre.marca) {
      arrastre.marca = document.createElement("div");
      arrastre.marca.className = "bq-marca";
      document.body.appendChild(arrastre.marca);
    }
    arrastre.marca.style.left = left + "px";
    arrastre.marca.style.width = Math.max(0, width) + "px";
    arrastre.marca.style.top = (top - 1.5) + "px";
  }

  function seccionBajo(y) {
    var lista = secciones();
    var mejor = null;
    var distanciaMejor = Infinity;
    for (var i = 0; i < lista.length; i += 1) {
      var caja = lista[i].getBoundingClientRect();
      if (y >= caja.top && y <= caja.bottom) return lista[i];
      var distancia = y < caja.top ? caja.top - y : y - caja.bottom;
      if (distancia < distanciaMejor) {
        distanciaMejor = distancia;
        mejor = lista[i];
      }
    }
    return mejor;
  }

  function actualizarArrastre() {
    if (!arrastre || !arrastre.activo) return;
    var x = arrastre.lastX;
    var y = arrastre.lastY;
    if (arrastre.fantasma) {
      arrastre.fantasma.style.left = (x + 12) + "px";
      arrastre.fantasma.style.top = (y + 12) + "px";
    }

    if (arrastre.tipo === "search") {
      var seccion = seccionBajo(y);
      if (!seccion) return;
      var filas = filasDe(seccion).filter(function (fila) {
        return fila !== arrastre.origen;
      });
      var ref = null;
      for (var i = 0; i < filas.length; i += 1) {
        var caja = filas[i].getBoundingClientRect();
        if (caja.top + caja.height / 2 > y) {
          ref = filas[i];
          break;
        }
      }
      var ul = seccion.querySelector(".bq-lista");
      var top;
      if (ref) {
        top = ref.getBoundingClientRect().top;
      } else {
        var ultima = filas[filas.length - 1];
        top = ultima ? ultima.getBoundingClientRect().bottom : ul.getBoundingClientRect().top;
      }
      var cajaSeccion = seccion.getBoundingClientRect();
      colocarMarca(cajaSeccion.left, cajaSeccion.width, top);
      arrastre.destino = { tipo: "search", ul: ul, ref: ref };
    } else {
      var otras = secciones().filter(function (seccion) {
        return seccion !== arrastre.origen;
      });
      var refGrupo = null;
      for (var j = 0; j < otras.length; j += 1) {
        var cajaGrupo = otras[j].getBoundingClientRect();
        if (cajaGrupo.top + cajaGrupo.height / 2 > y) {
          refGrupo = otras[j];
          break;
        }
      }
      var topGrupo;
      var base;
      if (refGrupo) {
        base = refGrupo.getBoundingClientRect();
        topGrupo = base.top;
      } else if (otras.length) {
        var ultimaOtra = otras[otras.length - 1].getBoundingClientRect();
        base = ultimaOtra;
        topGrupo = ultimaOtra.bottom;
      } else {
        base = arrastre.origen.getBoundingClientRect();
        topGrupo = base.bottom;
      }
      colocarMarca(base.left, base.width, topGrupo);
      arrastre.destino = { tipo: "group", ref: refGrupo };
    }
  }

  function autoScroll() {
    if (!arrastre || !arrastre.activo) return;
    var margen = 60;
    var velocidad = 0;
    if (arrastre.lastY < margen) {
      velocidad = -Math.min(14, Math.ceil((margen - arrastre.lastY) / 4));
    } else if (arrastre.lastY > window.innerHeight - margen) {
      velocidad = Math.min(14, Math.ceil((arrastre.lastY - (window.innerHeight - margen)) / 4));
    }
    if (velocidad) {
      window.scrollBy(0, velocidad);
      actualizarArrastre();
    }
    arrastre.raf = window.requestAnimationFrame(autoScroll);
  }

  function activarArrastre() {
    arrastre.activo = true;
    arrastre.origen.classList.add("bq-origen");
    arrastre.fantasma = document.createElement("div");
    arrastre.fantasma.className = "bq-fantasma";
    arrastre.fantasma.textContent = arrastre.nombre;
    document.body.appendChild(arrastre.fantasma);

    arrastre.marca = document.createElement("div");
    arrastre.marca.className = "bq-marca";
    document.body.appendChild(arrastre.marca);

    if (arrastre.tipo === "group") {
      var cabecera = arrastre.seccionOrigen.querySelector(".bq-cab");
      arrastre.offsetY = arrastre.lastY - cabecera.getBoundingClientRect().top;
      panel.classList.add("bq-plegado");
      var desplazamiento =
        cabecera.getBoundingClientRect().top - (arrastre.lastY - arrastre.offsetY);
      if (desplazamiento) window.scrollBy(0, desplazamiento);
    }
    if (arrastre.asa.setPointerCapture) {
      try {
        arrastre.asa.setPointerCapture(arrastre.pointerId);
      } catch (err) {
        // sin captura, los oyentes de document siguen valiendo
      }
    }
    actualizarArrastre();
    arrastre.raf = window.requestAnimationFrame(autoScroll);
  }

  function limpiarArrastre(restaurarScroll) {
    if (!arrastre) return;
    if (arrastre.raf) window.cancelAnimationFrame(arrastre.raf);
    if (arrastre.origen) arrastre.origen.classList.remove("bq-origen");
    panel.classList.remove("bq-plegado");
    if (arrastre.marca && arrastre.marca.parentNode) {
      arrastre.marca.parentNode.removeChild(arrastre.marca);
    }
    if (arrastre.fantasma && arrastre.fantasma.parentNode) {
      arrastre.fantasma.parentNode.removeChild(arrastre.fantasma);
    }
    if (arrastre.asa.releasePointerCapture) {
      try {
        arrastre.asa.releasePointerCapture(arrastre.pointerId);
      } catch (err) {
        // ya liberada o sin captura
      }
    }
    var scrollInicial = arrastre.scrollInicial;
    arrastre = null;
    if (restaurarScroll) window.scrollTo(0, scrollInicial);
  }

  function mostrarSeccion(seccion) {
    if (!seccion) return;
    try {
      seccion.scrollIntoView({ block: "nearest" });
    } catch (err) {
      seccion.scrollIntoView(false);
    }
  }

  panel.addEventListener("pointerdown", function (e) {
    if (arrastre) return; // un segundo dedo no empieza otro arrastre
    if (e.button !== undefined && e.button !== 0) return;
    if (!e.target || !e.target.closest) return;
    var asa = e.target.closest(".bq-asa");
    if (!asa || !panel.contains(asa)) return;
    var fila = asa.closest(".bq-fila");
    var seccion = asa.closest(".bq-grupo");
    var origen = fila || seccion;
    if (!seccion || !origen) return;
    arrastre = {
      asa: asa,
      tipo: fila ? "search" : "group",
      origen: origen,
      seccionOrigen: seccion,
      pointerId: e.pointerId,
      startX: e.clientX,
      startY: e.clientY,
      lastX: e.clientX,
      lastY: e.clientY,
      activo: false,
      nombre: fila ? nombreBusqueda(fila) : tituloGrupo(seccion),
      scrollInicial: window.scrollY,
      marca: null,
      fantasma: null,
      raf: 0,
      offsetY: 0,
      destino: null
    };
  });

  document.addEventListener("pointermove", function (e) {
    if (!arrastre) return;
    if (arrastre.pointerId !== undefined && e.pointerId !== undefined &&
        e.pointerId !== arrastre.pointerId) return;
    arrastre.lastX = e.clientX;
    arrastre.lastY = e.clientY;
    if (!arrastre.activo) {
      var dx = e.clientX - arrastre.startX;
      var dy = e.clientY - arrastre.startY;
      if (Math.sqrt(dx * dx + dy * dy) < 4) return;
      activarArrastre();
    }
    if (arrastre && arrastre.activo) {
      if (e.cancelable) e.preventDefault();
      actualizarArrastre();
    }
  });

  document.addEventListener("pointerup", function (e) {
    if (!arrastre) return;
    if (arrastre.pointerId !== undefined && e.pointerId !== undefined &&
        e.pointerId !== arrastre.pointerId) return;
    if (!arrastre.activo) {
      limpiarArrastre(false);
      return;
    }
    arrastre.lastX = e.clientX;
    arrastre.lastY = e.clientY;
    actualizarArrastre();
    var actual = arrastre;
    var destino = actual.destino;
    var cambio = false;
    if (destino && actual.tipo === "search") {
      if (actual.origen.parentNode !== destino.ul ||
          actual.origen.nextElementSibling !== destino.ref) {
        destino.ul.insertBefore(actual.origen, destino.ref);
        cambio = true;
      }
    } else if (destino && actual.tipo === "group") {
      if (actual.origen.nextElementSibling !== destino.ref) {
        panel.insertBefore(actual.origen, destino.ref);
        cambio = true;
      }
    }
    limpiarArrastre(false);
    if (actual.tipo === "group") mostrarSeccion(actual.origen);
    if (cambio) {
      actualizarPagina();
      pedirGuardado(0);
    }
  });

  document.addEventListener("pointercancel", function (e) {
    if (!arrastre) return;
    if (arrastre.pointerId !== undefined && e.pointerId !== undefined &&
        e.pointerId !== arrastre.pointerId) return;
    limpiarArrastre(true);
  });

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" || e.key === "Esc") {
      if (arrastre) {
        e.preventDefault();
        limpiarArrastre(true);
        return;
      }
      var abiertos = panelesAbiertos();
      if (abiertos.length && abiertos[0].contains(document.activeElement)) {
        e.preventDefault();
        cerrarPanel(abiertos[0], true);
      }
    }
  }, true);

  // --- actividad reciente y estado ocupado ---------------------------------
  function dentroDeMain(nodo) {
    return !!(nodo && nodo.closest && nodo.closest("main"));
  }

  function marcarActividad(e) {
    if (dentroDeMain(e.target)) ultimaActividad = Date.now();
  }
  document.addEventListener("keydown", marcarActividad, true);
  document.addEventListener("pointerdown", marcarActividad, true);

  window.gestionOcupada = function () {
    if (arrastre) return true;
    if (guardadoEnCurso || guardadoPendiente || guardadoFallido || timerGuardado) return true;
    if (panel.querySelector(".bq-editar:not([hidden])")) return true;
    var alta = document.querySelector(".bq-alta input[name=query]");
    if (alta && alta.value !== "") return true;
    var nuevo = document.querySelector(".bq-grupo-nuevo input[name=name]");
    if (nuevo && nuevo.value !== "") return true;
    if (ultimaActividad && Date.now() - ultimaActividad < 20000) return true;
    return false;
  };
})();

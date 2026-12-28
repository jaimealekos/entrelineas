// Mejoras progresivas del panel y de la mesa de luz.
(function () {
  var onDashboard = window.location.pathname === "/busquedas";

  // El calendario de resultados se mira con calma: si el autorrefresco recarga
  // el panel mientras está abierto, se cierra en la cara. Mientras dure, espera.
  var calendarOpen = false;

  // El panel se recarga solo para que salgan al día el estado y los contadores
  // sin recargar a mano. Si la página está ocupada (arrastre, edición, texto a
  // medio escribir...), espera.
  if (onDashboard) {
    var hidden = false;
    document.addEventListener("visibilitychange", function () { hidden = document.hidden; });
    setInterval(function () {
      if (
        !hidden && !calendarOpen && !document.body.classList.contains("nav-abierto") &&
        !(window.gestionOcupada && window.gestionOcupada())
      ) window.location.reload();
    }, 20000);
  }

  // Lateral: recuerda los grupos plegados (en este navegador) y conserva su
  // scroll entre páginas. Primero se pliega: cambia el alto que se desplaza.
  var lateral = document.getElementById("lateral");
  if (lateral) {
    var bloques = Array.prototype.slice.call(lateral.querySelectorAll(".bloque"));
    var plegados = (localStorage.getItem("grupos-plegados") || "").split(",");
    bloques.forEach(function (bloque) {
      if (plegados.indexOf(bloque.dataset.grupo) !== -1) bloque.open = false;
      bloque.addEventListener("toggle", function () {
        localStorage.setItem(
          "grupos-plegados",
          bloques.filter(function (b) { return !b.open; })
            .map(function (b) { return b.dataset.grupo; }).join(",")
        );
      });
    });
    var lateralGuardado = sessionStorage.getItem("lateral");
    if (lateralGuardado !== null) lateral.scrollTop = parseInt(lateralGuardado, 10) || 0;
    window.addEventListener("pagehide", function () {
      sessionStorage.setItem("lateral", String(lateral.scrollTop));
    });
  }

  // Novedades: la foto que el usuario ve entera al desplazarse queda vista y
  // las cuentas del lateral bajan al momento, sin recargar la página.
  if (document.body.classList.contains("v-hoy") && document.querySelector(".im.nv")) {
    (function () {
      var TOLERANCIA = 1; // px de margen en los bordes del encuadre
      if (history.scrollRestoration) history.scrollRestoration = "manual";

      var cabecera = document.querySelector(".tb");
      var antes = {}; // ids enteros vistos antes del primer gesto
      var activo = false; // ya hubo un gesto del usuario
      var bloqueado = false; // el último envío falló: espera a otro gesto
      var cola = []; // ids marcados pendientes de enviar
      var enVuelo = null; // ids de la petición en curso
      var rafPedido = 0;

      // En pantalla estrecha el menú abierto va en la página: desplazarlo la mueve,
      // pero no es mirar fotos.
      function menuAbierto() {
        return document.body.classList.contains("nav-abierto");
      }

      function dentroLateral(nodo) {
        return !!(nodo && nodo.closest && nodo.closest(".sb"));
      }

      function fotoEntera(foto) {
        var img = foto.querySelector("img");
        if (img && !(img.complete && img.naturalWidth > 0)) return false;
        var arriba = cabecera ? cabecera.getBoundingClientRect().bottom : 0;
        var abajo = window.innerHeight;
        var caja = foto.getBoundingClientRect();
        if (caja.height > abajo - arriba) {
          return caja.top <= arriba + TOLERANCIA && caja.bottom >= abajo - TOLERANCIA;
        }
        return caja.top >= arriba - TOLERANCIA && caja.bottom <= abajo + TOLERANCIA;
      }

      function hijoDirecto(padre, prueba) {
        for (var i = 0; i < padre.children.length; i += 1) {
          if (prueba(padre.children[i])) return padre.children[i];
        }
        return null;
      }

      function esCuenta(nodo) {
        return nodo.classList.contains("q");
      }

      function esSmall(nodo) {
        return nodo.tagName === "SMALL";
      }

      function ponerCuenta(enlace, n) {
        var q = hijoDirecto(enlace, esCuenta);
        if (n > 0) {
          if (!q) {
            q = document.createElement("span");
            q.className = "q";
            enlace.appendChild(q);
          }
          q.textContent = String(n);
          return;
        }
        if (q && q.parentNode) q.parentNode.removeChild(q);
      }

      function actualizarBusqueda(enlace, info) {
        var n = info.nuevas || 0;
        ponerCuenta(enlace, n);
        var small = hijoDirecto(enlace, esSmall);
        if (n > 0) {
          if (small && small.parentNode) small.parentNode.removeChild(small);
          return;
        }
        if (!small) {
          small = document.createElement("small");
          enlace.appendChild(small);
        }
        small.textContent = info.ultima || "–";
      }

      function actualizarBanda(bloque, suma) {
        var banda = bloque.querySelector("summary.banda");
        if (!banda) return;
        var q = hijoDirecto(banda, esCuenta);
        var small = hijoDirecto(banda, esSmall);
        if (suma > 0) {
          if (!q) {
            q = document.createElement("span");
            q.className = "q";
            if (small) banda.insertBefore(q, small);
            else banda.appendChild(q);
          } else if (small && q.nextSibling !== small) {
            banda.insertBefore(q, small);
          }
          q.textContent = String(suma);
          return;
        }
        if (q && q.parentNode) q.parentNode.removeChild(q);
      }

      function actualizarCabecera(confirmadas) {
        var texto = document.querySelector("[data-nuevas]");
        if (!texto) return;
        var actual = parseInt(texto.getAttribute("data-nuevas"), 10);
        if (isNaN(actual)) actual = 0;
        var quedan = Math.max(0, actual - confirmadas);
        texto.setAttribute("data-nuevas", String(quedan));
        if (quedan > 0) {
          texto.textContent = "";
          var negrita = document.createElement("b");
          negrita.textContent = quedan + (quedan === 1 ? " foto" : " fotos");
          texto.appendChild(negrita);
          texto.appendChild(document.createTextNode(" desde la última visita"));
          return;
        }
        texto.textContent = "Todo visto";
        var boton = document.querySelector(".marcar-vistas");
        if (boton) boton.hidden = true;
      }

      function aplicarCuentas(data, confirmadas) {
        var busquedas = (data && data.busquedas) || {};
        Array.prototype.forEach.call(
          document.querySelectorAll("[data-busqueda]"),
          function (enlace) {
            var id = enlace.getAttribute("data-busqueda");
            if (!Object.prototype.hasOwnProperty.call(busquedas, id)) return;
            actualizarBusqueda(enlace, busquedas[id]);
          }
        );
        Array.prototype.forEach.call(document.querySelectorAll(".sb .bloque"), function (bloque) {
          var suma = 0;
          Array.prototype.forEach.call(bloque.querySelectorAll("[data-busqueda]"), function (enlace) {
            var id = enlace.getAttribute("data-busqueda");
            if (Object.prototype.hasOwnProperty.call(busquedas, id)) {
              suma += busquedas[id].nuevas || 0;
            }
          });
          actualizarBanda(bloque, suma);
        });
        if (confirmadas && confirmadas.length) actualizarCabecera(confirmadas.length);
      }

      function enviar() {
        if (enVuelo || !cola.length || bloqueado) return;
        var ids = cola;
        cola = [];
        enVuelo = ids;
        var cuerpo = ids.map(function (id) {
          return "ids=" + encodeURIComponent(id);
        }).join("&");
        fetch("/novedades/fotos-vistas", {
          method: "POST",
          credentials: "same-origin",
          keepalive: true,
          headers: { "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8" },
          body: cuerpo
        })
          .then(function (res) {
            if (!res.ok || res.redirected) throw new Error(res.status);
            return res.json();
          })
          .then(function (data) {
            enVuelo = null; // ya guardadas: un fallo al pintar no las reenvía
            aplicarCuentas(data, ids);
            if (cola.length && !bloqueado) enviar();
          })
          .catch(function (error) {
            console.warn("No se pudieron marcar las fotos vistas; se reintenta al desplazar:", error);
            var fallidos = enVuelo || [];
            enVuelo = null;
            cola = fallidos.concat(cola);
            bloqueado = true;
          });
      }

      function marcar(foto) {
        foto.classList.remove("nv");
        var id = foto.getAttribute("data-foto");
        if (id) cola.push(id);
      }

      function enteras() {
        var lista = [];
        Array.prototype.forEach.call(
          document.querySelectorAll(".im.nv[data-foto]"),
          function (foto) {
            if (fotoEntera(foto)) lista.push(foto);
          }
        );
        return lista;
      }

      function revisar() {
        rafPedido = 0;
        if (menuAbierto()) return;
        var lista = enteras();
        if (!activo) {
          antes = {};
          lista.forEach(function (foto) {
            antes[foto.getAttribute("data-foto")] = true;
          });
          return;
        }
        lista.forEach(marcar);
        if (lista.length) enviar();
      }

      function pedirRevision() {
        if (rafPedido) return;
        rafPedido = requestAnimationFrame(revisar);
      }

      function activar() {
        activo = true;
        bloqueado = false;
        if (rafPedido) {
          cancelAnimationFrame(rafPedido);
          rafPedido = 0;
        }
        var ahora = enteras();
        Array.prototype.forEach.call(
          document.querySelectorAll(".im.nv[data-foto]"),
          function (foto) {
            var id = foto.getAttribute("data-foto");
            if (antes[id] || ahora.indexOf(foto) !== -1) marcar(foto);
          }
        );
        antes = {};
        enviar();
      }

      function gesto() {
        if (menuAbierto()) return;
        if (!activo) {
          activar();
          return;
        }
        bloqueado = false;
        enviar();
      }

      window.addEventListener("scroll", function () {
        gesto();
        pedirRevision();
      });
      window.addEventListener("resize", pedirRevision);
      document.addEventListener("load", pedirRevision, true);
      window.addEventListener("wheel", function (e) {
        if (e.ctrlKey || dentroLateral(e.target)) return;
        gesto();
      }, { passive: true });
      window.addEventListener("touchmove", function (e) {
        if (dentroLateral(e.target)) return;
        gesto();
      }, { passive: true });
      document.addEventListener("keydown", function (e) {
        if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
        var clave = e.key;
        if (
          clave !== " " && clave !== "Spacebar" && clave !== "ArrowUp" &&
          clave !== "ArrowDown" && clave !== "PageUp" && clave !== "PageDown" &&
          clave !== "Home" && clave !== "End"
        ) return;
        var destino = e.target;
        if (destino && destino.closest && destino.closest(".sb")) return;
        if (destino && destino.closest && destino.closest("input, select, textarea, button")) return;
        if (clave === " " && destino && destino.closest && destino.closest("a")) return;
        gesto();
      });

      window.addEventListener("pagehide", function () {
        if (!cola.length || !navigator.sendBeacon) return;
        var datos = new FormData();
        cola.forEach(function (id) { datos.append("ids", id); });
        actualizarCabecera(cola.length); // por si se vuelve a esta misma página
        cola = [];
        navigator.sendBeacon("/novedades/fotos-vistas", datos);
      });

      window.addEventListener("pageshow", function (e) {
        if (!e.persisted) return;
        fetch("/novedades/fotos-vistas", {
          method: "POST",
          credentials: "same-origin",
          keepalive: true
        })
          .then(function (res) {
            if (!res.ok || res.redirected) throw new Error(res.status);
            return res.json();
          })
          .then(function (data) { aplicarCuentas(data, []); })
          .catch(function () {}); // sin red no hay cuentas que poner al día
      });

      revisar();
    })();
  }

  // Nombres que no caben en el lateral: se arrastran para leer lo que queda
  // oculto. Arrastrar no abre la búsqueda; un clic sin mover, sí.
  var MOVIMIENTO_MINIMO = 4; // px; por debajo es el pulso de un clic
  function marcarOculto(nombre) {
    var resto = nombre.scrollWidth - nombre.clientWidth;
    nombre.classList.toggle("sigue", nombre.scrollLeft < resto - 1);
    nombre.classList.toggle("empezado", resto > 1 && nombre.scrollLeft > 1);
  }
  var nombres = Array.prototype.slice.call(document.querySelectorAll(".sb .k-nombre"));
  var alCambiarAncho = new ResizeObserver(function (entradas) {
    entradas.forEach(function (entrada) { marcarOculto(entrada.target); });
  });
  nombres.forEach(function (nombre) {
    var desde = null, scrollInicial = 0, arrastrado = false;
    alCambiarAncho.observe(nombre);
    nombre.addEventListener("scroll", function () { marcarOculto(nombre); });
    nombre.addEventListener("pointerdown", function (e) {
      arrastrado = false;
      if (e.button !== 0 || nombre.scrollWidth <= nombre.clientWidth) return;
      desde = e.clientX;
      scrollInicial = nombre.scrollLeft;
    });
    nombre.addEventListener("pointermove", function (e) {
      if (desde === null) return;
      if (!arrastrado && Math.abs(e.clientX - desde) < MOVIMIENTO_MINIMO) return;
      if (!arrastrado) {
        arrastrado = true;
        nombre.setPointerCapture(e.pointerId);
        nombre.classList.add("arrastrando");
      }
      nombre.scrollLeft = scrollInicial - (e.clientX - desde);
    });
    ["pointerup", "pointercancel"].forEach(function (tipo) {
      nombre.addEventListener(tipo, function () {
        desde = null;
        nombre.classList.remove("arrastrando");
      });
    });
    // Sin captura, soltar fuera no avisa: sin esto seguiría «agarrado» al volver.
    nombre.addEventListener("pointerleave", function () { if (!arrastrado) desde = null; });
    // El arrastre propio de los enlaces se llevaría la dirección en vez del texto.
    nombre.addEventListener("dragstart", function (e) { e.preventDefault(); });
    nombre.parentElement.addEventListener("dragstart", function (e) {
      if (desde !== null) e.preventDefault();
    });
    nombre.parentElement.addEventListener("click", function (e) {
      if (arrastrado) e.preventDefault();
      arrastrado = false;
    });
  });
  // La letra propia llega después de medir y cambia el ancho del texto, no el de la caja.
  document.fonts.ready.then(function () { nombres.forEach(marcarOculto); });

  var menuBtn = document.querySelector(".menu-btn");
  if (menuBtn) {
    menuBtn.addEventListener("click", function () {
      var abierto = document.body.classList.toggle("nav-abierto");
      menuBtn.setAttribute("aria-expanded", abierto ? "true" : "false");
    });
  }

  // Ficha de foto: la tira conserva su scroll al pasar de una foto a otra de la
  // misma búsqueda. Si se llega pinchando en ella, siempre; si no (flechas), se
  // centra cuando la abierta no se vería, y moviendo la lista, nunca la página
  // (scrollIntoView arrastraría el documento).
  var stripList = document.getElementById("tira");
  var stripKey = stripList && "tira-" + stripList.dataset.search;
  var clickedInStrip = false;
  var saveStrip = function () {
    // Oculta (foto a tamaño real) su scroll es 0 y pisaría el bueno.
    if (!stripList || !stripList.clientHeight) return;
    sessionStorage.setItem(
      stripKey,
      JSON.stringify([stripList.scrollTop, stripList.scrollLeft, clickedInStrip])
    );
  };
  var placeStrip = function () {
    var current = stripList && stripList.querySelector("a.actual");
    if (!current) return;
    var saved = JSON.parse(sessionStorage.getItem(stripKey) || "[0, 0, false]");
    stripList.scrollTop = saved[0];
    stripList.scrollLeft = saved[1];
    if (saved[2]) return;
    // La lista puede acabar por debajo del borde de la ventana.
    var bottom = Math.min(
      stripList.clientHeight,
      window.innerHeight - stripList.getBoundingClientRect().top
    );
    // En pantalla estrecha la tira puede estar entera más abajo.
    if (bottom < current.offsetHeight) bottom = stripList.clientHeight;
    var top = current.offsetTop - stripList.scrollTop;
    var left = current.offsetLeft - stripList.scrollLeft;
    var visible =
      top >= 0 && top + current.offsetHeight <= bottom &&
      left >= 0 && left + current.offsetWidth <= stripList.clientWidth;
    if (visible) return;
    stripList.scrollTop = current.offsetTop - (stripList.clientHeight - current.offsetHeight) / 2;
    stripList.scrollLeft = current.offsetLeft - (stripList.clientWidth - current.offsetWidth) / 2;
  };
  placeStrip();
  window.addEventListener("pagehide", saveStrip);
  if (stripList) {
    stripList.addEventListener("click", function (e) {
      // Con modificador abre otra pestaña y esta se queda donde está.
      clickedInStrip = !!e.target.closest("a") && !(e.ctrlKey || e.metaKey || e.shiftKey);
    });
  }

  // Si el navegador recupera la página de memoria al volver, recarga entera
  // para refrescar la línea roja y las marcas de la tira.
  // Solo en la ficha: en otras páginas se perdería lo escrito en un formulario.
  if (stripList) {
    window.addEventListener("pageshow", function (e) {
      if (e.persisted) window.location.reload();
    });
  }

  // Ficha de foto: «Volver» deshace los pasos dados entre fichas con el
  // historial, para que el navegador recupere la página de origen y su scroll.
  var volverLink = document.getElementById("volver");
  if (volverLink) {
    var estado = history.state;
    if (!estado || typeof estado !== "object") estado = {};
    var fichaDepth = estado.fichaDepth;
    if (typeof fichaDepth !== "number") {
      var mismoOrigen = false;
      var desdeFicha = false;
      if (document.referrer) {
        try {
          var referrer = new URL(document.referrer);
          if (referrer.origin === window.location.origin) {
            mismoOrigen = true;
            desdeFicha = referrer.pathname.indexOf("/asset/") === 0;
          }
        } catch (err) {
          mismoOrigen = false; // referencia no válida: se trata como externa
        }
      }
      if (mismoOrigen && desdeFicha) {
        var guardada = parseInt(sessionStorage.getItem("ficha-depth"), 10);
        fichaDepth = guardada > 0 ? guardada + 1 : 0;
      } else if (mismoOrigen) {
        fichaDepth = 1;
      } else {
        fichaDepth = 0;
      }
    }
    estado.fichaDepth = fichaDepth;
    history.replaceState(estado, "");
    sessionStorage.setItem("ficha-depth", String(fichaDepth));
    volverLink.addEventListener("click", function (e) {
      if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      if (fichaDepth > 0 && fichaDepth < history.length) {
        e.preventDefault();
        history.go(-fichaDepth);
      }
    });
  }

  // Ficha de foto: copia el pie con la API del portapapeles si la hay; si no,
  // con una textarea temporal fuera de la vista.
  var copyButton = document.getElementById("copiar-pie");
  if (copyButton) {
    var COPY_FEEDBACK_MS = 1500;
    var copyTimer = null;
    var fallbackCopy = function (text) {
      var area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.top = "-1000px";
      area.style.left = "-1000px";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      var ok = false;
      try {
        ok = document.execCommand("copy");
      } catch (err) {
        ok = false;
      }
      document.body.removeChild(area);
      copyButton.focus();
      return ok;
    };
    var copyText = function (text) {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        try {
          return navigator.clipboard.writeText(text).then(
            function () { return true; },
            function () { return fallbackCopy(text); }
          );
        } catch (err) {
          return Promise.resolve(fallbackCopy(text));
        }
      }
      return Promise.resolve(fallbackCopy(text));
    };
    copyButton.addEventListener("click", function () {
      copyText(copyButton.dataset.pie || "").then(function (ok) {
        copyButton.textContent = ok ? "Copiado" : "No se pudo copiar";
        if (copyTimer) clearTimeout(copyTimer);
        copyTimer = setTimeout(function () {
          copyButton.textContent = "Copiar pie";
          copyTimer = null;
        }, COPY_FEEDBACK_MS);
      });
    });
  }

  // Ficha de foto: se ve a 1024 y un clic la lleva a su tamaño real. El pie
  // dice de qué tamaño es la guardada, que no es igual en todas las agencias.
  var photo = document.getElementById("asset-img");
  if (photo) {
    var hint = document.getElementById("zoom-hint");
    var describe = function () {
      if (!hint || !photo.naturalWidth) return;
      var real = photo.naturalWidth + "×" + photo.naturalHeight + " px";
      // Nunca se amplía: si la foto cabe entera, ya está a tamaño real y no hay
      // nada que ofrecer. Solo cuando el ancho de la página la reduce tiene
      // sentido el clic. El estado «ampliada» va primero: ahí el ancho coincide
      // con el nativo y si no, no habría manera de saber cómo volver.
      if (photo.classList.contains("full")) {
        hint.textContent = real + " · tamaño real, clic para ajustar a la ventana";
      } else if (photo.clientWidth >= photo.naturalWidth) {
        hint.textContent = real;
      } else {
        hint.textContent = real + " · ajustada a la ventana, clic para tamaño real";
      }
    };
    photo.addEventListener("click", function () {
      saveStrip();
      photo.classList.toggle("full");
      describe();
      if (!photo.classList.contains("full")) placeStrip();
    });
    if (photo.complete) describe();
    photo.addEventListener("load", describe);
  }

  // Ficha de foto: ← y → siguen los enlaces anterior y siguiente, que ya van
  // en el orden de la búsqueda; Escape vuelve a la búsqueda. Dentro de un campo
  // de texto no se toca ninguna tecla: ahí manda el formulario. Con modificador
  // tampoco: Alt+← es «atrás» del navegador. Con la tecla mantenida, tampoco,
  // que pediría fichas en ráfaga.
  document.addEventListener("keydown", function (e) {
    if (e.target && e.target.closest && e.target.closest("input, select, textarea")) return;
    if (e.key === "Escape") {
      var volver = document.querySelector("a[data-volver]");
      if (volver) {
        e.preventDefault();
        window.location.href = volver.href;
      }
      return;
    }
    var rel = { ArrowLeft: "prev", ArrowRight: "next" }[e.key];
    if (!rel || e.repeat || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    var link = document.querySelector('a[rel="' + rel + '"]');
    if (!link) return;
    e.preventDefault();
    window.location.href = link.href;
  });

  // --- Calendario de resultados --------------------------------------------
  // Un único popover para todo el panel. Va colgado de body y no de la fila
  // porque cualquier contenedor con scroll recortaría lo que se sale de él.
  if (onDashboard) {
    var MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
    var DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"];
    var pop = null;
    var popButton = null;
    var popSearchId = null;
    var popYear = 0;
    var popMonth = 0;

    function ensurePopover() {
      if (pop) return pop;
      pop = document.createElement("div");
      pop.className = "cal-pop";
      pop.hidden = true;
      pop.setAttribute("role", "dialog");
      pop.setAttribute("aria-label", "Calendario de resultados");
      document.body.appendChild(pop);
      return pop;
    }

    function showError() {
      // Se conserva la cabecera del mes y sus flechas: el aviso va en el pie y
      // así se puede reintentar sin cerrar y volver a abrir el calendario.
      renderCalendar(popYear, popMonth, {});
      pop.querySelector(".cal-foot").textContent = "No se pudo cargar el calendario.";
    }

    function renderCalendar(year, month, days) {
      popYear = year;
      popMonth = month;
      pop.textContent = "";

      var head = document.createElement("div");
      head.className = "cal-head";
      var prev = document.createElement("button");
      prev.type = "button";
      prev.className = "cal-nav";
      prev.textContent = "‹";
      prev.setAttribute("aria-label", "Mes anterior");
      // Sin cortar la propagación, el clic llega a document cuando el botón ya
      // se ha sustituido al repintar, y el listener lo toma por un clic fuera.
      prev.addEventListener("click", function (e) {
        e.stopPropagation();
        stepMonth(-1);
      });
      var title = document.createElement("span");
      title.className = "cal-title";
      title.textContent = MESES[month - 1] + " " + year;
      var next = document.createElement("button");
      next.type = "button";
      next.className = "cal-nav";
      next.textContent = "›";
      next.setAttribute("aria-label", "Mes siguiente");
      next.addEventListener("click", function (e) {
        e.stopPropagation();
        stepMonth(1);
      });
      head.appendChild(prev);
      head.appendChild(title);
      head.appendChild(next);
      pop.appendChild(head);

      var grid = document.createElement("div");
      grid.className = "cal-grid";
      DIAS.forEach(function (nombre) {
        var dow = document.createElement("div");
        dow.className = "cal-dow";
        dow.textContent = nombre;
        grid.appendChild(dow);
      });

      // Semana de lunes a domingo: getUTCDay() devuelve 0 para domingo.
      var offset = (new Date(Date.UTC(year, month - 1, 1)).getUTCDay() + 6) % 7;
      for (var hueco = 0; hueco < offset; hueco += 1) {
        grid.appendChild(document.createElement("div"));
      }

      var total = new Date(Date.UTC(year, month, 0)).getUTCDate();
      var hoy = new Date();
      for (var dia = 1; dia <= total; dia += 1) {
        var celda = document.createElement("div");
        celda.className = "cal-day";
        celda.textContent = String(dia);
        if (days[dia]) {
          celda.classList.add("has");
          celda.title = days[dia] === 1 ? "1 foto" : days[dia] + " fotos";
        }
        if (
          year === hoy.getUTCFullYear() &&
          month === hoy.getUTCMonth() + 1 &&
          dia === hoy.getUTCDate()
        ) {
          celda.classList.add("today");
        }
        grid.appendChild(celda);
      }
      pop.appendChild(grid);

      var foot = document.createElement("div");
      foot.className = "cal-foot";
      var conResultados = Object.keys(days).length;
      foot.textContent = conResultados
        ? conResultados + (conResultados === 1 ? " día con resultados" : " días con resultados")
        : "sin resultados este mes";
      pop.appendChild(foot);
    }

    function loadMonth(year, month) {
      var searchId = popSearchId;
      renderCalendar(year, month, {});
      fetch("/searches/" + searchId + "/calendar?year=" + year + "&month=" + month)
        .then(function (res) {
          if (!res.ok) throw new Error(res.status);
          return res.json();
        })
        .then(function (data) {
          // Si mientras llegaba se cambió de mes o de búsqueda, ya no pinta nada.
          if (popSearchId !== searchId || data.year !== popYear || data.month !== popMonth) return;
          var days = {};
          data.days.forEach(function (d) { days[d.day] = d.count; });
          renderCalendar(data.year, data.month, days);
        })
        .catch(function () {
          if (popSearchId !== searchId || popYear !== year || popMonth !== month) return;
          showError();
        });
    }

    function stepMonth(delta) {
      var month = popMonth + delta;
      var year = popYear;
      if (month < 1) { month = 12; year -= 1; }
      if (month > 12) { month = 1; year += 1; }
      loadMonth(year, month);
    }

    function placePopover(button) {
      var box = button.getBoundingClientRect();
      var width = pop.offsetWidth;
      var height = pop.offsetHeight;
      var margin = 8;
      var left = box.left;
      if (left + width > window.innerWidth - margin) {
        left = window.innerWidth - width - margin;
      }
      if (left < margin) left = margin;
      var top = box.bottom + 4;
      if (top + height > window.innerHeight - margin) {
        top = box.top - height - 4;
        if (top < margin) top = margin;
      }
      pop.style.left = left + "px";
      pop.style.top = top + "px";
    }

    function showPopover(button) {
      ensurePopover();
      if (popButton && popButton !== button) {
        popButton.setAttribute("aria-expanded", "false");
      }
      popButton = button;
      popSearchId = parseInt(button.dataset.searchId, 10);
      button.setAttribute("aria-expanded", "true");
      calendarOpen = true;
      var ahora = new Date();
      var year = ahora.getUTCFullYear();
      var month = ahora.getUTCMonth() + 1;
      pop.hidden = false;
      loadMonth(year, month);
      placePopover(button);
    }

    function closePopover(returnFocus) {
      if (!pop || pop.hidden) return;
      pop.hidden = true;
      calendarOpen = false;
      popSearchId = null;
      if (popButton) popButton.setAttribute("aria-expanded", "false");
      var button = popButton;
      popButton = null;
      if (returnFocus && button) button.focus();
    }

    document.addEventListener("click", function (e) {
      var button = e.target.closest ? e.target.closest(".cal-btn") : null;
      if (button) {
        if (pop && popButton === button && !pop.hidden) closePopover(false);
        else showPopover(button);
        return;
      }
      if (pop && !pop.hidden && !pop.contains(e.target)) closePopover(false);
    });

    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") closePopover(true);
    });

    // El popover es fijo: en cuanto el icono se mueve con un scroll o cambia
    // la ventana, se quedaría colgado señalando al aire. Se cierra.
    window.addEventListener("scroll", function () { closePopover(false); }, true);
    window.addEventListener("resize", function () { closePopover(false); });
  }

})();

// --- Logotipo de «Acerca de»: se abre una vez al entrar --------------------
(function () {
  var DURACION = 4000;  // apertura completa (2,7 s) y un momento para verla
  var logo = document.querySelector("[data-abre-logo]");
  if (!logo) return;
  requestAnimationFrame(function () {
    logo.classList.add("lg-abierto");
    setTimeout(function () { logo.classList.remove("lg-abierto"); }, DURACION);
  });
})();

// --- Página de una búsqueda: mes a la vista, destacado en la columna --------
(function () {
  var HOLGURA = 34;     // px por debajo de donde queda el rótulo al saltar a su mes
  var TOLERANCIA = 4;   // px que puede moverse la página sin soltar el mes pulsado
  var columna = document.querySelector(".es");
  var rotulos = Array.prototype.slice.call(document.querySelectorAll('.rp[id^="m-"]'));
  if (!columna || !rotulos.length) return;

  var enlaces = {};
  Array.prototype.forEach.call(columna.querySelectorAll("a"), function (a) {
    enlaces[a.hash.slice(1)] = a;
  });
  var marca = document.createElement("span");
  marca.className = "es-marca";
  columna.insertBefore(marca, columna.firstChild);

  var actual = null;
  var pulsado = null;   // { mes, y }: mes elegido en la columna y dónde quedó la página
  var pedido = false;

  // Manda el último rótulo que ha pasado la línea. En la última pantalla la línea
  // baja hasta el pie: si no, los meses finales, cortos, no llegarían nunca a ella.
  function mesALaVista() {
    if (pulsado && Math.abs(window.scrollY - pulsado.y) <= TOLERANCIA) return pulsado.mes;
    pulsado = null;
    var alto = window.innerHeight;
    var linea = parseFloat(getComputedStyle(rotulos[0]).scrollMarginTop) + HOLGURA;
    var recorrido = document.documentElement.scrollHeight - alto;
    var final = Math.min(recorrido, alto - linea);   // tramo en que la línea baja
    var resta = Math.max(0, recorrido - window.scrollY);
    if (final > 0 && resta < final) linea = alto - (alto - linea) * resta / final;
    var mes = rotulos[0].id;
    rotulos.forEach(function (rotulo) {
      if (rotulo.getBoundingClientRect().top <= linea) mes = rotulo.id;
    });
    return mes;
  }

  function colocar(enlace) {
    marca.style.width = enlace.offsetWidth + "px";
    marca.style.height = enlace.offsetHeight + "px";
    marca.style.translate = enlace.offsetLeft + "px " + enlace.offsetTop + "px";
  }

  // Con muchos meses la columna tiene su propio scroll: el destacado, siempre visible.
  function asomar(enlace) {
    var arriba = enlace.offsetTop;
    var abajo = arriba + enlace.offsetHeight;
    if (arriba < columna.scrollTop) columna.scrollTop = arriba;
    else if (abajo > columna.scrollTop + columna.clientHeight) {
      columna.scrollTop = abajo - columna.clientHeight;
    }
  }

  function actualizar() {
    pedido = false;
    var enlace = enlaces[mesALaVista()];
    if (!enlace || enlace === actual) return;
    if (actual) {
      actual.classList.remove("on");
      actual.removeAttribute("aria-current");
      marca.classList.add("es-viva");   // la primera colocación, sin deslizar
    }
    actual = enlace;
    enlace.classList.add("on");
    enlace.setAttribute("aria-current", "true");
    colocar(enlace);
    asomar(enlace);
  }

  function pedir() {
    if (pedido) return;
    pedido = true;
    requestAnimationFrame(actualizar);
  }

  // Tras el salto a un mes manda el elegido, aunque no quepa arriba del todo.
  function fijar(mes) {
    if (enlaces[mes] && document.getElementById(mes)) pulsado = { mes: mes, y: window.scrollY };
    pedir();
  }

  columna.addEventListener("click", function (e) {
    var enlace = e.target.closest("a");
    if (enlace) requestAnimationFrame(function () { fijar(enlace.hash.slice(1)); });
  });
  window.addEventListener("load", function () {
    var destino = document.getElementById(window.location.hash.slice(1));
    // Al volver atrás el navegador repone el scroll: solo cuenta si se está en ese mes.
    if (destino && destino.getBoundingClientRect().top >= 0 &&
        destino.getBoundingClientRect().top < window.innerHeight) fijar(destino.id);
    else pedir();
  });
  window.addEventListener("scroll", pedir, { passive: true });
  window.addEventListener("resize", function () {
    if (actual) {
      marca.classList.remove("es-viva");
      colocar(actual);
    }
    pedir();
  });
  actualizar();
})();

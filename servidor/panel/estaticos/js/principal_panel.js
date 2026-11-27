/* Orquestador principal del Panel Operativo STU BUAP: menú lateral, WebSockets y eventos. */
(function () {
  const {
    CLAVE_TOKEN_ADMIN,
    estado,
    llamarApi,
    descargarCsvAutenticado,
    mostrarAlerta,
    mostrarPantallaAcceso,
    mostrarContenidoPanel,
    cerrarModal,
  } = window.PanelStu;

  const {
    cargarRutasYSalidas,
    cargarDetalleSalida,
    pintarSalidas,
    mostrarInfoAsiento,
    abrirModalEditarSalida,
    abrirModalSuspenderRuta,
    abrirModalContingenciaSalida,
  } = window.VistaRutas;

  const {
    pintarPagos,
    cargarPagos,
    cargarMovimientos,
    cargarBoletos,
    verQr,
    guardarCopiaQr,
    pintarDispositivos,
    cargarDispositivos,
    pintarEstudiantes,
    cargarEstudiantes,
  } = window.VistaOperacion;

  function cambiarVista(nombreVista) {
    estado.vistaActual = nombreVista;
    document.querySelectorAll(".boton-nav[data-vista]").forEach((btn) => {
      btn.classList.toggle("activo", btn.dataset.vista === nombreVista);
    });
    document.querySelectorAll(".vista-panel").forEach((sec) => {
      sec.hidden = sec.id !== `vista-${nombreVista}`;
    });
  }

  function pintarIndicadores(ind) {
    document.getElementById("ind-rutas-activas").textContent = Number(ind.rutasActivas || 0);
    document.getElementById("ind-rutas-suspendidas").textContent = `${Number(ind.rutasSuspendidas || 0)} suspendidas`;
    document.getElementById("ind-pagos-ok").textContent = Number(ind.pagosConfirmados || 0);
    document.getElementById("ind-recaudacion").textContent = `$${Number(ind.recaudacionMxn || 0).toFixed(2)} MXN (${Number(ind.pagosPendientes || 0)} pend.)`;
    document.getElementById("ind-boletos-activos").textContent = Number(ind.boletosConfirmados || 0);
    document.getElementById("ind-boletos-usados").textContent = `${Number(ind.boletosUtilizados || 0)} abordados`;
    document.getElementById("ind-cambios").textContent = Number(ind.cambiosHorario || 0);
    document.getElementById("ind-cancelaciones").textContent = `${Number(ind.pasajesRecuperados || 0)} pasajes devueltos`;
    document.getElementById("ind-abordajes").textContent = `${Number(ind.abordajesAprobados || 0)} / ${Number(ind.abordajesRechazados || 0)}`;
    document.getElementById("ind-estudiantes").textContent = `${Number(ind.estudiantesRegistrados || 0)} estudiantes (${Number(ind.pasajesDisponiblesTotales || 0)} pasajes)`;
  }

  function pintarPoliticas(pol) {
    document.getElementById("pol-precio").value = pol.precio_pasaje;
    document.getElementById("pol-max-recarga").value = pol.max_pasajes_recarga;
    document.getElementById("pol-min-cambio").value = pol.min_minutos_cambio;
    document.getElementById("pol-min-cancel").value = pol.min_minutos_cancelacion;
    document.getElementById("pol-max-cambios").value = pol.max_cambios_por_boleto;
    document.getElementById("pol-misma-ruta").checked = Boolean(pol.cambio_misma_ruta_obligatorio);
    document.getElementById("pol-spei").checked = Boolean(pol.habilitar_spei);
    document.getElementById("pol-codi").checked = Boolean(pol.habilitar_codi);
  }

  function agregarEventoFlujo(evento, alInicio = true) {
    const flujo = document.getElementById("flujo-eventos");
    if (!flujo || !evento || evento.tipo === "LATIDO" || evento.tipo === "CONEXION_ESTABLECIDA") return;
    const fila = document.createElement("div");
    const tipoSeguro = String(evento.tipo || "").replace(/[^A-Z0-9_]/g, "");
    fila.className = `fila-evento ${tipoSeguro}`;
    const hora = evento.fechaHora ? new Date(evento.fechaHora).toLocaleTimeString() : "";

    const meta = document.createElement("div");
    meta.className = "meta-evento";
    const negrita = document.createElement("strong");
    negrita.textContent = evento.tipo || "EVENTO";
    const detalle = document.createElement("span");
    detalle.textContent = `${evento.matricula ? `Matrícula ${evento.matricula} · ` : ""}${hora}`;
    meta.append(negrita, detalle);

    const cuerpo = document.createElement("div");
    cuerpo.textContent = evento.mensaje || "";

    fila.append(meta, cuerpo);
    if (alInicio) flujo.prepend(fila);
    else flujo.appendChild(fila);
    while (flujo.children.length > 40) flujo.removeChild(flujo.lastChild);
  }

  async function cargarMetricas() {
    const { datos } = await llamarApi("/api/v1/administracion/metricas");
    if (!datos.ok) return;
    pintarIndicadores(datos.indicadores);
    pintarPoliticas(datos.politicas);
    if (datos.dispositivos) pintarDispositivos(datos.dispositivos);
    const flujo = document.getElementById("flujo-eventos");
    flujo.innerHTML = "";
    (datos.eventos || []).forEach((ev) => agregarEventoFlujo(ev, false));
  }

  let refrescoEnCurso = false;
  const alcancePendiente = new Set();
  let tuvoConexionWsPrevia = false;

  const BLOQUES_REFRESCO = {
    metricas: cargarMetricas,
    rutas: cargarRutasYSalidas,
    pagos: cargarPagos,
    movimientos: cargarMovimientos,
    boletos: cargarBoletos,
    estudiantes: cargarEstudiantes,
    dispositivos: cargarDispositivos,
  };

  function agregarBloques(alcance) {
    if (alcance === "TODO") {
      Object.keys(BLOQUES_REFRESCO).forEach((clave) => alcancePendiente.add(clave));
      return;
    }
    if (Array.isArray(alcance)) {
      alcance.forEach((clave) => {
        if (BLOQUES_REFRESCO[clave]) alcancePendiente.add(clave);
      });
    }
  }

  function resolverAlcanceEvento(tipoEvento) {
    if (!tipoEvento) return "TODO";
    if (tipoEvento.startsWith("PAGO_")) return ["metricas", "pagos", "movimientos", "estudiantes"];
    if (tipoEvento.startsWith("BOLETO_") || tipoEvento.startsWith("ABORDAJE_")) {
      return ["metricas", "rutas", "boletos", "movimientos", "estudiantes"];
    }
    if (tipoEvento.startsWith("SALIDA_") || tipoEvento.startsWith("RUTA_")) {
      return ["metricas", "rutas", "boletos"];
    }
    if (tipoEvento.startsWith("CUENTA_")) return ["metricas", "estudiantes"];
    if (tipoEvento.startsWith("POLITICA_")) return ["metricas"];
    return "TODO";
  }

  async function ejecutarRefrescoCoalescente() {
    if (refrescoEnCurso || !estado.tokenAdmin) return;
    refrescoEnCurso = true;
    try {
      while (alcancePendiente.size > 0 && estado.tokenAdmin) {
        const lote = Array.from(alcancePendiente);
        alcancePendiente.clear();
        await Promise.all(lote.map((clave) => BLOQUES_REFRESCO[clave]()));
      }
    } finally {
      refrescoEnCurso = false;
    }
  }

  function programarRefresco(alcance = "TODO") {
    if (!estado.tokenAdmin) return Promise.resolve();
    agregarBloques(alcance);
    return ejecutarRefrescoCoalescente();
  }

  async function refrescarTodo() {
    return programarRefresco("TODO");
  }

  function conectarTiempoReal() {
    if (!estado.tokenAdmin) return;
    const protocolo = location.protocol === "https:" ? "wss:" : "ws:";
    const urlWs = `${protocolo}//${location.host}/ws/eventos?token=${encodeURIComponent(estado.tokenAdmin)}&modelo=${encodeURIComponent("Panel Web STU")}`;
    const canal = new WebSocket(urlWs);
    estado.canalWs = canal;
    const indicador = document.getElementById("estado-conexion");

    canal.onopen = () => {
      indicador.textContent = "● Conectado en Tiempo Real";
      indicador.className = "estado-conexion en-linea";
      if (tuvoConexionWsPrevia) {
        programarRefresco("TODO");
      }
      tuvoConexionWsPrevia = true;
    };

    canal.onmessage = async (evento) => {
      const mensaje = JSON.parse(evento.data);
      if (!mensaje.tipo || mensaje.tipo === "LATIDO" || mensaje.tipo === "CONEXION_ESTABLECIDA") {
        return;
      }
      if (mensaje.tipo === "DISPOSITIVOS_ACTUALIZADOS") {
        pintarDispositivos(mensaje.resumen);
        return;
      }
      agregarEventoFlujo(mensaje, true);
      await programarRefresco(resolverAlcanceEvento(mensaje.tipo));
    };

    canal.onclose = () => {
      if (!estado.tokenAdmin) return;
      indicador.textContent = "● Reconectando...";
      indicador.className = "estado-conexion desconectado";
      estado.temporizadorReconectar = setTimeout(conectarTiempoReal, 1000);
    };
  }

  document.addEventListener("click", async (evento) => {
    const objetivo = evento.target.closest("[data-accion]");
    if (!objetivo) return;
    const accion = objetivo.dataset.accion;

    if (accion === "seleccionar-ruta-tabla") {
      estado.rutaSeleccionada = objetivo.dataset.id;
      const sel = document.getElementById("sel-ruta");
      if (sel) sel.value = estado.rutaSeleccionada;
      await cargarRutasYSalidas();
      return;
    }
    if (accion === "abrir-suspender-ruta") {
      abrirModalSuspenderRuta(objetivo.dataset.id);
      return;
    }
    if (accion === "confirmar-suspender-ruta") {
      const rutaId = objetivo.dataset.id;
      const motivo = document.getElementById("motivo-suspension-ruta")?.value.trim() || "Suspensión operativa STU";
      const { codigo, datos } = await llamarApi(`/api/v1/administracion/rutas/${encodeURIComponent(rutaId)}/estado`, {
        method: "PUT",
        body: JSON.stringify({ activa: false, reembolsarBoletosActivos: true, motivo }),
      });
      cerrarModal();
      mostrarAlerta("alerta-rutas", codigo < 400 && datos.ok, datos.mensaje || "No se pudo suspender la ruta");
      await programarRefresco(["metricas", "rutas", "boletos", "movimientos", "estudiantes"]);
      return;
    }
    if (accion === "reactivar-ruta") {
      const rutaId = objetivo.dataset.id;
      const { codigo, datos } = await llamarApi(`/api/v1/administracion/rutas/${encodeURIComponent(rutaId)}/estado`, {
        method: "PUT",
        body: JSON.stringify({ activa: true, reembolsarBoletosActivos: false }),
      });
      mostrarAlerta("alerta-rutas", codigo < 400 && datos.ok, datos.mensaje || "No se pudo reactivar la ruta");
      await programarRefresco(["metricas", "rutas"]);
      return;
    }
    if (accion === "eliminar-ruta") {
      const { codigo, datos } = await llamarApi(`/api/v1/administracion/rutas/${encodeURIComponent(objetivo.dataset.id)}`, {
        method: "DELETE",
      });
      mostrarAlerta("alerta-rutas", codigo < 400 && datos.ok, datos.mensaje || "No se pudo eliminar la ruta");
      await programarRefresco(["metricas", "rutas"]);
      return;
    }
    if (accion === "editar-salida") {
      evento.stopPropagation();
      abrirModalEditarSalida(objetivo.dataset.id);
      return;
    }
    if (accion === "abrir-contingencia-salida") {
      evento.stopPropagation();
      abrirModalContingenciaSalida(objetivo.dataset.id);
      return;
    }
    if (accion === "confirmar-contingencia-salida") {
      const salidaId = objetivo.dataset.id;
      const motivo =
        document.getElementById("motivo-contingencia-salida")?.value.trim() || "Contingencia operativa STU";
      const { codigo, datos } = await llamarApi(
        `/api/v1/administracion/salidas/${encodeURIComponent(salidaId)}/cancelar-contingencia`,
        {
          method: "POST",
          body: JSON.stringify({ motivo }),
        }
      );
      cerrarModal();
      mostrarAlerta("alerta-salidas", codigo < 400 && datos.ok, datos.mensaje || "Error en cancelación");
      await programarRefresco(["metricas", "rutas", "boletos", "movimientos", "estudiantes"]);
      return;
    }
    if (accion === "eliminar-salida") {
      evento.stopPropagation();
      const { codigo, datos } = await llamarApi(`/api/v1/administracion/salidas/${encodeURIComponent(objetivo.dataset.id)}`, {
        method: "DELETE",
      });
      mostrarAlerta("alerta-salidas", codigo < 400 && datos.ok, datos.mensaje || "No se pudo eliminar el horario");
      await programarRefresco(["metricas", "rutas", "boletos"]);
      return;
    }
    if (accion === "seleccionar-salida") {
      estado.salidaSeleccionadaId = objetivo.dataset.id;
      pintarSalidas();
      await cargarDetalleSalida();
      return;
    }
    if (accion === "ver-asiento") {
      mostrarInfoAsiento(Number(objetivo.dataset.numero), objetivo.dataset.estado, objetivo.dataset.titular);
      return;
    }
    if (accion === "conciliar-pago") {
      const { codigo, datos } = await llamarApi("/api/v1/administracion/pagos/conciliar", {
        method: "POST",
        body: JSON.stringify({ ordenId: objetivo.dataset.id, estado: objetivo.dataset.estado }),
      });
      mostrarAlerta("alerta-pagos", codigo < 400 && datos.ok, datos.mensaje || "Error en conciliación");
      await programarRefresco(["metricas", "pagos", "movimientos", "estudiantes"]);
      return;
    }
    if (accion === "ver-qr") {
      verQr(objetivo.dataset.id);
      return;
    }
    if (accion === "cargar-qr-guardado") {
      document.getElementById("campo-qr-abordaje").value = objetivo.dataset.codigo || "";
      return;
    }
    if (accion === "cambiar-estado-estudiante") {
      const matricula = objetivo.dataset.matricula;
      const nuevoEstado = objetivo.dataset.estado;
      const { codigo, datos } = await llamarApi(
        `/api/v1/administracion/estudiantes/${encodeURIComponent(matricula)}/estado`,
        {
          method: "PUT",
          body: JSON.stringify({ estado: nuevoEstado }),
        }
      );
      mostrarAlerta("alerta-estudiantes", codigo < 400 && datos.ok, datos.mensaje || "Error al actualizar cuenta");
      await programarRefresco(["metricas", "estudiantes"]);
      return;
    }
    if (accion === "cerrar-modal") {
      cerrarModal();
      return;
    }
    if (accion === "guardar-edicion-salida") {
      const salidaId = objetivo.dataset.id;
      const anden = document.getElementById("edit-salida-anden").value.trim();
      const estadoBase = document.getElementById("edit-salida-estado").value;
      const fechaValor = document.getElementById("edit-salida-fecha").value.trim();
      let fechaHoraSalida = null;
      let horaSalida = null;
      if (estadoBase === "PROXIMO") {
        horaSalida = "Hora por confirmar";
      } else if (fechaValor) {
        const dt = new Date(fechaValor);
        fechaHoraSalida = Number.isNaN(dt.getTime()) ? fechaValor : dt.toISOString();
      } else {
        mostrarAlerta("alerta-salidas", false, "Selecciona una fecha y hora válida en AM / PM.");
        return;
      }
      const { codigo, datos } = await llamarApi(`/api/v1/administracion/salidas/${encodeURIComponent(salidaId)}`, {
        method: "PUT",
        body: JSON.stringify({ horaSalida, anden, estadoBase, fechaHoraSalida }),
      });
      cerrarModal();
      mostrarAlerta("alerta-salidas", codigo < 400 && datos.ok, datos.mensaje || "Error al actualizar horario");
      await programarRefresco(["metricas", "rutas", "boletos"]);
    }
  });

  document.addEventListener("DOMContentLoaded", async () => {
    document.querySelectorAll(".boton-nav[data-vista]").forEach((btn) => {
      btn.addEventListener("click", () => cambiarVista(btn.dataset.vista));
    });

    document.getElementById("formulario-acceso-admin").addEventListener("submit", async (e) => {
      e.preventDefault();
      const correo = document.getElementById("acceso-correo").value.trim();
      const matricula = document.getElementById("acceso-matricula").value.trim();
      const contrasena = document.getElementById("acceso-contrasena").value;
      const { codigo, datos } = await llamarApi("/api/v1/autenticacion/ingresar", {
        method: "POST",
        body: JSON.stringify({ correo, matricula, contrasena }),
      });
      if (codigo !== 200 || !datos.ok || !datos.token) {
        mostrarAlerta("alerta-acceso", false, datos.mensaje || "Credenciales inválidas");
        return;
      }
      if (!datos.usuario || !["ADMIN", "OPERADOR"].includes(datos.usuario.rol)) {
        mostrarAlerta("alerta-acceso", false, "Esta cuenta es de estudiante y no tiene permisos administrativos.");
        return;
      }
      estado.tokenAdmin = datos.token;
      sessionStorage.setItem(CLAVE_TOKEN_ADMIN, datos.token);
      document.getElementById("acceso-contrasena").value = "";
      document.getElementById("alerta-acceso").style.display = "none";
      mostrarContenidoPanel();
      cambiarVista("resumen");
      await refrescarTodo();
      conectarTiempoReal();
    });

    document.getElementById("btn-cerrar-sesion").addEventListener("click", () => mostrarPantallaAcceso());
    document.getElementById("btn-guardar-qr").addEventListener("click", guardarCopiaQr);

    document.getElementById("sel-ruta").addEventListener("change", async (e) => {
      estado.rutaSeleccionada = e.target.value;
      await cargarRutasYSalidas();
    });

    document.getElementById("filtro-estado-pagos").addEventListener("change", (e) => {
      estado.filtroPagos = e.target.value;
      pintarPagos();
    });

    document.getElementById("buscador-estudiantes").addEventListener("input", (e) => {
      estado.busquedaEstudiante = e.target.value;
      pintarEstudiantes();
    });

    document.getElementById("btn-refrescar-dispositivos").addEventListener("click", cargarDispositivos);

    document.getElementById("btn-exportar-pagos-csv").addEventListener("click", () =>
      descargarCsvAutenticado("/api/v1/administracion/reportes/pagos.csv", "pagos_stu_buap.csv")
    );
    document.getElementById("btn-exportar-boletos-csv").addEventListener("click", () =>
      descargarCsvAutenticado("/api/v1/administracion/reportes/boletos.csv", "boletos_stu_buap.csv")
    );

    document.getElementById("formulario-nueva-ruta").addEventListener("submit", async (e) => {
      e.preventDefault();
      const id = document.getElementById("campo-ruta-id").value.trim();
      const nombre = document.getElementById("campo-ruta-nombre").value.trim();
      const origen = document.getElementById("campo-ruta-origen").value.trim();
      const destino = document.getElementById("campo-ruta-destino").value.trim();
      const { codigo, datos } = await llamarApi("/api/v1/administracion/rutas", {
        method: "POST",
        body: JSON.stringify({ id, nombre, origen, destino }),
      });
      mostrarAlerta("alerta-rutas", codigo < 400 && datos.ok, datos.mensaje || "No se pudo crear la ruta");
      if (datos.ok && datos.ruta) {
        document.getElementById("formulario-nueva-ruta").reset();
        estado.rutaSeleccionada = datos.ruta.id;
      }
      await programarRefresco(["metricas", "rutas"]);
    });

    const obtenerFechaFuturaInput = () => {
      const f = new Date(Date.now() + 60 * 60 * 1000);
      const pad = (n) => String(n).padStart(2, "0");
      return `${f.getFullYear()}-${pad(f.getMonth() + 1)}-${pad(f.getDate())}T${pad(f.getHours())}:${pad(f.getMinutes())}`;
    };

    const campoNuevaFecha = document.getElementById("campo-nueva-fecha");
    const selNuevoEstado = document.getElementById("sel-nuevo-estado");
    const sincronizarCampoFechaSalida = () => {
      if (!campoNuevaFecha || !selNuevoEstado) return;
      const esProximo = selNuevoEstado.value === "PROXIMO";
      campoNuevaFecha.disabled = esProximo;
      campoNuevaFecha.required = !esProximo;
      if (!esProximo && !campoNuevaFecha.value) {
        campoNuevaFecha.value = obtenerFechaFuturaInput();
      }
    };
    if (campoNuevaFecha) campoNuevaFecha.value = obtenerFechaFuturaInput();
    selNuevoEstado?.addEventListener("change", sincronizarCampoFechaSalida);
    sincronizarCampoFechaSalida();

    document.addEventListener("change", (ev) => {
      if (ev.target && ev.target.id === "edit-salida-estado") {
        const editFecha = document.getElementById("edit-salida-fecha");
        if (editFecha) {
          const esProximo = ev.target.value === "PROXIMO";
          editFecha.disabled = esProximo;
          if (!esProximo && !editFecha.value) {
            editFecha.value = obtenerFechaFuturaInput();
          }
        }
      }
    });

    document.getElementById("formulario-nueva-salida").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const rutaId = estado.rutaSeleccionada || document.getElementById("sel-ruta")?.value || "";
        if (!rutaId) {
          mostrarAlerta("alerta-salidas", false, "Selecciona una ruta antes de agregar el horario.");
          return;
        }
        const anden = document.getElementById("campo-nuevo-anden").value.trim();
        const estadoBase = selNuevoEstado.value;
        const fechaValor = campoNuevaFecha.value.trim();
        let fechaHoraSalida = null;
        let horaSalida = null;
        if (estadoBase === "PROXIMO") {
          horaSalida = "Hora por confirmar";
        } else if (fechaValor) {
          const dt = new Date(fechaValor);
          fechaHoraSalida = Number.isNaN(dt.getTime()) ? fechaValor : dt.toISOString();
        } else {
          mostrarAlerta("alerta-salidas", false, "Selecciona una fecha y hora de salida en AM / PM.");
          return;
        }
        const { codigo, datos } = await llamarApi("/api/v1/administracion/salidas", {
          method: "POST",
          body: JSON.stringify({
            rutaId,
            horaSalida,
            anden,
            estadoBase,
            fechaHoraSalida,
          }),
        });
        mostrarAlerta("alerta-salidas", codigo < 400 && datos.ok, datos.mensaje || "No se pudo agregar el horario");
        if (datos.ok && datos.salida) {
          campoNuevaFecha.value = obtenerFechaFuturaInput();
          estado.salidaSeleccionadaId = datos.salida.id;
        }
        await programarRefresco(["metricas", "rutas"]);
      } catch (err) {
        mostrarAlerta("alerta-salidas", false, "Error al agregar horario: " + (err?.message || "intenta de nuevo"));
      }
    });

    document.getElementById("btn-validar-qr").addEventListener("click", async () => {
      const codigoQr = document.getElementById("campo-qr-abordaje").value.trim();
      const { codigo, datos } = await llamarApi("/api/v1/administracion/abordaje/validar", {
        method: "POST",
        body: JSON.stringify({ codigoQr, operador: "Terminal Web STU" }),
      });
      const extra = datos.detalle
        ? ` (${datos.detalle.estudiante} · Asiento #${datos.detalle.asiento})`
        : ` [${datos.codigo || "ERROR"}]`;
      mostrarAlerta("alerta-abordaje", codigo < 400 && datos.permitido, `${datos.mensaje}${extra}`);
      await programarRefresco(["metricas", "rutas", "boletos", "movimientos", "estudiantes"]);
    });

    document.getElementById("formulario-politicas").addEventListener("submit", async (e) => {
      e.preventDefault();
      const carga = {
        precio_pasaje: parseFloat(document.getElementById("pol-precio").value),
        max_pasajes_recarga: parseInt(document.getElementById("pol-max-recarga").value, 10),
        min_minutos_cambio: parseInt(document.getElementById("pol-min-cambio").value, 10),
        min_minutos_cancelacion: parseInt(document.getElementById("pol-min-cancel").value, 10),
        max_cambios_por_boleto: parseInt(document.getElementById("pol-max-cambios").value, 10),
        cambio_misma_ruta_obligatorio: document.getElementById("pol-misma-ruta").checked,
        habilitar_spei: document.getElementById("pol-spei").checked,
        habilitar_codi: document.getElementById("pol-codi").checked,
      };
      const { codigo, datos } = await llamarApi("/api/v1/administracion/politicas", {
        method: "PUT",
        body: JSON.stringify(carga),
      });
      mostrarAlerta("alerta-politicas", codigo < 400 && datos.ok, datos.mensaje || "Error");
      await programarRefresco(["metricas"]);
    });

    document.getElementById("btn-reiniciar-demo").addEventListener("click", async () => {
      const { codigo, datos } = await llamarApi("/api/v1/administracion/demo/reiniciar", { method: "POST" });
      estado.codigosQrGuardados = [];
      document.getElementById("lista-qr-guardados").innerHTML = "";
      document.getElementById("caja-vista-qr").style.display = "none";
      document.getElementById("campo-qr-abordaje").value = "";
      ["alerta-pagos", "alerta-abordaje", "alerta-politicas", "alerta-salidas", "alerta-rutas", "alerta-estudiantes"].forEach(
        (id) => {
          const el = document.getElementById(id);
          if (el) el.style.display = "none";
        }
      );
      mostrarAlerta("alerta-sistema", codigo < 400 && datos.ok, datos.mensaje || "No se pudo reiniciar");
      await programarRefresco("TODO");
    });

    if (estado.tokenAdmin) {
      const { codigo, datos } = await llamarApi("/api/v1/administracion/metricas");
      if (codigo === 200 && datos.ok) {
        mostrarContenidoPanel();
        cambiarVista("resumen");
        await refrescarTodo();
        conectarTiempoReal();
        return;
      }
    }
    mostrarPantallaAcceso();
  });
})();

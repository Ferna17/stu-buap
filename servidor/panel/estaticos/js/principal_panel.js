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

  async function refrescarTodo() {
    if (!estado.tokenAdmin) return;
    await Promise.all([
      cargarMetricas(),
      cargarRutasYSalidas(),
      cargarPagos(),
      cargarMovimientos(),
      cargarBoletos(),
      cargarEstudiantes(),
      cargarDispositivos(),
    ]);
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
      await refrescarTodo();
    };

    canal.onclose = () => {
      if (!estado.tokenAdmin) return;
      indicador.textContent = "● Reconectando...";
      indicador.className = "estado-conexion desconectado";
      estado.temporizadorReconectar = setTimeout(conectarTiempoReal, 2500);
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
      await refrescarTodo();
      return;
    }
    if (accion === "reactivar-ruta") {
      const rutaId = objetivo.dataset.id;
      const { codigo, datos } = await llamarApi(`/api/v1/administracion/rutas/${encodeURIComponent(rutaId)}/estado`, {
        method: "PUT",
        body: JSON.stringify({ activa: true, reembolsarBoletosActivos: false }),
      });
      mostrarAlerta("alerta-rutas", codigo < 400 && datos.ok, datos.mensaje || "No se pudo reactivar la ruta");
      await refrescarTodo();
      return;
    }
    if (accion === "eliminar-ruta") {
      const { codigo, datos } = await llamarApi(`/api/v1/administracion/rutas/${encodeURIComponent(objetivo.dataset.id)}`, {
        method: "DELETE",
      });
      mostrarAlerta("alerta-rutas", codigo < 400 && datos.ok, datos.mensaje || "No se pudo eliminar la ruta");
      await refrescarTodo();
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
      await refrescarTodo();
      return;
    }
    if (accion === "eliminar-salida") {
      evento.stopPropagation();
      const { codigo, datos } = await llamarApi(`/api/v1/administracion/salidas/${encodeURIComponent(objetivo.dataset.id)}`, {
        method: "DELETE",
      });
      mostrarAlerta("alerta-salidas", codigo < 400 && datos.ok, datos.mensaje || "No se pudo eliminar el horario");
      await refrescarTodo();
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
      await refrescarTodo();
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
      await refrescarTodo();
      return;
    }
    if (accion === "cerrar-modal") {
      cerrarModal();
      return;
    }
    if (accion === "guardar-edicion-salida") {
      const salidaId = objetivo.dataset.id;
      const horaSalida = document.getElementById("edit-salida-hora").value.trim();
      const anden = document.getElementById("edit-salida-anden").value.trim();
      const estadoBase = document.getElementById("edit-salida-estado").value;
      const fechaHoraSalida = document.getElementById("edit-salida-fecha").value.trim() || null;
      const { codigo, datos } = await llamarApi(`/api/v1/administracion/salidas/${encodeURIComponent(salidaId)}`, {
        method: "PUT",
        body: JSON.stringify({ horaSalida, anden, estadoBase, fechaHoraSalida }),
      });
      cerrarModal();
      mostrarAlerta("alerta-salidas", codigo < 400 && datos.ok, datos.mensaje || "Error al actualizar horario");
      await refrescarTodo();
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
      await refrescarTodo();
    });

    document.getElementById("formulario-nueva-salida").addEventListener("submit", async (e) => {
      e.preventDefault();
      const horaSalida = document.getElementById("campo-nueva-hora").value.trim();
      const anden = document.getElementById("campo-nuevo-anden").value.trim();
      const estadoBase = document.getElementById("sel-nuevo-estado").value;
      const fechaHoraSalida = document.getElementById("campo-nueva-fecha").value.trim() || null;
      const { codigo, datos } = await llamarApi("/api/v1/administracion/salidas", {
        method: "POST",
        body: JSON.stringify({
          rutaId: estado.rutaSeleccionada,
          horaSalida,
          anden,
          estadoBase,
          fechaHoraSalida,
        }),
      });
      mostrarAlerta("alerta-salidas", codigo < 400 && datos.ok, datos.mensaje || "No se pudo agregar el horario");
      if (datos.ok && datos.salida) {
        document.getElementById("campo-nueva-hora").value = "";
        document.getElementById("campo-nueva-fecha").value = "";
        estado.salidaSeleccionadaId = datos.salida.id;
      }
      await refrescarTodo();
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
      await refrescarTodo();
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
      await refrescarTodo();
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
      await refrescarTodo();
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

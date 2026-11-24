const CLAVE_TOKEN_ADMIN = "stu_token_admin";

const estadoPanel = {
  tokenAdmin: sessionStorage.getItem(CLAVE_TOKEN_ADMIN) || "",
  canalWs: null,
  temporizadorReconectar: null,
  rutaSeleccionada: "CU-CU2",
  salidaSeleccionadaId: "cu-cu2-1430",
  estudiantes: [],
  rutas: [],
  salidas: [],
  boletos: [],
  codigosQrGuardados: [],
  boletoEnModal: null,
};

function escaparHtml(valor) {
  return String(valor ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function mostrarPantallaAcceso(mensajeOpcional = "") {
  estadoPanel.tokenAdmin = "";
  sessionStorage.removeItem(CLAVE_TOKEN_ADMIN);
  if (estadoPanel.canalWs) {
    estadoPanel.canalWs.close();
    estadoPanel.canalWs = null;
  }
  if (estadoPanel.temporizadorReconectar) {
    clearTimeout(estadoPanel.temporizadorReconectar);
    estadoPanel.temporizadorReconectar = null;
  }
  document.getElementById("pantalla-acceso").classList.remove("oculta");
  document.getElementById("contenido-panel").style.display = "none";
  document.getElementById("btn-cerrar-sesion").style.display = "none";
  const indicador = document.getElementById("estado-conexion");
  indicador.textContent = "● Sin sesión";
  indicador.className = "estado-conexion";
  if (mensajeOpcional) {
    mostrarAlerta("alerta-acceso", false, mensajeOpcional);
  }
}

function mostrarContenidoPanel() {
  document.getElementById("pantalla-acceso").classList.add("oculta");
  document.getElementById("contenido-panel").style.display = "grid";
  document.getElementById("btn-cerrar-sesion").style.display = "inline-flex";
}

async function llamarApi(url, opciones = {}) {
  const cabeceras = { "Content-Type": "application/json", ...(opciones.headers || {}) };
  if (estadoPanel.tokenAdmin) {
    cabeceras.Authorization = `Bearer ${estadoPanel.tokenAdmin}`;
  }
  const respuesta = await fetch(url, { ...opciones, headers: cabeceras });
  const datos = await respuesta.json().catch(() => ({}));
  if ((respuesta.status === 401 || respuesta.status === 403) && url.startsWith("/api/v1/administracion")) {
    mostrarPantallaAcceso("Tu sesión administrativa expiró o no tiene permisos. Inicia sesión nuevamente.");
  }
  return { codigo: respuesta.status, datos };
}

function mostrarAlerta(idElemento, esExito, mensaje) {
  const elemento = document.getElementById(idElemento);
  if (!elemento) return;
  elemento.className = `caja-alerta ${esExito ? "alerta-exito" : "alerta-error"}`;
  elemento.textContent = mensaje;
  elemento.style.display = "block";
}

function pintarIndicadores(ind) {
  document.getElementById("ind-estudiantes").textContent = ind.estudiantesRegistrados;
  document.getElementById("ind-pasajes-activos").textContent = `${ind.pasajesDisponiblesTotales} pasajes activos`;
  document.getElementById("ind-pagos-ok").textContent = ind.pagosConfirmados;
  document.getElementById("ind-recaudacion").textContent = `$${ind.recaudacionMxn.toFixed(2)} MXN (${ind.pagosPendientes} pend.)`;
  document.getElementById("ind-boletos-activos").textContent = ind.boletosConfirmados;
  document.getElementById("ind-boletos-usados").textContent = `${ind.boletosUtilizados} abordados`;
  document.getElementById("ind-cambios").textContent = ind.cambiosHorarioHu09;
  document.getElementById("ind-cancelaciones").textContent = ind.pasajesRecuperadosHu10;
  document.getElementById("ind-abordajes").textContent = `${ind.abordajesAprobados} / ${ind.abordajesRechazados}`;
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
  const flujo = document.getElementById("flujo-eventos");
  flujo.innerHTML = "";
  (datos.eventos || []).forEach((ev) => agregarEventoFlujo(ev, false));
}

async function cargarEstudiantes() {
  const { datos } = await llamarApi("/api/v1/administracion/estudiantes");
  if (!datos.ok) return;
  estadoPanel.estudiantes = datos.estudiantes;
  const selectores = [
    document.getElementById("sel-estudiante-reserva"),
    document.getElementById("sel-estudiante-pago"),
  ];
  selectores.forEach((selector) => {
    const valorPrevio = selector.value;
    selector.innerHTML = datos.estudiantes
      .map(
        (e) =>
          `<option value="${escaparHtml(e.matricula)}">${escaparHtml(e.nombre)} (${escaparHtml(e.matricula)}) — ${Number(e.pasajesDisponibles)} pasajes</option>`
      )
      .join("");
    if (valorPrevio && datos.estudiantes.some((e) => e.matricula === valorPrevio)) {
      selector.value = valorPrevio;
    }
  });
}

async function cargarRutasYSalidas() {
  const resRutas = await llamarApi("/api/v1/rutas");
  if (resRutas.datos.ok) {
    estadoPanel.rutas = resRutas.datos.rutas;
    const selectorRuta = document.getElementById("sel-ruta");
    if (!selectorRuta.options.length) {
      selectorRuta.innerHTML = estadoPanel.rutas
        .map(
          (r) =>
            `<option value="${escaparHtml(r.id)}">${escaparHtml(r.nombre)} (${escaparHtml(r.origen)} -> ${escaparHtml(r.destino)})</option>`
        )
        .join("");
      selectorRuta.value = estadoPanel.rutaSeleccionada;
    }
  }
  const matricula = document.getElementById("sel-estudiante-reserva")?.value || "";
  const resSalidas = await llamarApi(
    `/api/v1/salidas?ruta_id=${encodeURIComponent(estadoPanel.rutaSeleccionada)}&matricula=${encodeURIComponent(matricula)}`
  );
  if (!resSalidas.datos.ok) return;
  estadoPanel.salidas = resSalidas.datos.salidas;
  if (!estadoPanel.salidas.some((s) => s.id === estadoPanel.salidaSeleccionadaId) && estadoPanel.salidas.length) {
    estadoPanel.salidaSeleccionadaId = estadoPanel.salidas[0].id;
  }
  pintarSalidas();
  await cargarDetalleSalida();
}

function pintarSalidas() {
  const contenedor = document.getElementById("lista-salidas");
  contenedor.innerHTML = estadoPanel.salidas
    .map((s) => {
      const claseActivo = s.id === estadoPanel.salidaSeleccionadaId ? "activo" : "";
      const textoEditar = s.estadoActual === "PROXIMO" ? "Activar" : "Editar";
      const estadoClase = escaparHtml(s.estadoActual);
      const idSeguro = escaparHtml(s.id);
      return `
        <div class="elemento-salida ${claseActivo}" data-accion="seleccionar-salida" data-id="${idSeguro}">
          <div>
            <strong>${escaparHtml(s.horaSalida)}</strong> · <span class="subtexto">${escaparHtml(s.anden)}</span><br/>
            <span class="subtexto">${Number(s.totalDisponibles)} libres · ${Number(s.totalOcupados)} ocupados (de ${Number(s.capacidad)})</span>
          </div>
          <div class="acciones-salida">
            <span class="insignia ${estadoClase}">${estadoClase} (${Number(s.totalOcupados)}/${Number(s.capacidad)})</span>
            <button type="button" class="boton-neutro boton-chico" data-accion="editar-salida" data-id="${idSeguro}">${textoEditar}</button>
            <button type="button" class="boton-error boton-chico" data-accion="eliminar-salida" data-id="${idSeguro}">×</button>
          </div>
        </div>`;
    })
    .join("");
}

function mostrarInfoAsiento(numero, estado, titular) {
  const caja = document.getElementById("detalle-asiento");
  if (!caja) return;
  if (estado === "DISPONIBLE") {
    caja.textContent = `Asiento #${numero}: DISPONIBLE para reservar.`;
  } else {
    const etiqueta = estado === "MI_ASIENTO" ? "Estudiante seleccionado" : "OCUPADO";
    caja.textContent = `Asiento #${numero}: ${etiqueta}${titular ? ` · Matrícula ${titular}` : ""}`;
  }
}

async function cargarDetalleSalida() {
  if (!estadoPanel.salidaSeleccionadaId) return;
  const matricula = document.getElementById("sel-estudiante-reserva")?.value || "";
  const { datos } = await llamarApi(
    `/api/v1/salidas/${encodeURIComponent(estadoPanel.salidaSeleccionadaId)}?matricula=${encodeURIComponent(matricula)}&incluir_titulares=true`
  );
  if (!datos.ok) return;
  const s = datos.salida;
  document.getElementById("titulo-autobus").textContent =
    `${s.nombreRuta} · ${s.horaSalida} (${s.totalDisponibles} libres / ${s.totalOcupados} ocupados)`;
  const cuadricula = document.getElementById("cuadricula-autobus");
  const mapa = s.mapaAsientos || [];
  let html = "";
  const pintarAsiento = (a) => {
    const titular = escaparHtml(a.titular || "");
    const estadoClase = escaparHtml(a.estado);
    const num = Number(a.numero);
    const titulo = a.estado === "DISPONIBLE"
      ? `Asiento ${num}: Disponible`
      : `Asiento ${num}: Ocupado por matrícula ${titular || "N/D"}`;
    return `<div class="asiento ${estadoClase}" title="${titulo}" data-accion="ver-asiento" data-numero="${num}" data-estado="${estadoClase}" data-titular="${titular}">${num}</div>`;
  };
  for (let i = 0; i < mapa.length; i += 4) {
    const fila = mapa.slice(i, i + 4);
    fila.slice(0, 2).forEach((a) => { html += pintarAsiento(a); });
    html += `<div class="pasillo">|</div>`;
    fila.slice(2, 4).forEach((a) => { html += pintarAsiento(a); });
  }
  cuadricula.innerHTML = html;
}

async function cargarPagos() {
  const { datos } = await llamarApi("/api/v1/administracion/pagos");
  if (!datos.ok) return;
  const cuerpo = document.getElementById("tabla-pagos");
  cuerpo.innerHTML = datos.ordenes
    .map((o) => {
      const idSeguro = escaparHtml(o.id);
      const estadoSeguro = escaparHtml(o.estado);
      const botones = o.estado === "PENDIENTE"
        ? `<button type="button" class="boton-exito boton-chico" data-accion="conciliar-pago" data-id="${idSeguro}" data-estado="CONFIRMADO">Confirmar SPEI</button>
           <button type="button" class="boton-error boton-chico" data-accion="conciliar-pago" data-id="${idSeguro}" data-estado="RECHAZADO">Rechazar</button>`
        : `<button type="button" class="boton-neutro boton-chico" data-accion="conciliar-pago" data-id="${idSeguro}" data-estado="CONFIRMADO">Probar Duplicado</button>`;
      return `
        <tr>
          <td><strong>${escaparHtml(o.matricula)}</strong><br/><span class="subtexto">${escaparHtml(o.referenciaBancaria)}</span></td>
          <td>${Number(o.cantidadPasajes)} pasaje(s)<br/><strong>$${Number(o.montoTotal).toFixed(2)}</strong> (${escaparHtml(o.metodoPago)})</td>
          <td><span class="insignia ${estadoSeguro}">${estadoSeguro}</span></td>
          <td>${botones}</td>
        </tr>`;
    })
    .join("");
}

async function cargarBoletos() {
  const { datos } = await llamarApi("/api/v1/administracion/boletos");
  if (!datos.ok) return;
  estadoPanel.boletos = datos.boletos;
  const cuerpo = document.getElementById("tabla-boletos");
  cuerpo.innerHTML = datos.boletos
    .map((b) => {
      const idSeguro = escaparHtml(b.id);
      const estadoSeguro = escaparHtml(b.estado);
      const botonesCambio = b.estado === "CONFIRMADO"
        ? `<button type="button" class="boton-aviso boton-chico" data-accion="abrir-cambio" data-id="${idSeguro}">Cambiar horario</button>
           <button type="button" class="boton-error boton-chico" data-accion="abrir-cancelar" data-id="${idSeguro}">Cancelar boleto</button>`
        : "";
      return `
        <tr>
          <td><strong>${escaparHtml(b.matricula)}</strong><br/><span class="subtexto">${escaparHtml(b.estudiante)}</span></td>
          <td>${escaparHtml(b.nombreRuta)} · <strong>${escaparHtml(b.horaSalida)}</strong><br/><span class="subtexto">Asiento ${b.asiento ?? "—"} · QR v${Number(b.versionQr)}</span></td>
          <td><span class="insignia ${estadoSeguro}">${estadoSeguro}</span></td>
          <td style="display:flex; gap:4px; flex-wrap:wrap;">
            <button type="button" class="boton-celeste boton-chico" data-accion="ver-qr" data-id="${idSeguro}">QR</button>
            ${botonesCambio}
          </td>
        </tr>`;
    })
    .join("");
}

function verQr(boletoId) {
  const b = estadoPanel.boletos.find((x) => x.id === boletoId);
  if (!b) return;
  document.getElementById("caja-vista-qr").style.display = "flex";
  const img = document.getElementById("imagen-qr");
  img.src = b.imagenQrBase64 || "";
  img.style.display = b.imagenQrBase64 ? "block" : "none";
  document.getElementById("datos-qr").textContent = `${b.nombreRuta} ${b.horaSalida} · Asiento #${b.asiento ?? "—"} · v${b.versionQr} (${b.estado})`;
  document.getElementById("texto-codigo-qr").textContent = b.codigoQr || "";
  document.getElementById("campo-qr-abordaje").value = b.codigoQr || "";
}

function guardarCopiaQr() {
  const codigo = document.getElementById("texto-codigo-qr").textContent.trim();
  if (!codigo) return;
  if (!estadoPanel.codigosQrGuardados.includes(codigo)) estadoPanel.codigosQrGuardados.unshift(codigo);
  const cont = document.getElementById("lista-qr-guardados");
  cont.innerHTML = estadoPanel.codigosQrGuardados
    .slice(0, 4)
    .map(
      (c) => `<button type="button" class="boton-neutro boton-chico codigo-mono" data-accion="cargar-qr-guardado" data-codigo="${escaparHtml(c)}">Usar ${escaparHtml(c.slice(0, 26))}...</button>`
    )
    .join(" ");
}

function cerrarModal() {
  document.getElementById("fondo-modal").classList.remove("abierto");
}

function abrirModalEditarSalida(salidaId) {
  const s = estadoPanel.salidas.find((x) => x.id === salidaId);
  if (!s) return;
  document.getElementById("titulo-modal").textContent = `Editar horario — ${s.nombreRuta}`;
  const horaInicial = s.horaSalida === "Hora por confirmar" ? "18:00" : s.horaSalida;
  const andenInicial = s.anden === "Andén por asignar" ? "Andén 3" : s.anden;
  document.getElementById("cuerpo-modal").innerHTML = `
    <div class="fila-formulario" style="margin-bottom:0;">
      <div class="campo">
        <label>Hora de salida (ej. 18:15)</label>
        <input id="edit-salida-hora" type="text" value="${escaparHtml(horaInicial)}" />
      </div>
      <div class="campo">
        <label>Andén</label>
        <input id="edit-salida-anden" type="text" value="${escaparHtml(andenInicial)}" />
      </div>
      <div class="campo">
        <label>Estado operativo</label>
        <select id="edit-salida-estado">
          <option value="DISPONIBLE" ${s.estadoBase === "DISPONIBLE" ? "selected" : ""}>DISPONIBLE</option>
          <option value="PROXIMO" ${s.estadoBase === "PROXIMO" ? "selected" : ""}>PROXIMO</option>
          <option value="FINALIZADA" ${s.estadoBase === "FINALIZADA" ? "selected" : ""}>FINALIZADA</option>
        </select>
      </div>
      <div class="campo">
        <label>Fecha/hora exacta (opcional)</label>
        <input id="edit-salida-fecha" type="datetime-local" />
      </div>
    </div>`;
  document.getElementById("acciones-modal").innerHTML = `
    <button type="button" class="boton-neutro" data-accion="cerrar-modal">Cancelar</button>
    <button type="button" class="boton-primario" data-accion="guardar-edicion-salida" data-id="${escaparHtml(s.id)}">Guardar cambios</button>`;
  document.getElementById("fondo-modal").classList.add("abierto");
}

async function abrirModalCambio(boletoId) {
  estadoPanel.boletoEnModal = boletoId;
  const { datos } = await llamarApi(`/api/v1/administracion/boletos/${encodeURIComponent(boletoId)}/opciones-cambio`);
  document.getElementById("titulo-modal").textContent = "Cambiar horario de salida";
  const cuerpo = document.getElementById("cuerpo-modal");
  if (!datos.elegible) {
    cuerpo.innerHTML = `<div class="caja-alerta alerta-error">${escaparHtml(datos.motivo)}</div>`;
    document.getElementById("acciones-modal").innerHTML = `<button type="button" class="boton-neutro" data-accion="cerrar-modal">Cerrar</button>`;
  } else if (!datos.salidasAlternativas.length) {
    cuerpo.innerHTML = `<div class="caja-alerta alerta-info">No hay salidas alternativas con cupo disponible en este momento.</div>`;
    document.getElementById("acciones-modal").innerHTML = `<button type="button" class="boton-neutro" data-accion="cerrar-modal">Cerrar</button>`;
  } else {
    cuerpo.innerHTML = `
      <p class="subtexto">El asiento actual se liberará y el código QR anterior quedará invalidado al instante (sin doble cobro).</p>
      <div class="campo">
        <label>Nueva salida disponible</label>
        <select id="sel-nueva-salida">
          ${datos.salidasAlternativas.map((s) => `<option value="${escaparHtml(s.id)}">${escaparHtml(s.nombreRuta)} · ${escaparHtml(s.horaSalida)} (${escaparHtml(s.anden)}) — ${Number(s.totalDisponibles)} libres</option>`).join("")}
        </select>
      </div>`;
    document.getElementById("acciones-modal").innerHTML = `
      <button type="button" class="boton-neutro" data-accion="cerrar-modal">Cancelar</button>
      <button type="button" class="boton-aviso" data-accion="confirmar-cambio">Confirmar cambio de horario</button>`;
  }
  document.getElementById("fondo-modal").classList.add("abierto");
}

async function abrirModalCancelar(boletoId) {
  estadoPanel.boletoEnModal = boletoId;
  const { datos } = await llamarApi(`/api/v1/administracion/boletos/${encodeURIComponent(boletoId)}/previsualizar-cancelacion`);
  document.getElementById("titulo-modal").textContent = "Cancelar boleto y recuperar pasaje";
  const cuerpo = document.getElementById("cuerpo-modal");
  const lista = (datos.consecuencias || []).map((c) => `<li>${escaparHtml(c)}</li>`).join("");
  cuerpo.innerHTML = `
    <div class="caja-alerta ${datos.elegible ? "alerta-info" : "alerta-error"}">
      <strong>${escaparHtml(datos.motivo)}</strong>
      <ul style="margin:6px 0 0 18px; padding:0;">${lista}</ul>
    </div>`;
  document.getElementById("acciones-modal").innerHTML = datos.elegible
    ? `<button type="button" class="boton-neutro" data-accion="cerrar-modal">Volver</button>
       <button type="button" class="boton-error" data-accion="confirmar-cancelacion">Confirmar cancelación (+1 pasaje)</button>`
    : `<button type="button" class="boton-neutro" data-accion="cerrar-modal">Cerrar</button>`;
  document.getElementById("fondo-modal").classList.add("abierto");
}

async function refrescarTodo() {
  if (!estadoPanel.tokenAdmin) return;
  await Promise.all([cargarMetricas(), cargarEstudiantes(), cargarRutasYSalidas(), cargarPagos(), cargarBoletos()]);
}

function conectarTiempoReal() {
  if (!estadoPanel.tokenAdmin) return;
  const protocolo = location.protocol === "https:" ? "wss:" : "ws:";
  const canal = new WebSocket(`${protocolo}//${location.host}/ws/eventos?token=${encodeURIComponent(estadoPanel.tokenAdmin)}`);
  estadoPanel.canalWs = canal;
  const indicador = document.getElementById("estado-conexion");
  canal.onopen = () => {
    indicador.textContent = "● Conectado en Tiempo Real";
    indicador.className = "estado-conexion en-linea";
  };
  canal.onmessage = async (evento) => {
    const mensaje = JSON.parse(evento.data);
    if (mensaje.tipo && mensaje.tipo !== "LATIDO" && mensaje.tipo !== "CONEXION_ESTABLECIDA") {
      agregarEventoFlujo(mensaje, true);
      await refrescarTodo();
    }
  };
  canal.onclose = () => {
    if (!estadoPanel.tokenAdmin) return;
    indicador.textContent = "● Reconectando...";
    indicador.className = "estado-conexion desconectado";
    estadoPanel.temporizadorReconectar = setTimeout(conectarTiempoReal, 2500);
  };
}

document.addEventListener("click", async (evento) => {
  const objetivo = evento.target.closest("[data-accion]");
  if (!objetivo) return;
  const accion = objetivo.dataset.accion;

  if (accion === "editar-salida") {
    evento.stopPropagation();
    abrirModalEditarSalida(objetivo.dataset.id);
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
    estadoPanel.salidaSeleccionadaId = objetivo.dataset.id;
    pintarSalidas();
    await cargarDetalleSalida();
    return;
  }
  if (accion === "ver-asiento") {
    mostrarInfoAsiento(Number(objetivo.dataset.numero), objetivo.dataset.estado, objetivo.dataset.titular);
    return;
  }
  if (accion === "conciliar-pago") {
    const { codigo, datos } = await llamarApi("/api/v1/administracion/simular/conciliar-pago", {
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
  if (accion === "abrir-cambio") {
    await abrirModalCambio(objetivo.dataset.id);
    return;
  }
  if (accion === "abrir-cancelar") {
    await abrirModalCancelar(objetivo.dataset.id);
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
    return;
  }
  if (accion === "confirmar-cambio") {
    const nuevaSalidaId = document.getElementById("sel-nueva-salida").value;
    const { codigo, datos } = await llamarApi(`/api/v1/administracion/boletos/${encodeURIComponent(estadoPanel.boletoEnModal)}/cambiar`, {
      method: "POST",
      body: JSON.stringify({ nuevaSalidaId }),
    });
    cerrarModal();
    mostrarAlerta("alerta-boletos", codigo < 400 && datos.ok, datos.mensaje || "Error al cambiar salida");
    await refrescarTodo();
    if (datos.boleto) verQr(datos.boleto.id);
    return;
  }
  if (accion === "confirmar-cancelacion") {
    const { codigo, datos } = await llamarApi(`/api/v1/administracion/boletos/${encodeURIComponent(estadoPanel.boletoEnModal)}/cancelar`, {
      method: "POST",
      body: JSON.stringify({ motivo: "Cancelación desde el Panel Operativo STU" }),
    });
    cerrarModal();
    mostrarAlerta("alerta-boletos", codigo < 400 && datos.ok, datos.mensaje || "Error al cancelar");
    await refrescarTodo();
  }
});

document.addEventListener("DOMContentLoaded", async () => {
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
    estadoPanel.tokenAdmin = datos.token;
    sessionStorage.setItem(CLAVE_TOKEN_ADMIN, datos.token);
    document.getElementById("acceso-contrasena").value = "";
    document.getElementById("alerta-acceso").style.display = "none";
    mostrarContenidoPanel();
    await refrescarTodo();
    conectarTiempoReal();
  });

  document.getElementById("btn-cerrar-sesion").addEventListener("click", () => {
    mostrarPantallaAcceso();
  });

  document.getElementById("btn-guardar-qr").addEventListener("click", guardarCopiaQr);

  document.getElementById("sel-ruta").addEventListener("change", async (e) => {
    estadoPanel.rutaSeleccionada = e.target.value;
    await cargarRutasYSalidas();
  });
  document.getElementById("sel-estudiante-reserva").addEventListener("change", cargarRutasYSalidas);

  document.getElementById("btn-reservar").addEventListener("click", async () => {
    const matricula = document.getElementById("sel-estudiante-reserva").value;
    const { codigo, datos } = await llamarApi("/api/v1/administracion/simular/reserva", {
      method: "POST",
      body: JSON.stringify({ matricula, salidaId: estadoPanel.salidaSeleccionadaId }),
    });
    mostrarAlerta("alerta-boletos", codigo < 400 && datos.ok, datos.mensaje || "No se pudo reservar");
    await refrescarTodo();
    if (datos.boleto) verQr(datos.boleto.id);
  });

  document.getElementById("btn-crear-pago").addEventListener("click", async () => {
    const matricula = document.getElementById("sel-estudiante-pago").value;
    const cantidadPasajes = parseInt(document.getElementById("campo-cantidad-pago").value || "1", 10);
    const metodoPago = document.getElementById("sel-metodo-pago").value;
    const { codigo, datos } = await llamarApi("/api/v1/administracion/simular/orden-pago", {
      method: "POST",
      body: JSON.stringify({ matricula, cantidadPasajes, metodoPago, confirmarInmediato: false }),
    });
    mostrarAlerta("alerta-pagos", codigo < 400 && datos.ok, datos.mensaje || "No se pudo generar la orden");
    await refrescarTodo();
  });

  document.getElementById("btn-validar-qr").addEventListener("click", async () => {
    const codigoQr = document.getElementById("campo-qr-abordaje").value.trim();
    const { codigo, datos } = await llamarApi("/api/v1/administracion/simular/abordaje", {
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

  document.getElementById("formulario-nueva-salida").addEventListener("submit", async (e) => {
    e.preventDefault();
    const horaSalida = document.getElementById("campo-nueva-hora").value.trim();
    const anden = document.getElementById("campo-nuevo-anden").value.trim();
    const estadoBase = document.getElementById("sel-nuevo-estado").value;
    const fechaHoraSalida = document.getElementById("campo-nueva-fecha").value.trim() || null;
    const { codigo, datos } = await llamarApi("/api/v1/administracion/salidas", {
      method: "POST",
      body: JSON.stringify({
        rutaId: estadoPanel.rutaSeleccionada,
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
      estadoPanel.salidaSeleccionadaId = datos.salida.id;
    }
    await refrescarTodo();
  });

  document.getElementById("btn-reiniciar-demo").addEventListener("click", async () => {
    const { codigo, datos } = await llamarApi("/api/v1/administracion/demo/reiniciar", { method: "POST" });
    estadoPanel.codigosQrGuardados = [];
    document.getElementById("lista-qr-guardados").innerHTML = "";
    document.getElementById("caja-vista-qr").style.display = "none";
    document.getElementById("campo-qr-abordaje").value = "";
    ["alerta-pagos", "alerta-abordaje", "alerta-politicas", "alerta-salidas"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.style.display = "none";
    });
    mostrarAlerta("alerta-boletos", codigo < 400 && datos.ok, datos.mensaje || "No se pudo reiniciar");
    await refrescarTodo();
  });

  if (estadoPanel.tokenAdmin) {
    const { codigo, datos } = await llamarApi("/api/v1/administracion/metricas");
    if (codigo === 200 && datos.ok) {
      mostrarContenidoPanel();
      await refrescarTodo();
      conectarTiempoReal();
      return;
    }
  }
  mostrarPantallaAcceso();
});

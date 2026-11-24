const estadoPanel = {
  rutaSeleccionada: "CU-CU2",
  salidaSeleccionadaId: "cu-cu2-1430",
  estudiantes: [],
  rutas: [],
  salidas: [],
  boletos: [],
  codigosQrGuardados: [],
  boletoEnModal: null,
};

async function llamarApi(url, opciones = {}) {
  const respuesta = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(opciones.headers || {}) },
    ...opciones,
  });
  const datos = await respuesta.json().catch(() => ({}));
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
  fila.className = `fila-evento ${evento.tipo || ""}`;
  const hora = evento.fechaHora ? new Date(evento.fechaHora).toLocaleTimeString() : "";
  fila.innerHTML = `
    <div class="meta-evento">
      <strong>${evento.tipo}</strong>
      <span>${evento.matricula ? `Matrícula ${evento.matricula} · ` : ""}${hora}</span>
    </div>
    <div>${evento.mensaje || ""}</div>
  `;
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
      .map((e) => `<option value="${e.matricula}">${e.nombre} (${e.matricula}) — ${e.pasajesDisponibles} pasajes</option>`)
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
        .map((r) => `<option value="${r.id}">${r.nombre} (${r.origen} -> ${r.destino})</option>`)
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
      return `
        <div class="elemento-salida ${claseActivo}" onclick="seleccionarSalida('${s.id}')">
          <div>
            <strong>${s.horaSalida}</strong> · <span class="subtexto">${s.anden}</span><br/>
            <span class="subtexto">${s.totalDisponibles} libres · ${s.totalOcupados} ocupados (de ${s.capacidad})</span>
          </div>
          <div class="acciones-salida">
            <span class="insignia ${s.estadoActual}">${s.estadoActual} (${s.totalOcupados}/${s.capacidad})</span>
            <button class="boton-neutro boton-chico" onclick="event.stopPropagation(); abrirModalEditarSalida('${s.id}')">${textoEditar}</button>
            <button class="boton-error boton-chico" onclick="event.stopPropagation(); eliminarSalida('${s.id}')">×</button>
          </div>
        </div>`;
    })
    .join("");
}

window.seleccionarSalida = async function (salidaId) {
  estadoPanel.salidaSeleccionadaId = salidaId;
  pintarSalidas();
  await cargarDetalleSalida();
};

window.mostrarInfoAsiento = function (numero, estado, titular) {
  const caja = document.getElementById("detalle-asiento");
  if (!caja) return;
  if (estado === "DISPONIBLE") {
    caja.textContent = `Asiento #${numero}: DISPONIBLE para reservar.`;
  } else {
    const etiqueta = estado === "MI_ASIENTO" ? "Estudiante seleccionado" : "OCUPADO";
    caja.textContent = `Asiento #${numero}: ${etiqueta}${titular ? ` · Matrícula ${titular}` : ""}`;
  }
};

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
    const titular = a.titular || "";
    const titulo = a.estado === "DISPONIBLE"
      ? `Asiento ${a.numero}: Disponible`
      : `Asiento ${a.numero}: Ocupado por matrícula ${titular || "N/D"}`;
    return `<div class="asiento ${a.estado}" title="${titulo}" onclick="mostrarInfoAsiento(${a.numero}, '${a.estado}', '${titular}')">${a.numero}</div>`;
  };
  for (let i = 0; i < mapa.length; i += 4) {
    const fila = mapa.slice(i, i + 4);
    fila.slice(0, 2).forEach((a) => { html += pintarAsiento(a); });
    html += `<div class="pasillo">|</div>`;
    fila.slice(2, 4).forEach((a) => { html += pintarAsiento(a); });
  }
  cuadricula.innerHTML = html;
}

window.abrirModalEditarSalida = function (salidaId) {
  const s = estadoPanel.salidas.find((x) => x.id === salidaId);
  if (!s) return;
  document.getElementById("titulo-modal").textContent = `Editar horario — ${s.nombreRuta}`;
  document.getElementById("cuerpo-modal").innerHTML = `
    <div class="fila-formulario" style="margin-bottom:0;">
      <div class="campo">
        <label>Hora de salida (ej. 18:15)</label>
        <input id="edit-salida-hora" type="text" value="${s.horaSalida === "Hora por confirmar" ? "18:00" : s.horaSalida}" />
      </div>
      <div class="campo">
        <label>Andén</label>
        <input id="edit-salida-anden" type="text" value="${s.anden === "Andén por asignar" ? "Andén 3" : s.anden}" />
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
    <button class="boton-neutro" onclick="cerrarModal()">Cancelar</button>
    <button class="boton-primario" onclick="guardarEdicionSalida('${s.id}')">Guardar cambios</button>`;
  document.getElementById("fondo-modal").classList.add("abierto");
};

window.guardarEdicionSalida = async function (salidaId) {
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
};

window.eliminarSalida = async function (salidaId) {
  const { codigo, datos } = await llamarApi(`/api/v1/administracion/salidas/${encodeURIComponent(salidaId)}`, {
    method: "DELETE",
  });
  mostrarAlerta("alerta-salidas", codigo < 400 && datos.ok, datos.mensaje || "No se pudo eliminar el horario");
  await refrescarTodo();
};

async function cargarPagos() {
  const { datos } = await llamarApi("/api/v1/administracion/pagos");
  if (!datos.ok) return;
  const cuerpo = document.getElementById("tabla-pagos");
  cuerpo.innerHTML = datos.ordenes
    .map(
      (o) => `
      <tr>
        <td><strong>${o.matricula}</strong><br/><span class="subtexto">${o.referenciaBancaria}</span></td>
        <td>${o.cantidadPasajes} pasaje(s)<br/><strong>$${o.montoTotal.toFixed(2)}</strong> (${o.metodoPago})</td>
        <td><span class="insignia ${o.estado}">${o.estado}</span></td>
        <td>
          ${
            o.estado === "PENDIENTE"
              ? `<button class="boton-exito boton-chico" onclick="conciliarPago('${o.id}','CONFIRMADO')">Confirmar SPEI</button>
                 <button class="boton-error boton-chico" onclick="conciliarPago('${o.id}','RECHAZADO')">Rechazar</button>`
              : `<button class="boton-neutro boton-chico" onclick="conciliarPago('${o.id}','CONFIRMADO')">Probar Duplicado</button>`
          }
        </td>
      </tr>`
    )
    .join("");
}

async function cargarBoletos() {
  const { datos } = await llamarApi("/api/v1/administracion/boletos");
  if (!datos.ok) return;
  estadoPanel.boletos = datos.boletos;
  const cuerpo = document.getElementById("tabla-boletos");
  cuerpo.innerHTML = datos.boletos
    .map(
      (b) => `
      <tr>
        <td><strong>${b.matricula}</strong><br/><span class="subtexto">${b.estudiante}</span></td>
        <td>${b.nombreRuta} · <strong>${b.horaSalida}</strong><br/><span class="subtexto">Asiento ${b.asiento ?? "—"} · QR v${b.versionQr}</span></td>
        <td><span class="insignia ${b.estado}">${b.estado}</span></td>
        <td style="display:flex; gap:4px; flex-wrap:wrap;">
          <button class="boton-celeste boton-chico" onclick="verQr('${b.id}')">QR</button>
          ${
            b.estado === "CONFIRMADO"
              ? `<button class="boton-aviso boton-chico" onclick="abrirModalCambio('${b.id}')">Cambiar horario</button>
                 <button class="boton-error boton-chico" onclick="abrirModalCancelar('${b.id}')">Cancelar boleto</button>`
              : ""
          }
        </td>
      </tr>`
    )
    .join("");
}

window.verQr = function (boletoId) {
  const b = estadoPanel.boletos.find((x) => x.id === boletoId);
  if (!b) return;
  document.getElementById("caja-vista-qr").style.display = "flex";
  const img = document.getElementById("imagen-qr");
  img.src = b.imagenQrBase64 || "";
  img.style.display = b.imagenQrBase64 ? "block" : "none";
  document.getElementById("datos-qr").textContent = `${b.nombreRuta} ${b.horaSalida} · Asiento #${b.asiento ?? "—"} · v${b.versionQr} (${b.estado})`;
  document.getElementById("texto-codigo-qr").textContent = b.codigoQr;
  document.getElementById("campo-qr-abordaje").value = b.codigoQr;
};

window.guardarCopiaQr = function () {
  const codigo = document.getElementById("texto-codigo-qr").textContent.trim();
  if (!codigo) return;
  if (!estadoPanel.codigosQrGuardados.includes(codigo)) estadoPanel.codigosQrGuardados.unshift(codigo);
  const cont = document.getElementById("lista-qr-guardados");
  cont.innerHTML = estadoPanel.codigosQrGuardados
    .slice(0, 4)
    .map(
      (c) => `<button class="boton-neutro boton-chico codigo-mono" onclick="document.getElementById('campo-qr-abordaje').value='${c}'">Usar ${c.slice(0, 26)}...</button>`
    )
    .join(" ");
};

window.conciliarPago = async function (ordenId, nuevoEstado) {
  const { codigo, datos } = await llamarApi("/api/v1/administracion/simular/conciliar-pago", {
    method: "POST",
    body: JSON.stringify({ ordenId, estado: nuevoEstado }),
  });
  mostrarAlerta("alerta-pagos", codigo < 400 && datos.ok, datos.mensaje || "Error en conciliación");
  await refrescarTodo();
};

window.abrirModalCambio = async function (boletoId) {
  estadoPanel.boletoEnModal = boletoId;
  const { datos } = await llamarApi(`/api/v1/administracion/boletos/${boletoId}/opciones-cambio`);
  document.getElementById("titulo-modal").textContent = "Cambiar horario de salida";
  const cuerpo = document.getElementById("cuerpo-modal");
  if (!datos.elegible) {
    cuerpo.innerHTML = `<div class="caja-alerta alerta-error">${datos.motivo}</div>`;
    document.getElementById("acciones-modal").innerHTML = `<button class="boton-neutro" onclick="cerrarModal()">Cerrar</button>`;
  } else if (!datos.salidasAlternativas.length) {
    cuerpo.innerHTML = `<div class="caja-alerta alerta-info">No hay salidas alternativas con cupo disponible en este momento.</div>`;
    document.getElementById("acciones-modal").innerHTML = `<button class="boton-neutro" onclick="cerrarModal()">Cerrar</button>`;
  } else {
    cuerpo.innerHTML = `
      <p class="subtexto">El asiento actual se liberará y el código QR anterior quedará invalidado al instante (sin doble cobro).</p>
      <div class="campo">
        <label>Nueva salida disponible</label>
        <select id="sel-nueva-salida">
          ${datos.salidasAlternativas.map((s) => `<option value="${s.id}">${s.nombreRuta} · ${s.horaSalida} (${s.anden}) — ${s.totalDisponibles} libres</option>`).join("")}
        </select>
      </div>`;
    document.getElementById("acciones-modal").innerHTML = `
      <button class="boton-neutro" onclick="cerrarModal()">Cancelar</button>
      <button class="boton-aviso" onclick="confirmarCambio()">Confirmar cambio de horario</button>`;
  }
  document.getElementById("fondo-modal").classList.add("abierto");
};

window.confirmarCambio = async function () {
  const nuevaSalidaId = document.getElementById("sel-nueva-salida").value;
  const { codigo, datos } = await llamarApi(`/api/v1/administracion/boletos/${estadoPanel.boletoEnModal}/cambiar`, {
    method: "POST",
    body: JSON.stringify({ nuevaSalidaId }),
  });
  cerrarModal();
  mostrarAlerta("alerta-boletos", codigo < 400 && datos.ok, datos.mensaje || "Error al cambiar salida");
  await refrescarTodo();
  if (datos.boleto) verQr(datos.boleto.id);
};

window.abrirModalCancelar = async function (boletoId) {
  estadoPanel.boletoEnModal = boletoId;
  const { datos } = await llamarApi(`/api/v1/administracion/boletos/${boletoId}/previsualizar-cancelacion`);
  document.getElementById("titulo-modal").textContent = "Cancelar boleto y recuperar pasaje";
  const cuerpo = document.getElementById("cuerpo-modal");
  const lista = (datos.consecuencias || []).map((c) => `<li>${c}</li>`).join("");
  cuerpo.innerHTML = `
    <div class="caja-alerta ${datos.elegible ? "alerta-info" : "alerta-error"}">
      <strong>${datos.motivo}</strong>
      <ul style="margin:6px 0 0 18px; padding:0;">${lista}</ul>
    </div>`;
  document.getElementById("acciones-modal").innerHTML = datos.elegible
    ? `<button class="boton-neutro" onclick="cerrarModal()">Volver</button>
       <button class="boton-error" onclick="confirmarCancelacion()">Confirmar cancelación (+1 pasaje)</button>`
    : `<button class="boton-neutro" onclick="cerrarModal()">Cerrar</button>`;
  document.getElementById("fondo-modal").classList.add("abierto");
};

window.confirmarCancelacion = async function () {
  const { codigo, datos } = await llamarApi(`/api/v1/administracion/boletos/${estadoPanel.boletoEnModal}/cancelar`, {
    method: "POST",
    body: JSON.stringify({ motivo: "Cancelación desde el Panel Operativo STU" }),
  });
  cerrarModal();
  mostrarAlerta("alerta-boletos", codigo < 400 && datos.ok, datos.mensaje || "Error al cancelar");
  await refrescarTodo();
};

window.cerrarModal = function () {
  document.getElementById("fondo-modal").classList.remove("abierto");
};

async function refrescarTodo() {
  await Promise.all([cargarMetricas(), cargarEstudiantes(), cargarRutasYSalidas(), cargarPagos(), cargarBoletos()]);
}

function conectarTiempoReal() {
  const protocolo = location.protocol === "https:" ? "wss:" : "ws:";
  const canal = new WebSocket(`${protocolo}//${location.host}/ws/eventos`);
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
    indicador.textContent = "● Reconectando...";
    indicador.className = "estado-conexion desconectado";
    setTimeout(conectarTiempoReal, 2500);
  };
}

document.addEventListener("DOMContentLoaded", async () => {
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

  await refrescarTodo();
  conectarTiempoReal();
});

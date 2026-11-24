const estado = {
  rutaSeleccionada: "CU-CU2",
  salidaSeleccionadaId: "cu-cu2-1430",
  estudiantes: [],
  rutas: [],
  salidas: [],
  boletos: [],
  qrGuardados: [],
  boletoEnModal: null,
};

async function api(url, opts = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  const data = await res.json().catch(() => ({}));
  return { status: res.status, data };
}

function mostrarAlerta(idEl, ok, msg) {
  const el = document.getElementById(idEl);
  if (!el) return;
  el.className = `alert-box ${ok ? "alert-ok" : "alert-err"}`;
  el.textContent = msg;
  el.style.display = "block";
}

function renderKpis(kpis) {
  document.getElementById("kpi-estudiantes").textContent = kpis.estudiantesRegistrados;
  document.getElementById("kpi-pasajes-circ").textContent = `${kpis.pasajesDisponiblesTotales} pasajes activos`;
  document.getElementById("kpi-pagos-ok").textContent = kpis.pagosConfirmados;
  document.getElementById("kpi-recaudacion").textContent = `$${kpis.recaudacionMxn.toFixed(2)} MXN (${kpis.pagosPendientes} pend.)`;
  document.getElementById("kpi-boletos-activos").textContent = kpis.boletosConfirmados;
  document.getElementById("kpi-boletos-usados").textContent = `${kpis.boletosUtilizados} abordados`;
  document.getElementById("kpi-cambios").textContent = kpis.cambiosHorarioHu09;
  document.getElementById("kpi-cancelaciones").textContent = kpis.pasajesRecuperadosHu10;
  document.getElementById("kpi-abordajes").textContent = `${kpis.abordajesAprobados} / ${kpis.abordajesRechazados}`;
}

function renderPoliticas(p) {
  document.getElementById("pol-precio").value = p.precio_pasaje;
  document.getElementById("pol-max-recarga").value = p.max_pasajes_recarga;
  document.getElementById("pol-min-cambio").value = p.min_minutos_cambio;
  document.getElementById("pol-min-cancel").value = p.min_minutos_cancelacion;
  document.getElementById("pol-max-cambios").value = p.max_cambios_por_boleto;
  document.getElementById("pol-misma-ruta").checked = Boolean(p.cambio_misma_ruta_obligatorio);
  document.getElementById("pol-spei").checked = Boolean(p.habilitar_spei);
  document.getElementById("pol-codi").checked = Boolean(p.habilitar_codi);
}

function agregarEventoFeed(ev, alInicio = true) {
  const feed = document.getElementById("event-feed");
  if (!feed || !ev || ev.tipo === "HEARTBEAT" || ev.tipo === "CONEXION_ESTABLECIDA") return;
  const row = document.createElement("div");
  row.className = `event-row ${ev.tipo || ""}`;
  const hora = ev.timestamp ? new Date(ev.timestamp).toLocaleTimeString() : "";
  row.innerHTML = `
    <div class="event-meta">
      <strong>${ev.tipo}</strong>
      <span>${ev.matricula ? `Matrícula ${ev.matricula} · ` : ""}${hora}</span>
    </div>
    <div>${ev.mensaje || ""}</div>
  `;
  if (alInicio) feed.prepend(row);
  else feed.appendChild(row);
  while (feed.children.length > 40) feed.removeChild(feed.lastChild);
}

async function cargarMetricas() {
  const { data } = await api("/api/v1/admin/metricas");
  if (!data.ok) return;
  renderKpis(data.kpis);
  renderPoliticas(data.politicas);
  const feed = document.getElementById("event-feed");
  feed.innerHTML = "";
  (data.eventos || []).forEach((ev) => agregarEventoFeed(ev, false));
}

async function cargarEstudiantes() {
  const { data } = await api("/api/v1/admin/estudiantes");
  if (!data.ok) return;
  estado.estudiantes = data.estudiantes;
  const sels = [document.getElementById("sel-estudiante-reserva"), document.getElementById("sel-estudiante-pago")];
  sels.forEach((sel) => {
    const prev = sel.value;
    sel.innerHTML = data.estudiantes
      .map((e) => `<option value="${e.matricula}">${e.nombre} (${e.matricula}) — ${e.pasajesDisponibles} pasajes</option>`)
      .join("");
    if (prev && data.estudiantes.some((e) => e.matricula === prev)) sel.value = prev;
  });
}

async function cargarRutasYSalidas() {
  const rRes = await api("/api/v1/rutas");
  if (rRes.data.ok) {
    estado.rutas = rRes.data.rutas;
    const selRuta = document.getElementById("sel-ruta");
    if (!selRuta.options.length) {
      selRuta.innerHTML = estado.rutas
        .map((r) => `<option value="${r.id}">${r.nombre} (${r.origen} -> ${r.destino})</option>`)
        .join("");
      selRuta.value = estado.rutaSeleccionada;
    }
  }
  const mat = document.getElementById("sel-estudiante-reserva")?.value || "";
  const sRes = await api(`/api/v1/salidas?ruta_id=${encodeURIComponent(estado.rutaSeleccionada)}&matricula=${encodeURIComponent(mat)}`);
  if (!sRes.data.ok) return;
  estado.salidas = sRes.data.salidas;
  if (!estado.salidas.some((s) => s.id === estado.salidaSeleccionadaId) && estado.salidas.length) {
    estado.salidaSeleccionadaId = estado.salidas[0].id;
  }
  renderSalidas();
  await cargarDetalleSalida();
}

function renderSalidas() {
  const cont = document.getElementById("salidas-list");
  cont.innerHTML = estado.salidas
    .map((s) => {
      const activo = s.id === estado.salidaSeleccionadaId ? "active" : "";
      return `
        <div class="salida-item ${activo}" onclick="seleccionarSalida('${s.id}')">
          <div>
            <strong>${s.horaSalida}</strong> · <span class="kpi-sub">${s.anden}</span><br/>
            <span class="kpi-sub">${s.totalDisponibles} de ${s.capacidad} disponibles</span>
          </div>
          <span class="badge ${s.estadoActual}">${s.estadoActual} (${s.totalOcupados}/${s.capacidad})</span>
        </div>`;
    })
    .join("");
}

window.seleccionarSalida = async function (salidaId) {
  estado.salidaSeleccionadaId = salidaId;
  renderSalidas();
  await cargarDetalleSalida();
};

async function cargarDetalleSalida() {
  if (!estado.salidaSeleccionadaId) return;
  const mat = document.getElementById("sel-estudiante-reserva")?.value || "";
  const { data } = await api(
    `/api/v1/salidas/${encodeURIComponent(estado.salidaSeleccionadaId)}?matricula=${encodeURIComponent(mat)}`
  );
  if (!data.ok) return;
  const s = data.salida;
  document.getElementById("bus-titulo").textContent = `${s.nombreRuta} · ${s.horaSalida} (${s.totalOcupados}/${s.capacidad})`;
  const grid = document.getElementById("bus-grid");
  const mapa = s.mapaAsientos || [];
  let html = "";
  for (let i = 0; i < mapa.length; i += 4) {
    const fila = mapa.slice(i, i + 4);
    fila.slice(0, 2).forEach((a) => {
      html += `<div class="seat ${a.estado}" title="Asiento ${a.numero}: ${a.estado}">${a.numero}</div>`;
    });
    html += `<div class="aisle">|</div>`;
    fila.slice(2, 4).forEach((a) => {
      html += `<div class="seat ${a.estado}" title="Asiento ${a.numero}: ${a.estado}">${a.numero}</div>`;
    });
  }
  grid.innerHTML = html;
}

async function cargarPagos() {
  const { data } = await api("/api/v1/admin/pagos");
  if (!data.ok) return;
  const tbody = document.getElementById("tabla-pagos");
  tbody.innerHTML = data.ordenes
    .map(
      (o) => `
      <tr>
        <td><strong>${o.matricula}</strong><br/><span class="kpi-sub">${o.referenciaBancaria}</span></td>
        <td>${o.cantidadPasajes} pasaje(s)<br/><strong>$${o.montoTotal.toFixed(2)}</strong> (${o.metodoPago})</td>
        <td><span class="badge ${o.estado}">${o.estado}</span></td>
        <td>
          ${
            o.estado === "PENDIENTE"
              ? `<button class="btn-ok btn-sm" onclick="conciliarPago('${o.id}','CONFIRMADO')">Confirmar SPEI</button>
                 <button class="btn-err btn-sm" onclick="conciliarPago('${o.id}','RECHAZADO')">Rechazar</button>`
              : `<button class="btn-ghost btn-sm" onclick="conciliarPago('${o.id}','CONFIRMADO')">Probar Duplicado</button>`
          }
        </td>
      </tr>`
    )
    .join("");
}

async function cargarBoletos() {
  const { data } = await api("/api/v1/admin/boletos");
  if (!data.ok) return;
  estado.boletos = data.boletos;
  const tbody = document.getElementById("tabla-boletos");
  tbody.innerHTML = data.boletos
    .map(
      (b) => `
      <tr>
        <td><strong>${b.matricula}</strong><br/><span class="kpi-sub">${b.estudiante}</span></td>
        <td>${b.nombreRuta} · <strong>${b.horaSalida}</strong><br/><span class="kpi-sub">Asiento ${b.asiento ?? "—"} · QR v${b.qrVersion}</span></td>
        <td><span class="badge ${b.estado}">${b.estado}</span></td>
        <td style="display:flex; gap:4px; flex-wrap:wrap;">
          <button class="btn-cyan btn-sm" onclick="verQr('${b.id}')">QR</button>
          ${
            b.estado === "CONFIRMADO"
              ? `<button class="btn-warn btn-sm" onclick="abrirModalCambio('${b.id}')">Cambiar (HU-09)</button>
                 <button class="btn-err btn-sm" onclick="abrirModalCancelar('${b.id}')">Cancelar (HU-10)</button>`
              : ""
          }
        </td>
      </tr>`
    )
    .join("");
}

window.verQr = function (boletoId) {
  const b = estado.boletos.find((x) => x.id === boletoId);
  if (!b) return;
  document.getElementById("qr-preview-box").style.display = "flex";
  document.getElementById("qr-img").src = b.qrImagenBase64 || "";
  document.getElementById("qr-img").style.display = b.qrImagenBase64 ? "block" : "none";
  document.getElementById("qr-meta").textContent = `${b.nombreRuta} ${b.horaSalida} · Asiento #${b.asiento ?? "—"} · v${b.qrVersion} (${b.estado})`;
  document.getElementById("qr-token-text").textContent = b.qrToken;
  document.getElementById("inp-qr-abordaje").value = b.qrToken;
};

window.guardarCopiaQr = function () {
  const token = document.getElementById("qr-token-text").textContent.trim();
  if (!token) return;
  if (!estado.qrGuardados.includes(token)) estado.qrGuardados.unshift(token);
  const cont = document.getElementById("qr-guardados");
  cont.innerHTML = estado.qrGuardados
    .slice(0, 4)
    .map(
      (t) => `<button class="btn-ghost btn-sm mono" onclick="document.getElementById('inp-qr-abordaje').value='${t}'">Usar ${t.slice(0, 26)}...</button>`
    )
    .join(" ");
};

window.conciliarPago = async function (ordenId, nuevoEstado) {
  const { status, data } = await api("/api/v1/admin/simular/conciliar-pago", {
    method: "POST",
    body: JSON.stringify({ ordenId, estado: nuevoEstado }),
  });
  mostrarAlerta("alerta-pagos", status < 400 && data.ok, data.mensaje || "Error en conciliación");
  await refrescarTodo();
};

window.abrirModalCambio = async function (boletoId) {
  estado.boletoEnModal = boletoId;
  const { data } = await api(`/api/v1/admin/boletos/${boletoId}/opciones-cambio`);
  document.getElementById("modal-titulo").textContent = "Cambiar horario / salida (HU-09)";
  const cuerpo = document.getElementById("modal-cuerpo");
  if (!data.elegible) {
    cuerpo.innerHTML = `<div class="alert-box alert-err">${data.motivo}</div>`;
    document.getElementById("modal-acciones").innerHTML = `<button class="btn-ghost" onclick="cerrarModal()">Cerrar</button>`;
  } else if (!data.salidasAlternativas.length) {
    cuerpo.innerHTML = `<div class="alert-box alert-info">No hay salidas alternativas con cupo disponible en este momento.</div>`;
    document.getElementById("modal-acciones").innerHTML = `<button class="btn-ghost" onclick="cerrarModal()">Cerrar</button>`;
  } else {
    cuerpo.innerHTML = `
      <p class="kpi-sub">El asiento actual será liberado y el QR viejo quedará invalidado al instante (sin doble cobro).</p>
      <div class="field">
        <label>Nueva salida disponible</label>
        <select id="sel-nueva-salida">
          ${data.salidasAlternativas.map((s) => `<option value="${s.id}">${s.nombreRuta} · ${s.horaSalida} (${s.anden}) — ${s.totalDisponibles} libres</option>`).join("")}
        </select>
      </div>`;
    document.getElementById("modal-acciones").innerHTML = `
      <button class="btn-ghost" onclick="cerrarModal()">Cancelar</button>
      <button class="btn-warn" onclick="confirmarCambio()">Confirmar cambio de horario</button>`;
  }
  document.getElementById("modal-backdrop").classList.add("open");
};

window.confirmarCambio = async function () {
  const nuevaSalidaId = document.getElementById("sel-nueva-salida").value;
  const { status, data } = await api(`/api/v1/admin/boletos/${estado.boletoEnModal}/cambiar`, {
    method: "POST",
    body: JSON.stringify({ nuevaSalidaId }),
  });
  cerrarModal();
  mostrarAlerta("alerta-boletos", status < 400 && data.ok, data.mensaje || "Error al cambiar salida");
  await refrescarTodo();
  if (data.boleto) verQr(data.boleto.id);
};

window.abrirModalCancelar = async function (boletoId) {
  estado.boletoEnModal = boletoId;
  const { data } = await api(`/api/v1/admin/boletos/${boletoId}/previsualizar-cancelacion`);
  document.getElementById("modal-titulo").textContent = "Cancelar boleto y recuperar pasaje (HU-10)";
  const cuerpo = document.getElementById("modal-cuerpo");
  const lista = (data.consecuencias || []).map((c) => `<li>${c}</li>`).join("");
  cuerpo.innerHTML = `
    <div class="alert-box ${data.elegible ? "alert-info" : "alert-err"}">
      <strong>${data.motivo}</strong>
      <ul style="margin:6px 0 0 18px; padding:0;">${lista}</ul>
    </div>`;
  document.getElementById("modal-acciones").innerHTML = data.elegible
    ? `<button class="btn-ghost" onclick="cerrarModal()">Volver</button>
       <button class="btn-err" onclick="confirmarCancelacion()">Confirmar cancelación (+1 pasaje)</button>`
    : `<button class="btn-ghost" onclick="cerrarModal()">Cerrar</button>`;
  document.getElementById("modal-backdrop").classList.add("open");
};

window.confirmarCancelacion = async function () {
  const { status, data } = await api(`/api/v1/admin/boletos/${estado.boletoEnModal}/cancelar`, {
    method: "POST",
    body: JSON.stringify({ motivo: "Cancelación desde Dashboard STU" }),
  });
  cerrarModal();
  mostrarAlerta("alerta-boletos", status < 400 && data.ok, data.mensaje || "Error al cancelar");
  await refrescarTodo();
};

window.cerrarModal = function () {
  document.getElementById("modal-backdrop").classList.remove("open");
};

async function refrescarTodo() {
  await Promise.all([cargarMetricas(), cargarEstudiantes(), cargarRutasYSalidas(), cargarPagos(), cargarBoletos()]);
}

function conectarWebSocket() {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  const ws = new WebSocket(`${proto}//${location.host}/ws/eventos`);
  const pill = document.getElementById("ws-pill");
  ws.onopen = () => {
    pill.textContent = "● Conectado en Tiempo Real";
    pill.className = "ws-pill online";
  };
  ws.onmessage = async (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.tipo && msg.tipo !== "HEARTBEAT" && msg.tipo !== "CONEXION_ESTABLECIDA") {
      agregarEventoFeed(msg, true);
      await refrescarTodo();
    }
  };
  ws.onclose = () => {
    pill.textContent = "● Reconectando...";
    pill.className = "ws-pill offline";
    setTimeout(conectarWebSocket, 2500);
  };
}

document.addEventListener("DOMContentLoaded", async () => {
  document.getElementById("sel-ruta").addEventListener("change", async (e) => {
    estado.rutaSeleccionada = e.target.value;
    await cargarRutasYSalidas();
  });
  document.getElementById("sel-estudiante-reserva").addEventListener("change", cargarRutasYSalidas);

  document.getElementById("btn-reservar").addEventListener("click", async () => {
    const matricula = document.getElementById("sel-estudiante-reserva").value;
    const { status, data } = await api("/api/v1/admin/simular/reserva", {
      method: "POST",
      body: JSON.stringify({ matricula, salidaId: estado.salidaSeleccionadaId }),
    });
    mostrarAlerta("alerta-boletos", status < 400 && data.ok, data.mensaje || "No se pudo reservar");
    await refrescarTodo();
    if (data.boleto) verQr(data.boleto.id);
  });

  document.getElementById("btn-crear-pago").addEventListener("click", async () => {
    const matricula = document.getElementById("sel-estudiante-pago").value;
    const cantidadPasajes = parseInt(document.getElementById("inp-cantidad-pago").value || "1", 10);
    const metodoPago = document.getElementById("sel-metodo-pago").value;
    const { status, data } = await api("/api/v1/admin/simular/orden-pago", {
      method: "POST",
      body: JSON.stringify({ matricula, cantidadPasajes, metodoPago, confirmarInmediato: false }),
    });
    mostrarAlerta("alerta-pagos", status < 400 && data.ok, data.mensaje || "No se pudo generar la orden");
    await refrescarTodo();
  });

  document.getElementById("btn-validar-qr").addEventListener("click", async () => {
    const qrToken = document.getElementById("inp-qr-abordaje").value.trim();
    const { status, data } = await api("/api/v1/admin/simular/abordaje", {
      method: "POST",
      body: JSON.stringify({ qrToken, operador: "Terminal Web HU-11" }),
    });
    const extra = data.detalle ? ` (${data.detalle.estudiante} · Asiento #${data.detalle.asiento})` : ` [${data.codigo || "ERROR"}]`;
    mostrarAlerta("alerta-abordaje", status < 400 && data.permitido, `${data.mensaje}${extra}`);
    await refrescarTodo();
  });

  document.getElementById("form-politicas").addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      precio_pasaje: parseFloat(document.getElementById("pol-precio").value),
      max_pasajes_recarga: parseInt(document.getElementById("pol-max-recarga").value, 10),
      min_minutos_cambio: parseInt(document.getElementById("pol-min-cambio").value, 10),
      min_minutos_cancelacion: parseInt(document.getElementById("pol-min-cancel").value, 10),
      max_cambios_por_boleto: parseInt(document.getElementById("pol-max-cambios").value, 10),
      cambio_misma_ruta_obligatorio: document.getElementById("pol-misma-ruta").checked,
      habilitar_spei: document.getElementById("pol-spei").checked,
      habilitar_codi: document.getElementById("pol-codi").checked,
    };
    const { status, data } = await api("/api/v1/admin/politicas", {
      method: "PUT",
      body: JSON.stringify(payload),
    });
    mostrarAlerta("alerta-politicas", status < 400 && data.ok, data.mensaje || "Error");
    await refrescarTodo();
  });

  document.getElementById("btn-reiniciar-demo").addEventListener("click", async () => {
    const { status, data } = await api("/api/v1/admin/demo/reiniciar", { method: "POST" });
    estado.qrGuardados = [];
    document.getElementById("qr-guardados").innerHTML = "";
    document.getElementById("qr-preview-box").style.display = "none";
    document.getElementById("inp-qr-abordaje").value = "";
    ["alerta-pagos", "alerta-abordaje", "alerta-politicas"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.style.display = "none";
    });
    mostrarAlerta("alerta-boletos", status < 400 && data.ok, data.mensaje || "No se pudo reiniciar");
    await refrescarTodo();
  });

  await refrescarTodo();
  conectarWebSocket();
});

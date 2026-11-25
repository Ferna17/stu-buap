/* Vistas operativas del Panel STU BUAP: Pagos, Movimientos, Abordaje QR, Boletos, Dispositivos y Padrón. */
(function () {
  const { estado, escaparHtml, llamarApi } = window.PanelStu;

  function pintarPagos() {
    const cuerpo = document.getElementById("tabla-pagos");
    if (!cuerpo) return;
    const filtradas = estado.ordenesPago.filter(
      (o) => estado.filtroPagos === "TODOS" || o.estado === estado.filtroPagos
    );
    if (!filtradas.length) {
      cuerpo.innerHTML = `<tr><td colspan="4" class="subtexto">No hay órdenes de pago con el filtro seleccionado.</td></tr>`;
      return;
    }
    cuerpo.innerHTML = filtradas
      .map((o) => {
        const idSeguro = escaparHtml(o.id);
        const estadoSeguro = escaparHtml(o.estado);
        const botones =
          o.estado === "PENDIENTE"
            ? `<button type="button" class="boton-exito boton-chico" data-accion="conciliar-pago" data-id="${idSeguro}" data-estado="CONFIRMADO">Autorizar SPEI</button>
               <button type="button" class="boton-error boton-chico" data-accion="conciliar-pago" data-id="${idSeguro}" data-estado="RECHAZADO">Rechazar</button>`
            : `<button type="button" class="boton-neutro boton-chico" data-accion="conciliar-pago" data-id="${idSeguro}" data-estado="CONFIRMADO">Probar Idempotencia</button>`;
        return `
          <tr>
            <td><strong>${escaparHtml(o.matricula)}</strong><br/><span class="subtexto">${escaparHtml(o.referenciaBancaria)}</span></td>
            <td>${Number(o.cantidadPasajes)} pasaje(s)<br/><strong>$${Number(o.montoTotal).toFixed(2)}</strong> (${escaparHtml(o.metodoPago)})</td>
            <td><span class="insignia ${estadoSeguro}">${estadoSeguro}</span></td>
            <td style="display:flex; gap:4px; flex-wrap:wrap;">${botones}</td>
          </tr>`;
      })
      .join("");
  }

  async function cargarPagos() {
    const { datos } = await llamarApi("/api/v1/administracion/pagos");
    if (!datos.ok) return;
    estado.ordenesPago = datos.ordenes || [];
    pintarPagos();
  }

  async function cargarMovimientos() {
    const { datos } = await llamarApi("/api/v1/administracion/movimientos");
    if (!datos.ok) return;
    const cuerpo = document.getElementById("tabla-movimientos");
    if (!cuerpo) return;
    const lista = datos.movimientos || [];
    cuerpo.innerHTML = lista.length
      ? lista
          .map((m) => {
            const signo = Number(m.variacion) > 0 ? `+${Number(m.variacion)}` : `${Number(m.variacion)}`;
            return `
              <tr>
                <td><strong>${escaparHtml(m.matricula)}</strong> · ${escaparHtml(m.tipo)}<br/><span class="subtexto">${escaparHtml(m.descripcion)}</span></td>
                <td><strong>${escaparHtml(signo)}</strong></td>
                <td>${Number(m.saldoResultante)}</td>
              </tr>`;
          })
          .join("")
      : `<tr><td colspan="3" class="subtexto">Sin movimientos registrados aún.</td></tr>`;
  }

  async function cargarBoletos() {
    const { datos } = await llamarApi("/api/v1/administracion/boletos");
    if (!datos.ok) return;
    estado.boletos = datos.boletos || [];
    const cuerpo = document.getElementById("tabla-boletos");
    if (!cuerpo) return;
    cuerpo.innerHTML = estado.boletos.length
      ? estado.boletos
          .map((b) => {
            const idSeguro = escaparHtml(b.id);
            const estadoSeguro = escaparHtml(b.estado);
            return `
              <tr>
                <td><strong>${escaparHtml(b.matricula)}</strong><br/><span class="subtexto">${escaparHtml(b.estudiante)}</span></td>
                <td>${escaparHtml(b.nombreRuta)} · <strong>${escaparHtml(b.horaSalida)}</strong><br/><span class="subtexto">Asiento ${b.asiento ?? "—"} · QR v${Number(b.versionQr)}</span></td>
                <td><span class="insignia ${estadoSeguro}">${estadoSeguro}</span></td>
                <td>
                  <button type="button" class="boton-celeste boton-chico" data-accion="ver-qr" data-id="${idSeguro}">Inspeccionar QR</button>
                </td>
              </tr>`;
          })
          .join("")
      : `<tr><td colspan="4" class="subtexto">No hay boletos emitidos todavía.</td></tr>`;
  }

  function verQr(boletoId) {
    const b = estado.boletos.find((x) => x.id === boletoId);
    if (!b) return;
    document.getElementById("caja-vista-qr").style.display = "flex";
    const img = document.getElementById("imagen-qr");
    img.src = b.imagenQrBase64 || "";
    img.style.display = b.imagenQrBase64 ? "block" : "none";
    document.getElementById("datos-qr").textContent =
      `${b.nombreRuta} ${b.horaSalida} · Asiento #${b.asiento ?? "—"} · v${b.versionQr} (${b.estado})`;
    document.getElementById("texto-codigo-qr").textContent = b.codigoQr || "";
    document.getElementById("campo-qr-abordaje").value = b.codigoQr || "";
  }

  function guardarCopiaQr() {
    const codigo = document.getElementById("texto-codigo-qr").textContent.trim();
    if (!codigo) return;
    if (!estado.codigosQrGuardados.includes(codigo)) estado.codigosQrGuardados.unshift(codigo);
    const cont = document.getElementById("lista-qr-guardados");
    cont.innerHTML = estado.codigosQrGuardados
      .slice(0, 4)
      .map(
        (c) =>
          `<button type="button" class="boton-neutro boton-chico codigo-mono" data-accion="cargar-qr-guardado" data-codigo="${escaparHtml(c)}">Usar ${escaparHtml(c.slice(0, 26))}...</button>`
      )
      .join(" ");
  }

  function pintarDispositivos(resumen) {
    if (!resumen) return;
    estado.resumenDispositivos = resumen;

    const insignia = document.getElementById("insignia-dispositivos");
    if (insignia) insignia.textContent = `Dispositivos: ${Number(resumen.totalConectados || 0)}`;

    const indDisp = document.getElementById("ind-dispositivos");
    if (indDisp) indDisp.textContent = Number(resumen.totalConectados || 0);

    const indDesglose = document.getElementById("ind-dispositivos-desglose");
    if (indDesglose) {
      indDesglose.textContent = `${Number(resumen.estudiantesConectados || 0)} celulares · ${Number(resumen.panelesConectados || 0)} paneles`;
    }

    const pTotal = document.getElementById("disp-total");
    const pEst = document.getElementById("disp-estudiantes");
    const pPan = document.getElementById("disp-paneles");
    if (pTotal) pTotal.textContent = `Total: ${Number(resumen.totalConectados || 0)}`;
    if (pEst) pEst.textContent = `Celulares App: ${Number(resumen.estudiantesConectados || 0)}`;
    if (pPan) pPan.textContent = `Paneles Web: ${Number(resumen.panelesConectados || 0)}`;

    const cuerpo = document.getElementById("tabla-dispositivos");
    if (!cuerpo) return;
    const lista = resumen.dispositivos || [];
    cuerpo.innerHTML = lista.length
      ? lista
          .map((d) => {
            const tipoLabel = d.tipoCliente === "APP_ESTUDIANTE" ? "App Estudiante" : "Panel Admin STU";
            const hora = d.ultimaActividad ? new Date(d.ultimaActividad).toLocaleTimeString() : "";
            return `
              <tr>
                <td><strong>${escaparHtml(tipoLabel)}</strong><br/><span class="subtexto">${escaparHtml(d.canal)}</span></td>
                <td><strong>${escaparHtml(d.matricula)}</strong><br/><span class="subtexto">${escaparHtml(d.nombre)}</span></td>
                <td>${escaparHtml(d.modelo)}</td>
                <td><span class="insignia ${d.enVivo ? "ACTIVO" : "PROXIMO"}">${escaparHtml(d.red)}</span><br/><span class="subtexto">${escaparHtml(d.ip)}</span></td>
                <td>${escaparHtml(d.pantallaActual)}<br/><span class="subtexto">${escaparHtml(hora)}</span></td>
              </tr>`;
          })
          .join("")
      : `<tr><td colspan="5" class="subtexto">No hay otros dispositivos conectados en este momento.</td></tr>`;
  }

  async function cargarDispositivos() {
    const { datos } = await llamarApi("/api/v1/administracion/dispositivos");
    if (datos.ok) pintarDispositivos(datos);
  }

  function pintarEstudiantes() {
    const cuerpo = document.getElementById("tabla-estudiantes");
    if (!cuerpo) return;
    const termino = estado.busquedaEstudiante.trim().toLowerCase();
    const lista = estado.estudiantes.filter((e) => {
      if (!termino) return true;
      return (
        e.matricula.toLowerCase().includes(termino) ||
        e.nombre.toLowerCase().includes(termino) ||
        e.correo.toLowerCase().includes(termino)
      );
    });
    cuerpo.innerHTML = lista.length
      ? lista
          .map((e) => {
            const matSegura = escaparHtml(e.matricula);
            const estadoSeguro = escaparHtml(e.estado);
            const boton =
              e.estado === "ACTIVO"
                ? `<button type="button" class="boton-error boton-chico" data-accion="cambiar-estado-estudiante" data-matricula="${matSegura}" data-estado="SUSPENDIDO">Suspender cuenta</button>`
                : `<button type="button" class="boton-exito boton-chico" data-accion="cambiar-estado-estudiante" data-matricula="${matSegura}" data-estado="ACTIVO">Reactivar cuenta</button>`;
            return `
              <tr>
                <td><strong>${matSegura}</strong><br/><span class="subtexto">${escaparHtml(e.nombre)}</span></td>
                <td>${escaparHtml(e.correo)}</td>
                <td><strong>${Number(e.pasajesDisponibles)}</strong></td>
                <td><span class="insignia ${estadoSeguro}">${estadoSeguro}</span></td>
                <td>${boton}</td>
              </tr>`;
          })
          .join("")
      : `<tr><td colspan="5" class="subtexto">No hay estudiantes que coincidan con la búsqueda.</td></tr>`;
  }

  async function cargarEstudiantes() {
    const { datos } = await llamarApi("/api/v1/administracion/estudiantes");
    if (!datos.ok) return;
    estado.estudiantes = datos.estudiantes || [];
    pintarEstudiantes();
  }

  window.VistaOperacion = {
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
  };
})();

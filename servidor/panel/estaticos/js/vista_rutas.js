/* Gestión modular de rutas (crear, activar/suspender, eliminar), horarios y mapa 2+2 de 36 asientos. */
(function () {
  const { estado, escaparHtml, llamarApi, mostrarAlerta, abrirModal, cerrarModal } = window.PanelStu;

  function pintarTablaRutas() {
    const cuerpo = document.getElementById("tabla-rutas");
    if (!cuerpo) return;
    cuerpo.innerHTML = estado.rutas
      .map((r) => {
        const idSeguro = escaparHtml(r.id);
        const insignia = r.activa
          ? `<span class="insignia ACTIVA">ACTIVA</span>`
          : `<span class="insignia SUSPENDIDA">SUSPENDIDA</span>`;
        const botonEstado = r.activa
          ? `<button type="button" class="boton-aviso boton-chico" data-accion="abrir-suspender-ruta" data-id="${idSeguro}">Suspender</button>`
          : `<button type="button" class="boton-exito boton-chico" data-accion="reactivar-ruta" data-id="${idSeguro}">Reactivar</button>`;
        return `
          <tr>
            <td><strong>${escaparHtml(r.nombre)}</strong><br/><span class="subtexto">${idSeguro} · ${escaparHtml(r.origen)} -> ${escaparHtml(r.destino)}</span></td>
            <td>${Number(r.totalSalidas)} horario(s)<br/><span class="subtexto">${Number(r.boletosConfirmados)} boletos activos</span></td>
            <td>${insignia}</td>
            <td style="display:flex; gap:4px; flex-wrap:wrap;">
              <button type="button" class="boton-neutro boton-chico" data-accion="seleccionar-ruta-tabla" data-id="${idSeguro}">Ver horarios</button>
              ${botonEstado}
              <button type="button" class="boton-error boton-chico" data-accion="eliminar-ruta" data-id="${idSeguro}" title="Eliminar ruta sin historial">×</button>
            </td>
          </tr>`;
      })
      .join("");
  }

  function pintarBarrasResumenRutas() {
    const contenedor = document.getElementById("resumen-ocupacion-rutas");
    if (!contenedor) return;
    if (!estado.rutas.length) {
      contenedor.innerHTML = `<div class="subtexto">No hay rutas registradas.</div>`;
      return;
    }

    contenedor.innerHTML = estado.rutas
      .map((r) => {
        const salidasRuta = estado.todasSalidas.filter((s) => s.rutaId === r.id && s.estadoActual !== "CANCELADA");
        const ocupados = salidasRuta.reduce((acc, s) => acc + Number(s.totalOcupados || 0), 0);
        const capacidad = salidasRuta.reduce((acc, s) => acc + Number(s.capacidad || 0), 0);
        const porcentaje = capacidad > 0 ? Math.min(100, Math.round((ocupados / capacidad) * 100)) : 0;
        const estadoTxt = r.activa ? `${ocupados}/${capacidad} lugares (${porcentaje}%)` : "SUSPENDIDA";
        return `
          <div class="item-barra-ruta">
            <div class="cabecera-barra-ruta">
              <strong>${escaparHtml(r.nombre)}</strong>
              <span class="subtexto">${escaparHtml(estadoTxt)}</span>
            </div>
            <div class="pista-barra">
              <div class="relleno-barra" style="width:${r.activa ? porcentaje : 0}%;"></div>
            </div>
          </div>`;
      })
      .join("");
  }

  function pintarSalidas() {
    const contenedor = document.getElementById("lista-salidas");
    if (!contenedor) return;
    if (!estado.salidas.length) {
      contenedor.innerHTML = `<div class="subtexto">Esta ruta aún no tiene horarios registrados.</div>`;
      return;
    }
    contenedor.innerHTML = estado.salidas
      .map((s) => {
        const claseActivo = s.id === estado.salidaSeleccionadaId ? "activo" : "";
        const textoEditar = s.estadoActual === "PROXIMO" ? "Activar" : "Editar";
        const estadoClase = escaparHtml(s.estadoActual);
        const idSeguro = escaparHtml(s.id);
        const botonContingencia =
          s.estadoActual !== "CANCELADA" && s.estadoActual !== "FINALIZADA"
            ? `<button type="button" class="boton-aviso boton-chico" data-accion="abrir-contingencia-salida" data-id="${idSeguro}">Contingencia</button>`
            : "";
        return `
          <div class="elemento-salida ${claseActivo}" data-accion="seleccionar-salida" data-id="${idSeguro}">
            <div>
              <strong>${escaparHtml(s.horaSalida)}</strong> · <span class="subtexto">${escaparHtml(s.anden)}</span><br/>
              <span class="subtexto">${Number(s.totalDisponibles)} libres · ${Number(s.totalOcupados)} ocupados (de ${Number(s.capacidad)})</span>
            </div>
            <div class="acciones-salida">
              <span class="insignia ${estadoClase}">${estadoClase} (${Number(s.totalOcupados)}/${Number(s.capacidad)})</span>
              <button type="button" class="boton-neutro boton-chico" data-accion="editar-salida" data-id="${idSeguro}">${textoEditar}</button>
              ${botonContingencia}
              <button type="button" class="boton-error boton-chico" data-accion="eliminar-salida" data-id="${idSeguro}">×</button>
            </div>
          </div>`;
      })
      .join("");
  }

  function mostrarInfoAsiento(numero, estadoAsiento, titular) {
    const caja = document.getElementById("detalle-asiento");
    if (!caja) return;
    if (estadoAsiento === "DISPONIBLE") {
      caja.textContent = `Asiento #${numero}: DISPONIBLE para que lo reserve un estudiante desde la app.`;
    } else {
      caja.textContent = `Asiento #${numero}: OCUPADO · Matrícula titular ${titular || "N/D"}`;
    }
  }

  async function cargarDetalleSalida() {
    const cuadricula = document.getElementById("cuadricula-autobus");
    const titulo = document.getElementById("titulo-autobus");
    if (!estado.salidaSeleccionadaId) {
      if (titulo) titulo.textContent = "Sin salida seleccionada";
      if (cuadricula) cuadricula.innerHTML = "";
      return;
    }
    const { datos } = await llamarApi(
      `/api/v1/salidas/${encodeURIComponent(estado.salidaSeleccionadaId)}?incluir_titulares=true`
    );
    if (!datos.ok) return;
    const s = datos.salida;
    titulo.textContent = `${s.nombreRuta} · ${s.horaSalida} (${s.totalDisponibles} libres / ${s.totalOcupados} ocupados)`;
    const mapa = s.mapaAsientos || [];
    let html = "";
    const pintarAsiento = (a) => {
      const titular = escaparHtml(a.titular || "");
      const estadoClase = escaparHtml(a.estado);
      const num = Number(a.numero);
      const tooltip =
        a.estado === "DISPONIBLE"
          ? `Asiento ${num}: Disponible`
          : `Asiento ${num}: Ocupado por matrícula ${titular || "N/D"}`;
      return `<div class="asiento ${estadoClase}" title="${tooltip}" data-accion="ver-asiento" data-numero="${num}" data-estado="${estadoClase}" data-titular="${titular}">${num}</div>`;
    };
    for (let i = 0; i < mapa.length; i += 4) {
      const fila = mapa.slice(i, i + 4);
      fila.slice(0, 2).forEach((a) => {
        html += pintarAsiento(a);
      });
      html += `<div class="pasillo">|</div>`;
      fila.slice(2, 4).forEach((a) => {
        html += pintarAsiento(a);
      });
    }
    cuadricula.innerHTML = html;
  }

  async function cargarRutasYSalidas() {
    const [resRutas, resTodasSalidas] = await Promise.all([
      llamarApi("/api/v1/administracion/rutas"),
      llamarApi("/api/v1/administracion/salidas"),
    ]);

    if (resRutas.datos.ok) {
      estado.rutas = resRutas.datos.rutas;
      if (!estado.rutas.some((r) => r.id === estado.rutaSeleccionada) && estado.rutas.length) {
        estado.rutaSeleccionada = estado.rutas[0].id;
      }
      const selectorRuta = document.getElementById("sel-ruta");
      if (selectorRuta) {
        selectorRuta.innerHTML = estado.rutas
          .map((r) => {
            const sufijo = r.activa ? "" : " [SUSPENDIDA]";
            return `<option value="${escaparHtml(r.id)}">${escaparHtml(r.nombre)}${sufijo}</option>`;
          })
          .join("");
        selectorRuta.value = estado.rutaSeleccionada;
      }
      const rutaObj = estado.rutas.find((r) => r.id === estado.rutaSeleccionada);
      const badge = document.getElementById("estado-ruta-seleccionada");
      if (badge && rutaObj) {
        badge.textContent = rutaObj.activa ? "Ruta ACTIVA" : "Ruta SUSPENDIDA";
      }
      pintarTablaRutas();
    }

    if (resTodasSalidas.datos.ok) {
      estado.todasSalidas = resTodasSalidas.datos.salidas;
      estado.salidas = estado.todasSalidas.filter((s) => s.rutaId === estado.rutaSeleccionada);
      if (!estado.salidas.some((s) => s.id === estado.salidaSeleccionadaId)) {
        estado.salidaSeleccionadaId = estado.salidas.length ? estado.salidas[0].id : "";
      }
      pintarBarrasResumenRutas();
      pintarSalidas();
      await cargarDetalleSalida();
    }
  }

  function aInputDatetimeLocal(isoTexto) {
    const fecha = isoTexto ? new Date(isoTexto) : new Date(Date.now() + 60 * 60 * 1000);
    if (Number.isNaN(fecha.getTime())) return "";
    const pad = (n) => String(n).padStart(2, "0");
    return `${fecha.getFullYear()}-${pad(fecha.getMonth() + 1)}-${pad(fecha.getDate())}T${pad(fecha.getHours())}:${pad(fecha.getMinutes())}`;
  }

  function abrirModalEditarSalida(salidaId) {
    const s = estado.salidas.find((x) => x.id === salidaId);
    if (!s) return;
    const fechaInicial = aInputDatetimeLocal(s.fechaHoraSalida);
    const andenInicial = s.anden === "Andén por asignar" ? "Andén 3" : s.anden;
    const deshabilitarFecha = s.estadoBase === "PROXIMO" ? "disabled" : "";
    abrirModal(
      `Editar horario — ${s.nombreRuta}`,
      `<div class="fila-formulario" style="margin-bottom:0;">
        <div class="campo" style="min-width:210px;">
          <label for="edit-salida-fecha">Fecha y hora de salida (AM / PM)</label>
          <input id="edit-salida-fecha" type="datetime-local" value="${escaparHtml(fechaInicial)}" ${deshabilitarFecha} />
        </div>
        <div class="campo">
          <label for="edit-salida-anden">Andén</label>
          <input id="edit-salida-anden" type="text" value="${escaparHtml(andenInicial)}" />
        </div>
        <div class="campo">
          <label for="edit-salida-estado">Estado operativo</label>
          <select id="edit-salida-estado">
            <option value="DISPONIBLE" ${s.estadoBase === "DISPONIBLE" ? "selected" : ""}>DISPONIBLE</option>
            <option value="PROXIMO" ${s.estadoBase === "PROXIMO" ? "selected" : ""}>PROXIMO</option>
            <option value="FINALIZADA" ${s.estadoBase === "FINALIZADA" ? "selected" : ""}>FINALIZADA</option>
          </select>
        </div>
      </div>`,
      `<button type="button" class="boton-neutro" data-accion="cerrar-modal">Cancelar</button>
       <button type="button" class="boton-primario" data-accion="guardar-edicion-salida" data-id="${escaparHtml(s.id)}">Guardar cambios</button>`
    );
  }

  function abrirModalSuspenderRuta(rutaId) {
    const r = estado.rutas.find((x) => x.id === rutaId);
    if (!r) return;
    abrirModal(
      `Suspender ruta — ${r.nombre}`,
      `<p class="subtexto">La ruta dejará de mostrarse en las apps de estudiantes y bloqueará nuevas reservaciones. Podrás reactivarla cuando la unidad vuelva a operar.</p>
       <div class="caja-alerta alerta-info" style="margin-bottom:10px;">
         Boletos activos detectados en esta ruta: <strong>${Number(r.boletosConfirmados)}</strong>. Si hay boletos confirmados, se cancelarán y se devolverá automáticamente <strong>+1 pasaje</strong> al saldo de cada estudiante.
       </div>
       <div class="campo">
         <label for="motivo-suspension-ruta">Motivo operativo</label>
         <input id="motivo-suspension-ruta" type="text" value="Suspensión operativa temporal de ruta STU" />
       </div>`,
      `<button type="button" class="boton-neutro" data-accion="cerrar-modal">Volver</button>
       <button type="button" class="boton-error" data-accion="confirmar-suspender-ruta" data-id="${escaparHtml(r.id)}">Confirmar suspensión y reembolso</button>`
    );
  }

  function abrirModalContingenciaSalida(salidaId) {
    const s = estado.salidas.find((x) => x.id === salidaId);
    if (!s) return;
    abrirModal(
      `Cancelar salida por contingencia — ${s.horaSalida}`,
      `<p class="subtexto">Esta acción cancela la salida, libera los <strong>${Number(s.totalOcupados)}</strong> asiento(s) ocupados y devuelve automáticamente <strong>+1 pasaje</strong> a cada estudiante afectado.</p>
       <div class="campo">
         <label for="motivo-contingencia-salida">Motivo de contingencia</label>
         <input id="motivo-contingencia-salida" type="text" value="Falla mecánica o ajuste operativo de unidad STU" />
       </div>`,
      `<button type="button" class="boton-neutro" data-accion="cerrar-modal">Volver</button>
       <button type="button" class="boton-error" data-accion="confirmar-contingencia-salida" data-id="${escaparHtml(s.id)}">Cancelar salida y devolver pasajes</button>`
    );
  }

  window.VistaRutas = {
    cargarRutasYSalidas,
    cargarDetalleSalida,
    pintarSalidas,
    mostrarInfoAsiento,
    abrirModalEditarSalida,
    abrirModalSuspenderRuta,
    abrirModalContingenciaSalida,
    cerrarModal,
  };
})();

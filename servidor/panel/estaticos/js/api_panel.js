/* Utilidades compartidas de comunicación con el servidor y control de sesión para el Panel STU BUAP. */
(function () {
  const CLAVE_TOKEN_ADMIN = "stu_token_admin";

  const estado = {
    tokenAdmin: sessionStorage.getItem(CLAVE_TOKEN_ADMIN) || "",
    canalWs: null,
    temporizadorReconectar: null,
    vistaActual: "resumen",
    rutaSeleccionada: "CU-CU2",
    salidaSeleccionadaId: "cu-cu2-1430",
    filtroPagos: "TODOS",
    busquedaEstudiante: "",
    rutas: [],
    salidas: [],
    todasSalidas: [],
    estudiantes: [],
    ordenesPago: [],
    boletos: [],
    codigosQrGuardados: [],
    resumenDispositivos: {
      totalConectados: 0,
      estudiantesConectados: 0,
      panelesConectados: 0,
      dispositivos: [],
    },
  };

  function escaparHtml(valor) {
    return String(valor ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function mostrarAlerta(idElemento, esExito, mensaje) {
    const elemento = document.getElementById(idElemento);
    if (!elemento) return;
    elemento.className = `caja-alerta ${esExito ? "alerta-exito" : "alerta-error"}`;
    elemento.textContent = mensaje;
    elemento.style.display = "block";
  }

  function mostrarPantallaAcceso(mensajeOpcional = "") {
    estado.tokenAdmin = "";
    sessionStorage.removeItem(CLAVE_TOKEN_ADMIN);
    if (estado.canalWs) {
      estado.canalWs.close();
      estado.canalWs = null;
    }
    if (estado.temporizadorReconectar) {
      clearTimeout(estado.temporizadorReconectar);
      estado.temporizadorReconectar = null;
    }
    document.getElementById("pantalla-acceso").classList.remove("oculta");
    document.getElementById("contenido-panel").style.display = "none";
    document.getElementById("btn-cerrar-sesion").style.display = "none";
    const indicador = document.getElementById("estado-conexion");
    indicador.textContent = "● Sin sesión";
    indicador.className = "estado-conexion";
    const insignia = document.getElementById("insignia-dispositivos");
    if (insignia) insignia.textContent = "Dispositivos: 0";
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
    if (estado.tokenAdmin) {
      cabeceras.Authorization = `Bearer ${estado.tokenAdmin}`;
    }
    const respuesta = await fetch(url, { ...opciones, headers: cabeceras });
    const datos = await respuesta.json().catch(() => ({}));
    if (datos && !datos.mensaje && datos.detail) {
      datos.mensaje = Array.isArray(datos.detail)
        ? datos.detail.map((d) => d?.msg || "").filter(Boolean).join("; ")
        : String(datos.detail);
    }
    if ((respuesta.status === 401 || respuesta.status === 403) && url.startsWith("/api/v1/administracion")) {
      mostrarPantallaAcceso("Tu sesión administrativa expiró o no tiene permisos. Inicia sesión nuevamente.");
    }
    return { codigo: respuesta.status, datos };
  }

  async function descargarCsvAutenticado(url, nombreArchivo) {
    if (!estado.tokenAdmin) return;
    const respuesta = await fetch(url, {
      headers: { Authorization: `Bearer ${estado.tokenAdmin}` },
    });
    if (!respuesta.ok) {
      if (respuesta.status === 401 || respuesta.status === 403) {
        mostrarPantallaAcceso("Tu sesión expiró al exportar el reporte.");
      }
      return;
    }
    const blob = await respuesta.blob();
    const enlace = document.createElement("a");
    enlace.href = URL.createObjectURL(blob);
    enlace.download = nombreArchivo;
    document.body.appendChild(enlace);
    enlace.click();
    enlace.remove();
    setTimeout(() => URL.revokeObjectURL(enlace.href), 1500);
  }

  function abrirModal(titulo, htmlCuerpo, htmlAcciones) {
    document.getElementById("titulo-modal").textContent = titulo;
    document.getElementById("cuerpo-modal").innerHTML = htmlCuerpo;
    document.getElementById("acciones-modal").innerHTML = htmlAcciones;
    document.getElementById("fondo-modal").classList.add("abierto");
  }

  function cerrarModal() {
    document.getElementById("fondo-modal").classList.remove("abierto");
  }

  window.PanelStu = {
    CLAVE_TOKEN_ADMIN,
    estado,
    escaparHtml,
    mostrarAlerta,
    mostrarPantallaAcceso,
    mostrarContenidoPanel,
    llamarApi,
    descargarCsvAutenticado,
    abrirModal,
    cerrarModal,
  };
})();

/* Frontend del Seguimiento de Transporte (Grupo F).
 * Todas las peticiones van a /api/..., que el servidor web reenvía al Backend. */

const COLORES = ["#2563eb", "#dc2626", "#16a34a", "#9333ea", "#ea580c", "#0891b2"];
const ESTADOS = { pendiente: "Pendiente", en_transito: "En tránsito", entregado: "Entregado" };
const ICONOS = { camion: "🚚", van: "🚐", moto: "🛵" };
const CADA_UNIDADES_MS = 2000;
const CADA_ENVIOS_MS = 5000;

const $ = (id) => document.getElementById(id);
const marcadores = new Map();      // id unidad -> marcador de Leaflet
const colorRuta = new Map();       // id ruta -> color
let filtroEstado = "";
let unidadesActuales = [];

/* ---------------------------------------------------------------- utilidades */
function escapar(texto) {
  return String(texto ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
}

function hora(iso) {
  if (!iso) return "—";
  return new Date(iso).toLocaleTimeString("es-PA", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function etiqueta(estado) {
  return `<span class="etiqueta ${escapar(estado)}">${escapar(ESTADOS[estado] || estado)}</span>`;
}

function marcarConexion(ok, mensaje) {
  const el = $("conexion");
  el.className = "estado-conexion " + (ok ? "ok" : "error");
  el.textContent = ok ? "En línea" : (mensaje || "Sin conexión con la API");
}

async function api(ruta, opciones) {
  const resp = await fetch("/api" + ruta, { headers: { "Content-Type": "application/json" }, ...opciones });
  const servidor = resp.headers.get("X-Servido-Por");
  if (servidor) $("srv-api").textContent = servidor;
  let datos = null;
  try { datos = await resp.json(); } catch { /* respuesta sin JSON */ }
  if (!resp.ok) {
    const err = new Error((datos && datos.error) || `Error ${resp.status}`);
    err.status = resp.status;
    throw err;
  }
  return datos;
}

/* Ejecuta `tarea` cada `ms` sin que se encimen las peticiones. */
function repetir(tarea, ms) {
  const ciclo = async () => {
    try { await tarea(); } catch (e) { console.warn(e); }
    setTimeout(ciclo, ms);
  };
  ciclo();
}

/* ---------------------------------------------------------------- mapa */
const mapa = L.map("mapa", { zoomControl: true }).setView([8.995, -79.5], 12);
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
}).addTo(mapa);

// Al hacer zoom se quita la animación; si no, los camiones "viajarían" a su nueva posición en pantalla.
mapa.on("zoomstart", () => mapa.getContainer().classList.add("sin-transicion"));
mapa.on("zoomend", () => requestAnimationFrame(() => mapa.getContainer().classList.remove("sin-transicion")));

async function cargarRutas() {
  const rutas = await api("/rutas");
  const limites = [];
  rutas.forEach((r, i) => {
    const color = COLORES[i % COLORES.length];
    colorRuta.set(r.id, color);
    L.polyline(r.puntos, { color, weight: 4, opacity: 0.55, dashArray: "8 6" })
      .bindTooltip(escapar(r.nombre), { sticky: true })
      .addTo(mapa);
    L.circleMarker(r.puntos[0], { radius: 5, color, fillOpacity: 1 })
      .bindTooltip("Origen: " + escapar(r.origen)).addTo(mapa);
    L.circleMarker(r.puntos[r.puntos.length - 1], { radius: 5, color, fillColor: "#fff", fillOpacity: 1 })
      .bindTooltip("Destino: " + escapar(r.destino)).addTo(mapa);
    limites.push(...r.puntos);
  });
  if (limites.length) mapa.fitBounds(limites, { padding: [30, 30] });
}

function iconoUnidad(u) {
  const color = colorRuta.get(u.ruta_id) || "#334155";
  return L.divIcon({
    className: "sin-fondo movil",
    iconSize: null,
    html: `<div class="marcador" style="color:${color}">
             <span class="icono">${ICONOS[u.tipo] || "🚚"}</span>
             <span class="placa">${escapar(u.placa)}</span>
           </div>`,
  });
}

function popupUnidad(u) {
  return `<div class="popup">
      <h3>${escapar(u.placa)}</h3>
      <p><b>Conductor:</b> ${escapar(u.conductor)}</p>
      <p><b>Ruta:</b> ${escapar(u.ruta)}</p>
      <p><b>Velocidad:</b> ${u.velocidad != null ? Math.round(u.velocidad) + " km/h" : "—"}</p>
      <p><b>Trayecto:</b> ${escapar(u.sentido || "—")} · ${u.progreso != null ? u.progreso + " %" : "—"}</p>
      <p><b>Envíos activos:</b> ${u.envios_activos}</p>
      <p><b>Actualizado:</b> ${hora(u.actualizado)}</p>
    </div>`;
}

function enfocarUnidad(id) {
  const m = marcadores.get(id);
  if (!m) return;
  mapa.flyTo(m.getLatLng(), 15, { duration: 0.8 });
  m.openPopup();
}

/* ---------------------------------------------------------------- datos */
async function actualizarUnidades() {
  try {
    unidadesActuales = await api("/unidades");
    marcarConexion(true);
  } catch (e) {
    marcarConexion(false, e.status === 503 ? "Base de datos caída" : null);
    throw e;
  }

  for (const u of unidadesActuales) {
    if (u.lat == null) continue;
    let m = marcadores.get(u.id);
    if (!m) {
      m = L.marker([u.lat, u.lng], { icon: iconoUnidad(u) }).addTo(mapa).bindPopup("");
      marcadores.set(u.id, m);
    } else {
      m.setLatLng([u.lat, u.lng]);
    }
    m.setPopupContent(popupUnidad(u));
  }

  $("lista-unidades").innerHTML = unidadesActuales.length
    ? unidadesActuales.map((u) => `
        <li data-id="${u.id}">
          <div class="fila">
            <strong><span class="punto" style="background:${colorRuta.get(u.ruta_id) || "#334155"}"></span>${escapar(u.placa)}</strong>
            <span class="sub">${u.velocidad != null ? Math.round(u.velocidad) + " km/h" : "sin señal"}</span>
          </div>
          <div class="sub">${escapar(u.conductor)} · ${escapar(u.ruta)}</div>
          <div class="sub">${u.envios_activos} envío(s) activo(s) · ${escapar(u.sentido || "")} ${u.progreso != null ? u.progreso + " %" : ""}</div>
        </li>`).join("")
    : `<li class="vacia">No hay unidades registradas</li>`;
}

async function actualizarResumen() {
  const r = await api("/resumen");
  $("r-unidades").textContent = r.unidades.activas;
  for (const estado of Object.keys(ESTADOS)) $("r-" + estado).textContent = r.envios[estado] ?? 0;
}

async function actualizarEnvios() {
  const envios = await api("/envios" + (filtroEstado ? "?estado=" + filtroEstado : ""));
  $("lista-envios").innerHTML = envios.length
    ? envios.slice(0, 60).map((e) => `
        <li data-codigo="${escapar(e.codigo)}">
          <div class="fila"><span class="codigo">${escapar(e.codigo)}</span>${etiqueta(e.estado)}</div>
          <div class="sub"><b>${escapar(e.descripcion)}</b></div>
          <div class="sub">Para: ${escapar(e.destinatario)} · Unidad ${escapar(e.placa || "sin asignar")}</div>
        </li>`).join("")
    : `<li class="vacia">No hay envíos en este estado</li>`;
}

async function actualizarServidorWeb() {
  const resp = await fetch("/servidor", { cache: "no-store" });
  if (resp.ok) $("srv-web").textContent = (await resp.json()).web;
}

async function buscarEnvio(codigo) {
  const caja = $("detalle");
  caja.hidden = false;
  caja.className = "detalle";
  caja.textContent = "Buscando…";
  try {
    const e = await api("/envios/" + encodeURIComponent(codigo.trim()));
    caja.innerHTML = `
      <div class="cabecera"><span class="codigo"><b>${escapar(e.codigo)}</b></span>${etiqueta(e.estado)}</div>
      <div><b>${escapar(e.descripcion)}</b></div>
      <div>Destinatario: ${escapar(e.destinatario)}</div>
      ${e.direccion_destino ? `<div>Dirección: ${escapar(e.direccion_destino)}</div>` : ""}
      <div>Unidad: ${escapar(e.placa || "sin asignar")}${e.conductor ? " · " + escapar(e.conductor) : ""}</div>
      ${e.ruta ? `<div>Ruta: ${escapar(e.ruta)}</div>` : ""}
      <div class="sub">Última actualización: ${hora(e.actualizado)}</div>`;
    if (e.unidad_id) enfocarUnidad(e.unidad_id);
  } catch (err) {
    caja.className = "detalle error";
    caja.textContent = err.message;
  }
}

/* ---------------------------------------------------------------- eventos */
$("form-buscar").addEventListener("submit", (ev) => {
  ev.preventDefault();
  buscarEnvio($("codigo").value);
});

$("lista-unidades").addEventListener("click", (ev) => {
  const li = ev.target.closest("li[data-id]");
  if (li) enfocarUnidad(Number(li.dataset.id));
});

$("lista-envios").addEventListener("click", (ev) => {
  const li = ev.target.closest("li[data-codigo]");
  if (!li) return;
  $("codigo").value = li.dataset.codigo;
  buscarEnvio(li.dataset.codigo);
});

document.querySelector(".filtros").addEventListener("click", (ev) => {
  const boton = ev.target.closest("button");
  if (!boton) return;
  document.querySelectorAll(".filtros button").forEach((b) => b.classList.toggle("activo", b === boton));
  filtroEstado = boton.dataset.estado;
  actualizarEnvios().catch(console.warn);
});

/* ---------------------------------------------------------------- arranque */
(async function iniciar() {
  repetir(actualizarServidorWeb, CADA_ENVIOS_MS);
  // Las rutas definen los colores, así que se cargan antes que las unidades.
  for (;;) {
    try { await cargarRutas(); break; }
    catch (e) { marcarConexion(false); await new Promise((r) => setTimeout(r, 3000)); }
  }
  repetir(actualizarUnidades, CADA_UNIDADES_MS);
  repetir(async () => { await actualizarResumen(); await actualizarEnvios(); }, CADA_ENVIOS_MS);
})();

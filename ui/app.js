"use strict";
// Interfaz del Anonimizador Jurídico. Habla solo con el programa local (127.0.0.1) usando la ficha de la sesión.

const FICHA = location.hash.slice(1);
const $ = (id) => document.getElementById(id);
let estado = null;
let pidiendo = false;
let idioma = "es";
let pestana = "anon";
let marcaPropia = {};
const abiertos = new Set(); // filas con el contexto desplegado
const zonas = new Map();     // contexto ya cargado de cada fila, para no pedirlo otra vez en cada refresco

// ------------------------------------------------------------------ textos
function t(clave, vars = {}) {
  const texto = (TEXTOS[idioma] && TEXTOS[idioma][clave]) || TEXTOS.es[clave] || clave;
  return texto.replace(/\{(\w+)\}/g, (_m, k) => (vars[k] !== undefined ? vars[k] : ""));
}
const plural = (n) => (n === 1 ? "" : "s");
const grupo = (clave) => (GRUPOS_TEXTO[idioma] || GRUPOS_TEXTO.es)[clave] || clave;

function aplicarTextos() {
  document.documentElement.lang = idioma;
  document.title = t("titulo");
  document.querySelectorAll("[data-t]").forEach((n) => { n.textContent = t(n.dataset.t); });
  document.querySelectorAll("[data-t-aria]").forEach((n) => n.setAttribute("aria-label", t(n.dataset.tAria)));
  if (marcaPropia[idioma]) document.querySelector(".marca-firma").textContent = marcaPropia[idioma];
  document.querySelectorAll("[data-idioma]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.idioma === idioma)));
  const muestra = { es: ["[PERSONA 1]", "Persona A"], en: ["[PERSON 1]", "Person A"], fr: ["[PERSONNE 1]", "Personne A"] }[idioma];
  $("muestra-etiqueta").textContent = muestra[0];
  $("muestra-letras").textContent = muestra[1];
  const sel = $("nuevo-tipo"), valor = sel.value;
  sel.replaceChildren();
  if (estado) estado.tipos.forEach((tp) => sel.append(new Option(grupo(tp.clave), tp.clave)));
  if (valor) sel.value = valor;
}

// ------------------------------------------------------------------ comunicación
async function api(ruta, datos, opciones = {}) {
  const r = await fetch(ruta, {
    method: datos === undefined && !opciones.cuerpo ? "GET" : "POST",
    headers: Object.assign({ "X-Ficha": FICHA }, opciones.cabeceras || {}),
    body: opciones.cuerpo || (datos === undefined ? undefined : JSON.stringify(datos)),
  });
  const json = await r.json();
  if (!r.ok) throw new Error(json.error || "Error");
  return json;
}

function el(etiqueta, clase, texto) {
  const n = document.createElement(etiqueta);
  if (clase) n.className = clase;
  if (texto !== undefined) n.textContent = texto;
  return n;
}

function boton(clase, texto, alHacer) {
  const b = el("button", clase, texto);
  b.type = "button";
  b.addEventListener("click", alHacer);
  return b;
}

function mostrarError(mensaje) { $("error").textContent = mensaje || ""; }

async function refrescar() {
  if (pidiendo) return;
  pidiendo = true;
  try {
    estado = await api("/api/estado");
    const cambio = idioma !== estado.idioma;
    idioma = estado.idioma;
    if (cambio || !$("nuevo-tipo").options.length) aplicarTextos();
    pintar();
  } catch (e) {
    mostrarError(t("perdida"));
  } finally {
    pidiendo = false;
  }
}

async function accion(ruta, datos) {
  mostrarError("");
  try {
    await api(ruta, datos);
  } catch (e) {
    mostrarError(e.message);
  }
  await refrescar();
}

// ------------------------------------------------------------------ pintar
function pintar() {
  const s = estado;
  document.documentElement.style.fontSize = s.tam_letra + "px";
  const ocr = $("ocr");
  ocr.dataset.tono = s.ocr ? "bien" : "mal";
  const lista = (s.idiomas || "spa").split("+").map((i) => t({ spa: "es", eng: "en", fra: "fr" }[i] || i));
  const idiomas = lista.length > 1 ? lista.slice(0, -1).join(", ") + " " + t("y") + " " + lista[lista.length - 1] : lista[0];
  ocr.textContent = s.ocr ? t("ocr_listo", { idiomas }) : t("ocr_no");
  pintarArchivos(s);
  const enRevision = ["revision", "anonimizando", "profundizando"].includes(s.fase) || (s.fase === "error" && s.datos.length);
  if (!enRevision || s.fase === "profundizando") { abiertos.clear(); zonas.clear(); }
  $("vacio").hidden = enRevision || s.fase === "terminado";
  $("revision").hidden = !enRevision;
  $("resultado").hidden = s.fase !== "terminado";
  $("t-datos").textContent = s.fase === "terminado" ? t("resultado_titulo") : t("datos_titulo");
  if (enRevision) pintarDatos(s);
  if (s.fase === "terminado") pintarResultado(s);
  pintarAccion(s);
  pintarRestaurar(s);
  pintarExcluidos(s);
}

function pintarArchivos(s) {
  const lista = $("lista");
  lista.replaceChildren();
  s.archivos.forEach((a, i) => {
    const li = el("li");
    li.append(el("span", "nombre", a.nombre));
    const quitar = boton("btn-texto", t("quitar"), () => accion("/api/quitar", { indice: i }));
    quitar.setAttribute("aria-label", t("quitar") + " " + a.nombre);
    quitar.disabled = s.ocupado;
    li.append(quitar);
    const carpeta = a.carpeta === "arrastrado a la ventana" ? t("arrastrado") : a.carpeta;
    li.append(el("span", "detalle", `${a.tipo}, ${a.kb} KB, ${carpeta}`));
    lista.append(li);
  });
  $("vaciar").hidden = s.archivos.length < 2 || s.ocupado;
  if (s.archivos.length) $("soltar").dataset.compacta = ""; else delete $("soltar").dataset.compacta;
}

function pintarDatos(s) {
  document.querySelectorAll('input[name="nivel"]').forEach((r) => { r.checked = r.value === s.nivel; r.disabled = s.ocupado; });
  $("nivel-ayuda").textContent = t("nivel_ayuda_" + s.nivel);
  const tabla = $("tabla");
  const foco = document.activeElement && document.activeElement.dataset.id;
  tabla.replaceChildren();
  const grupos = new Map();
  s.datos.forEach((d) => { if (!grupos.has(d.clave)) grupos.set(d.clave, []); grupos.get(d.clave).push(d); });
  grupos.forEach((filas, clave) => {
    const g = el("div", "grupo");
    g.append(el("p", "grupo-titulo", `${grupo(clave)} (${filas.length})`));
    filas.forEach((d) => g.append(fila(d, s)));
    tabla.append(g);
  });
  if (foco) { const v = tabla.querySelector(`[data-id="${foco}"]`); if (v) v.focus(); }
  const activos = s.datos.filter((d) => d.activo).length;
  $("contador").textContent = s.datos.length ? t("contador", { a: activos, b: s.datos.length }) : "";
  const resumen = [...grupos].map(([clave, filas]) => `${grupo(clave).toLowerCase()} ${filas.length}`);
  $("resumen").textContent = resumen.length ? t("encontrado", { lista: resumen.join(", ") }) : "";
  document.querySelectorAll('input[name="estilo"]').forEach((r) => { r.checked = r.value === s.estilo; r.disabled = s.ocupado; });
  $("pdfimg").checked = s.pdf_de_imagenes;
  $("word").checked = s.word_editable;
  if (s.nivel === "ia") $("clave").checked = true;
  $("casilla-img").hidden = !s.profunda;
  $("tapar-img").checked = s.tachar_imagenes;
  $("profunda").textContent = s.profunda ? t("profunda_repetir") : t("profunda");
  $("profunda").disabled = s.ocupado;
  pintarGuia(s);
  if (!s.datos.length) tabla.append(el("p", "vacio", "—"));
}

function fila(d, s) {
  const caja = el("div", "fila-caja");
  const f = el("div", "fila");
  if (!d.activo) f.dataset.apagada = "";
  const sw = boton("interruptor", "", () => accion("/api/marcar", { id: d.id, activo: !d.activo }));
  sw.setAttribute("role", "switch");
  sw.setAttribute("aria-checked", String(d.activo));
  sw.setAttribute("aria-label", t("tachar", { v: d.valor }));
  sw.dataset.id = d.id;
  sw.disabled = s.ocupado;
  const valor = el("span", "valor", d.valor);
  if (d.dudoso) { valor.append(" "); valor.append(el("span", "posible", t("posible"))); }
  const acciones = el("span", "fila-acciones");
  const ver = boton("btn-texto", abiertos.has(d.id) ? t("ocultar") : t("ver_donde"), () => {
    if (abiertos.has(d.id)) abiertos.delete(d.id); else abiertos.add(d.id);
    pintarDatos(estado);
  });
  ver.setAttribute("aria-expanded", String(abiertos.has(d.id)));
  const nunca = boton("btn-texto", t("nunca"), () => {
    if (confirm(t("nunca_confirmar", { v: d.valor }))) accion("/api/excluir", { id: d.id });
  });
  nunca.setAttribute("aria-label", t("nunca_aria", { v: d.valor }));
  nunca.disabled = s.ocupado || !d.activo;
  acciones.append(ver, nunca);
  f.append(sw, valor, el("span", "etiqueta", d.activo ? d.etiqueta : t("se_deja")), acciones);
  caja.append(f);
  if (abiertos.has(d.id)) {
    if (!zonas.has(d.id)) zonas.set(d.id, contexto(d));
    caja.append(zonas.get(d.id));
  }
  return caja;
}

function contexto(d) {
  const zona = el("div", "contexto", t("cargando"));
  api(`/api/contexto?id=${d.id}`).then((r) => {
    zona.replaceChildren();
    if (!r.ocurrencias.length) { zona.append(el("p", "nota", t("sin_ocurrencias"))); return; }
    r.ocurrencias.forEach((o) => {
      const p = el("p", "frase");
      const donde = o.pagina === null ? o.archivo : `${o.archivo}, ${t("pagina", { n: o.pagina + 1 })}`;
      p.append(el("span", "donde", donde + ": "), document.createTextNode(o.antes), el("mark", "", o.dato),
        document.createTextNode(o.despues));
      zona.append(p);
      if (o.pagina !== null) {
        const ver = boton("btn-texto", t("ver_pagina"), () => {
          const img = el("img", "vista");
          img.alt = donde;
          img.src = `/api/vista?id=${d.id}&i=${o.indice}&p=${o.pagina}&t=${encodeURIComponent(FICHA)}`;
          ver.replaceWith(img);
        });
        zona.append(ver);
      }
    });
  }).catch((e) => { zona.textContent = e.message; });
  return zona;
}

function pintarGuia(s) {
  $("guia").hidden = !s.profunda;
  if (!s.profunda) return;
  const ol = $("guia-lista");
  ol.replaceChildren();
  const conDatos = s.guia.filter((g) => g.encontrados);
  $("guia-resumen").textContent = conDatos.length ? "(" + conDatos.map((g) => g.letra).join(", ") + ")" : "";
  s.guia.forEach((g) => {
    const li = el("li");
    li.append(el("span", "guia-letra", g.letra), el("span", "guia-titulo", g.titulo));
    let cuenta;
    if (g.encontrados === null) {
      cuenta = el("span", "guia-cuenta", t("a_ojo"));
    } else if (g.encontrados === 0) {
      cuenta = el("span", "guia-cuenta", t("nada"));
      cuenta.dataset.vacio = "";
    } else {
      cuenta = el("span", "guia-cuenta", t("se_tachan", { a: g.tachados, b: g.encontrados }) +
        (g.posibles ? t("posibles", { n: g.posibles }) : ""));
    }
    li.append(cuenta, el("span", "guia-base", g.base), el("span", "guia-que", g.que));
    ol.append(li);
  });
}

function pintarResultado(s) {
  const r = s.resumen;
  const ul = $("resultados");
  ul.replaceChildren();
  $("contador").textContent = "";
  r.documentos.forEach((d) => {
    const li = el("li");
    li.append(el("span", "nombre", d.origen));
    li.append(el("span", "salida", t("resultado", { s: d.salidas.join(", ") })));
    const hecho = el("span", "hecho");
    const partes = [t("reemplazos", { n: d.reemplazos })];
    if (d.paginas) partes.push(t("buscable", { a: d.con_texto, b: d.paginas - d.en_blanco }));
    if (d.rostros || d.firmas) partes.push(t("visuales", { r: d.rostros, f: d.firmas }));
    hecho.append(document.createTextNode(partes.join(", ") + ". "));
    hecho.append(d.residuos === 0 ? el("span", "bien", t("sin_residuos")) : el("span", "mal", t("con_residuos", { n: d.residuos })));
    li.append(hecho);
    d.avisos.forEach((a) => li.append(el("span", "mal", a)));
    ul.append(li);
  });
  r.errores.forEach((e) => { const li = el("li"); li.append(el("span", "mal", t("no_procesado", { e }))); ul.append(li); });
  $("ruta").textContent = r.carpeta || "";
  $("ia-siguiente").hidden = !(r.clave && r.documentos.length);
}

function pintarAccion(s) {
  const btn = $("principal"), texto = btn.querySelector(".texto"), sec = $("secundaria");
  const n = s.archivos.length;
  btn.dataset.estado = s.ocupado ? "cargando" : "";
  const barra = $("progreso");
  barra.hidden = !s.ocupado;
  if (s.fraccion === null || s.fraccion === undefined) {
    delete barra.dataset.medida;
    barra.firstElementChild.style.transform = "";
  } else {
    barra.dataset.medida = "";
    barra.firstElementChild.style.transform = `scaleX(${s.fraccion})`;
  }
  $("detener").hidden = !s.ocupado;
  sec.hidden = true;
  let titulo = "", principal = "", deshabilitado = false;
  const docs = s.resumen && s.resumen.documentos ? s.resumen.documentos.length : 0;
  if (s.ocupado) {
    titulo = s.mensaje || t("buscar");
    if (s.fraccion !== null && s.fraccion !== undefined) titulo += `. ${Math.floor(s.fraccion * 100)} %`;
    if (s.restante) titulo += s.restante < 90 ? t("falta_poco") : t("faltan", { n: Math.round(s.restante / 60) });
    principal = texto.textContent;
  } else if (s.fase === "terminado" && docs === 0) {
    titulo = t("ninguno");
    principal = t("otro");
  } else if (s.fase === "terminado") {
    titulo = t("hechos", { n: docs, s: plural(docs) });
    principal = t("abrir");
    sec.hidden = false;
    sec.textContent = t("otro");
  } else if (s.fase === "revision" || (s.fase === "error" && s.datos.length)) {
    const activos = s.datos.filter((d) => d.activo).length;
    titulo = t("por_tachar", { a: activos, s1: plural(activos), n, s2: plural(n) });
    principal = t("anonimizar_n", { n, s: plural(n) });
  } else {
    titulo = n ? t("en_lista", { n, s: plural(n) }) : t("agregue");
    principal = t("buscar");
    deshabilitado = n === 0;
  }
  $("estado").textContent = titulo;
  if (s.error) mostrarError(s.error);
  else if (s.aviso && !s.ocupado && s.fase === "revision") $("estado").textContent = s.aviso;
  texto.textContent = principal;
  btn.setAttribute("aria-disabled", String(s.ocupado || deshabilitado));
  if (s.resumen && s.resumen.avisos && s.resumen.avisos.length && s.fase === "revision" && !s.error) {
    mostrarError(t("avisos", { a: s.resumen.avisos.join(" | ") }));
  }
  ["elegir", "carpeta"].forEach((id) => { $(id).disabled = s.ocupado; });
}

function pintarRestaurar(s) {
  $("rest-clave").textContent = s.tabla_cargada ? t("rest_clave_cargada") : (s.tabla ? t("rest_clave_sesion") : t("rest_sin_clave"));
  $("rest-clave").dataset.tono = s.tabla ? "bien" : "mal";
  $("olvidar-clave").hidden = !s.tabla_cargada;
}

function pintarExcluidos(s) {
  const ul = $("excl-lista");
  ul.replaceChildren();
  if (!s.excluidos.length) { ul.append(el("li", "nota", t("excl_vacio"))); return; }
  s.excluidos.forEach((v) => {
    const li = el("li");
    li.append(el("span", "nombre", v));
    const b = boton("btn-texto", t("excl_quitar"), () => accion("/api/excluidos_quitar", { valor: v }));
    b.setAttribute("aria-label", t("excl_quitar") + ": " + v);
    li.append(b);
    ul.append(li);
  });
}

// ------------------------------------------------------------------ acciones
async function principal() {
  const b = $("principal");
  if (b.getAttribute("aria-disabled") === "true" || !estado) return;
  if (estado.fase === "terminado") {
    return accion(estado.resumen.documentos.length ? "/api/abrir" : "/api/nuevo", {});
  }
  if (estado.fase === "revision" || (estado.fase === "error" && estado.datos.length)) {
    const clave = $("clave").checked;
    if (clave && estado.nivel !== "ia" && !confirm(t("clave_confirmar"))) return;
    return accion("/api/anonimizar", { clave });
  }
  return accion("/api/analizar", {});
}

async function subir(archivos) {
  mostrarError("");
  for (const f of archivos) {
    try {
      await api("/api/subir", undefined, { cuerpo: f, cabeceras: { "X-Nombre": encodeURIComponent(f.name) } });
    } catch (e) {
      mostrarError(e.message);
    }
  }
  await refrescar();
}

function cambiarPestana(nueva) {
  pestana = nueva;
  ["anon", "rest", "excl"].forEach((p) => {
    $("p-" + p).hidden = p !== nueva;
    $("tab-" + p).setAttribute("aria-selected", String(p === nueva));
    $("tab-" + p).tabIndex = p === nueva ? 0 : -1;
  });
  $("barra-accion").hidden = nueva !== "anon";
}

async function restaurar() {
  const b = $("rest-boton");
  if (b.dataset.estado === "cargando") return;
  b.dataset.estado = "cargando";
  try {
    const r = await api("/api/restaurar", { texto: $("rest-entrada").value });
    $("rest-salida").value = r.texto;
    $("rest-estado").textContent = t("rest_cambios", { n: r.cambios });
  } catch (e) {
    $("rest-estado").textContent = e.message;
  } finally {
    b.dataset.estado = "";
  }
}

async function copiar(texto, aviso) {
  try {
    await navigator.clipboard.writeText(texto);
    aviso(true);
  } catch (e) {
    aviso(false);
  }
}

function preparar() {
  $("principal").addEventListener("click", principal);
  $("secundaria").addEventListener("click", () => accion("/api/nuevo", {}));
  $("detener").addEventListener("click", () => accion("/api/cancelar", {}));
  $("elegir").addEventListener("click", () => accion("/api/elegir", { tipo: "archivos" }));
  $("carpeta").addEventListener("click", () => accion("/api/elegir", { tipo: "carpeta" }));
  $("vaciar").addEventListener("click", () => accion("/api/vaciar", {}));
  $("profunda").addEventListener("click", () => accion("/api/profunda", {}));
  $("tapar-img").addEventListener("change", (e) => accion("/api/imagenes", { activo: e.target.checked }));
  $("menos").addEventListener("click", () => accion("/api/preferencias", { tam_letra: estado.tam_letra - 2 }));
  $("mas").addEventListener("click", () => accion("/api/preferencias", { tam_letra: estado.tam_letra + 2 }));
  $("pdfimg").addEventListener("change", (e) => accion("/api/preferencias", { pdf_de_imagenes: e.target.checked }));
  $("word").addEventListener("change", (e) => accion("/api/preferencias", { word_editable: e.target.checked }));
  document.querySelectorAll("[data-idioma]").forEach((b) =>
    b.addEventListener("click", () => accion("/api/idioma", { idioma: b.dataset.idioma })));
  document.querySelectorAll('input[name="estilo"]').forEach((r) =>
    r.addEventListener("change", () => accion("/api/estilo", { estilo: r.value })));
  document.querySelectorAll('input[name="nivel"]').forEach((r) =>
    r.addEventListener("change", () => accion("/api/nivel", { nivel: r.value })));
  ["anon", "rest", "excl"].forEach((p, i, todas) => {
    const tab = $("tab-" + p);
    tab.addEventListener("click", () => cambiarPestana(p));
    tab.addEventListener("keydown", (e) => {
      const paso = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      if (!paso) return;
      const sig = todas[(i + paso + todas.length) % todas.length];
      cambiarPestana(sig);
      $("tab-" + sig).focus();
    });
  });
  $("agregar").addEventListener("submit", (e) => {
    e.preventDefault();
    const texto = $("nuevo").value.trim();
    if (!texto) return;
    $("nuevo").value = "";
    accion("/api/agregar", { texto, tipo: $("nuevo-tipo").value });
  });
  $("excl-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const valor = $("excl-nuevo").value.trim();
    if (!valor) return;
    $("excl-nuevo").value = "";
    accion("/api/excluidos_agregar", { valor });
  });
  $("copiar").addEventListener("click", () => copiar($("ruta").textContent, (ok) => {
    if (ok) $("estado").textContent = t("ruta_copiada"); else mostrarError(t("no_copia"));
  }));
  $("rest-boton").addEventListener("click", restaurar);
  $("rest-copiar").addEventListener("click", () => copiar($("rest-salida").value, (ok) => {
    $("rest-estado").textContent = ok ? t("rest_copiado") : t("no_copia");
  }));
  $("archivo-clave").addEventListener("change", async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    try {
      await api("/api/clave", undefined, { cuerpo: f });
      $("rest-estado").textContent = "";
    } catch (err) {
      $("rest-estado").textContent = err.message;
    }
    e.target.value = "";
    refrescar();
  });
  $("olvidar-clave").addEventListener("click", () => accion("/api/olvidar_clave", {}));
  $("rest-archivo").addEventListener("change", async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    try {
      const r = await api("/api/restaurar_archivo", undefined, { cuerpo: f, cabeceras: { "X-Nombre": encodeURIComponent(f.name) } });
      $("rest-archivo-estado").textContent = t("rest_archivo_listo", { ruta: r.ruta, n: r.cambios });
      $("rest-abrir").hidden = false;
    } catch (err) {
      $("rest-archivo-estado").textContent = err.message;
    }
    e.target.value = "";
  });
  $("rest-abrir").addEventListener("click", () => accion("/api/abrir_restaurados", {}));
  const zona = $("soltar");
  ["dragenter", "dragover"].forEach((ev) => document.addEventListener(ev, (e) => { e.preventDefault(); zona.dataset.encima = ""; }));
  ["dragleave", "drop"].forEach((ev) => document.addEventListener(ev, (e) => {
    e.preventDefault();
    if (ev === "drop" || e.target === document.documentElement) delete zona.dataset.encima;
  }));
  document.addEventListener("drop", (e) => {
    delete zona.dataset.encima;
    if (pestana !== "anon" || (estado && estado.ocupado)) return;
    if (e.dataTransfer && e.dataTransfer.files.length) subir([...e.dataTransfer.files]);
  });
  aplicarTextos();
  fetch("marca.json").then((r) => (r.ok ? r.json() : {})).then((m) => {
    marcaPropia = m || {};
    if (marcaPropia.alt) document.querySelector(".marca-logo").alt = marcaPropia.alt;
    aplicarTextos();
  }).catch(() => { marcaPropia = {}; });  // sin marca propia legible queda la neutra
  refrescar();
  setInterval(() => { if (estado && estado.ocupado) refrescar(); }, 700);
  setInterval(() => { if (!estado || !estado.ocupado) refrescar(); }, 8000);
}

document.addEventListener("DOMContentLoaded", preparar);

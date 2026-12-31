'use strict';
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const audio = $('#audio'), quieto = matchMedia('(prefers-reduced-motion: reduce)').matches;

/* idioma: los textos estan en espanol; ingles.js y la carpeta idiomas traen las traducciones. Lo que falte en una sale en ingles */
const conPunto = () => AJUSTES.idioma === 'en' || AJUSTES.idioma === 'hi';      // decimales con punto
function T(s, datos) {
  if (AJUSTES.idioma !== 'es' && s) {
    const [textos, moldes] = IDIOMAS[AJUSTES.idioma] || IDIOMAS.en, i = EN[s] == null ? EN_PATRONES.findIndex(([x]) => x.test(s)) : -1;
    if (textos[s] == null && i < 0) (window.SIN_TRADUCIR ||= new Set()).add(s);
    s = textos[s] ?? EN[s] ?? (i < 0 ? s : s.replace(EN_PATRONES[i][0], (_, ...g) => moldes[i].replace(/\$(\d)/g, (_, n) => T(g[n - 1]))));
  }
  return datos ? s.replace(/\{(\w+)\}/g, (_, k) => datos[k]) : s;
}
const decimal = n => { const t = n.toFixed(1).replace('.0', ''); return conPunto() ? t : t.replace('.', ','); };
const FIJOS = [];     // textos escritos en index.html
{ const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); while (w.nextNode()) { const n = w.currentNode, t = n.data.trim(); if (t && /[a-záéíóú]{2}/i.test(t) && !n.parentElement.closest('[translate=no],script')) FIJOS.push([v => n.data = n.data.replace(n.data.trim(), () => v), t]); }
  for (const e of document.querySelectorAll('[placeholder],[title],[aria-label]')) for (const a of ['placeholder', 'title', 'aria-label']) if (e.getAttribute(a)) { const t = e.getAttribute(a); FIJOS.push([v => e.setAttribute(a, v), t]); } }
const traducirFijos = () => FIJOS.forEach(([poner, t]) => poner(T(t)));
traducirFijos();

/* colores del tema para lo que se dibuja */
let MANGO, ROSA, COLOR = {};
function leerColores() {
  const c = getComputedStyle(document.documentElement), v = n => c.getPropertyValue('--' + n).trim();
  MANGO = v('onda-a'); ROSA = v('onda-b'); COLOR = {musica: v('onda-c'), corte: v('corte'), fuera: v('fuera'), linea: v('borde'), tenue: v('tenue'), avance: v('texto')};
  $('meta[name=theme-color]').content = v('hondo');
}
leerColores();
const est = {funciones: [], modo: 'inventar', applio: null, voces: [], guardadas: [], guardada: null, ref: null, conv: null, sep: null, tarea: 'voz', modelos: [], ent: [], entreno: null,  res: [], nuevos: [], trabajo: null, sonando: null, previo: {}};

const el = (tag, props = {}, ...hijos) => { const e = Object.assign(document.createElement(tag), props); e.append(...hijos); return e; };
const memoria = { leer() { try { return JSON.parse(localStorage.voxforma || localStorage.timbre || '{}'); } catch { return {}; } },
  poner(d) { try { localStorage.voxforma = JSON.stringify({...this.leer(), ...d}); } catch {} } };
const reloj = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;

async function api(ruta, op = {}) {
  if (op.json) op = {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(op.json)};
  let r;
  try { r = await fetch('/api/' + ruta, op); } catch { throw Error(T('Voxforma está cerrado. Ábrelo otra vez desde el acceso directo.')); }
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(T(d.error) || T('Algo falló. Inténtalo de nuevo.'));
  return d;
}

/* avisos */
const avisos = {};
function avisar(clave, texto, nota) {
  if ((avisos[clave] || {}).texto === texto) return;
  avisos[clave] = {texto, nota};
  $('#avisos').replaceChildren(...Object.entries(avisos).filter(([, a]) => a.texto).map(([k, a]) => el('div', {className: a.nota ? 'nota' : ''},
    el('span', {textContent: a.texto}), a.nota ? '' : el('button', {type: 'button', className: 'suave', textContent: T('Cerrar'), onclick: () => avisar(k, null)}))));
}
const intentar = f => async (...x) => { try { avisar('error', null); await f(...x); } catch (e) { avisar('error', e.message); } };

/* dibujo de ondas */
function lienzo(c) {
  const d = (devicePixelRatio || 1) * AJUSTES.texto, w = c.clientWidth, h = c.clientHeight;
  if (c.width !== Math.round(w * d) || c.height !== Math.round(h * d)) { c.width = Math.round(w * d); c.height = Math.round(h * d); }
  const g = c.getContext('2d'); g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, w, h);
  return [g, w, h];
}
function barras(g, w, h, picos, paso, color) {
  const n = Math.max(1, Math.floor(w / paso));
  g.lineWidth = paso * .58; g.lineCap = 'round';
  for (let i = 0; i < n; i++) {
    const a = Math.floor(i * picos.length / n), b = Math.max(a + 1, Math.floor((i + 1) * picos.length / n));
    let p = 0; for (let k = a; k < b; k++) p = Math.max(p, picos[k]);
    const x = (i + .5) * paso, y = Math.max(.5, p * (h - paso) / 2);
    g.strokeStyle = color(i / n); g.beginPath(); g.moveTo(x, h / 2 - y); g.lineTo(x, h / 2 + y); g.stroke();
  }
}
const mezcla = t => { t = Math.min(1, Math.max(0, (t - .3) / .4)); return `rgb(${[1, 3, 5].map(i => Math.round(parseInt(MANGO.slice(i, i + 2), 16) * (1 - t) + parseInt(ROSA.slice(i, i + 2), 16) * t))})`; };

/* cinta: mango = voz de partida, rosa = voz de Applio */
const semilla = Array.from({length: 160}, (_, i) => Math.abs(Math.sin(i * .37) * .5 + Math.sin(i * 1.13) * .3 + Math.sin(i * 2.9) * .2));
let fase = 0, paso1 = 0;
function cinta(t) {
  const activo = !!est.trabajo;
  if (activo && !quieto) { fase += (t - paso1) / 420; requestAnimationFrame(cinta); }
  paso1 = t;
  const [g, w, h] = lienzo($('#cinta')), tr = est.trabajo;
  const hecho = tr && tr.total ? tr.hecho / tr.total : null;
  const picos = semilla.map((v, i) => activo ? (.25 + .75 * Math.abs(Math.sin(i * .21 - fase) * Math.cos(i * .083 + fase * .6))) * (.4 + .6 * v) : .12 + .7 * v * Math.sin(Math.PI * i / 160));
  const conRosa = est.modo === 'entrenar' ? true : est.applio || est.modo === 'convertir';
  g.globalAlpha = activo ? 1 : .85;
  if (est.modo === 'separar') for (const [y, color] of [[0, MANGO], [h / 2, ROSA]]) { // mitad voz, mitad musica
    g.save(); g.beginPath(); g.rect(0, y, w, h / 2 - 1.5); g.clip(); barras(g, w, h, picos, 7, () => color); g.restore(); }
  else barras(g, w, h, picos, 7, x => conRosa ? mezcla(x) : MANGO);
  if (hecho) { g.globalAlpha = .9; g.fillStyle = COLOR.avance; g.fillRect(0, h - 2, w * hecho, 2); }
}
const pintarCinta = () => requestAnimationFrame(t => { paso1 = t; cinta(t); });

/* receta */
function receta() {
  const v = est.voces.find(v => v.id === est.applio), g = est.guardadas.find(g => g.id === est.guardada), t = est.trabajo;
  if (t) {
    const ver = t.paso ? T('Paso {a} de {b}. ', {a: t.paso[0], b: t.paso[1]}) : t.version ? T('Versión {a} de {b}. ', {a: t.version[0], b: t.version[1]}) : '', ent = t.muestra, parte = ent ? ` (${Math.floor(t.hecho / t.total * 100)} %)` : t.total > 1 ? T(t.etapa.startsWith('Descargando') ? ' ({a} de {b} MB)' : ' ({a} de {b} partes)', {a: t.hecho, b: t.total}) : '', au = t.audio ? T('Audio {a} de {b}. ', {a: t.audio[0], b: t.audio[1]}) : '';
    $('#de').textContent = au + ver + T(t.etapa) + parte; $('#a').textContent = t.quedan != null ? (t.quedan < 60 ? T('Queda menos de un minuto') : t.quedan < 5400 ? T('Quedan unos {n} minutos', {n: Math.round(t.quedan / 60)}) : T('Quedan unas {n} horas', {n: decimal(t.quedan / 3600)})) : reloj(t.segundos);
  } else {
    $('#de').textContent = est.modo === 'inventar' ? T('Voz inventada') : est.modo === 'clonar' ? (g ? g.nombre : est.ref ? T('Voz de {n}', {n: est.ref.nombre}) : T('Voz clonada')) : est.conv ? est.conv.nombre : T('Tu audio');
    if (est.modo === 'separar') $('#de').textContent = est.sep ? est.sep.nombre : T('Tu audio');
    if (est.modo === 'entrenar') $('#de').textContent = est.ent.length ? T('Tus audios') : T('Añade audios de la voz');
    $('#a').textContent = est.modo === 'entrenar' ? $('#nombre-ent').value.trim() || T('Voz nueva') : est.modo === 'separar' ? T((TAREAS[est.tarea] || [''])[0]) : v ? (conMusica() ? T('{n} con música', {n: v.nombre}) : v.nombre) : est.modo === 'convertir' ? T('Elige una voz') : '';
  }
  document.body.classList.toggle('trabajando', !!t);
  if (!seguro) $('#generar').textContent = t ? T('Cancelar') : {convertir: T('Convertir audio'), separar: T('Separar audio'), entrenar: preparadoVale() ? T('Entrenar voz') : T('Preparar audio')}[est.modo] || T('Generar audio');
}

/* modo */
function modo(m, quedarse) {
  est.modo = m; memoria.poner({modo: m}); if (!quedarse) $('.cuerpo').scrollTop = 0;
  $$('nav button').forEach(b => b.setAttribute('aria-current', b.dataset.modo === m));
  $$('[data-en]').forEach(s => s.hidden = !s.dataset.en.split(' ').includes(m));
  $('#caja-applio').hidden ||= !hay('convertir');
  $('#pregunta-applio').textContent = m === 'convertir' ? T('¿A qué voz?') : T('¿Cambiarla por una de tus voces?');
  pintarApplio(); pintarMusica(); pintarEntreno(); pintarCinta(); if (m === 'clonar') pintarCorte();
}
/* ayudas: al dejar el cursor encima, o al llegar con el teclado, sale una ventanita que dice para que sirve */
const AYUDAS = {
  'label:has(> #idioma)': 'El idioma en que está escrito el texto. Si no coincide, la voz lo lee con mal acento.',
  'label:has(> #ini)': 'Dónde empieza el trozo que se copia. También puedes arrastrar los bordes en la onda.',
  '#reusar-ent': 'Vuelve a poner el mismo audio, ya limpio y recortado, para entrenar con otro nivel. La voz que ya tienes se conserva.',
  '#escuchar': 'Voxforma escucha el fragmento y escribe lo que dice, en su idioma. Revísalo: si algo no se entendía bien, corrígelo a mano.',
  'label:has(> #fin)': 'Dónde termina el trozo que se copia. También puedes arrastrar los bordes en la onda.',
  '#caja-modelo': 'Cada modelo separa de forma un poco distinta. Si con uno queda música en la voz, prueba con el otro.',
  'label:has([name=calidad][value=rapida])': 'Da menos vueltas a tus audios. Sirve para saber pronto si el audio vale la pena.',
  '#tarda': 'Una época es una vuelta completa a todo tu audio. Al terminar, el número se añade al nombre de la voz, por ejemplo Ana_200e.',
  'label:has([name=calidad][value=normal])': 'El equilibrio entre tiempo y parecido. Es lo que conviene casi siempre.',
  'label:has([name=calidad][value=maxima])': 'Da más vueltas y tarda más. Se aprovecha con audio limpio y de más de 10 minutos.',
  '#oir-muestra': 'Pone una frase dicha con la voz tal como está ahora. El entrenamiento no se para.',
  '#terminar': 'Deja de entrenar y guarda la voz como está en este momento.',
  'label:has([name=ajuste][value=igual])': 'La voz nueva canta o habla a la misma altura que la original.',
  'label:has([name=ajuste][value=grave])': 'Hace la voz más grave. Úsalo si la original es aguda, de mujer por ejemplo, y la elegida es grave.',
  'label:has([name=ajuste][value=aguda])': 'Hace la voz más aguda. Úsalo si la original es grave, de hombre por ejemplo, y la elegida es aguda.',
  '#caja-semitonos': 'Mueve la altura paso a paso. Cada paso es una tecla del piano, y 12 son una octava. Hacia la derecha, más aguda.',
  'label:has([name=formantes][value=\'1\'])': 'Hace que la voz suene más femenina, con las mismas notas.',
  'label:has([name=formantes][value=\'-1\'])': 'Hace que la voz suene más masculina, con las mismas notas.',
  '#caja-fuerza .deslizador': 'Cuánto se nota el cambio hacia mujer o hombre. Alrededor del 40 % suena natural.',
  '.deslizador:has(#parecido)': 'Cuánto se imita el timbre y el acento de la voz elegida. Más alto se parece más, pero puede sonar metálico o con fallos.',
  '.deslizador:has(#proteccion)': 'Cambia un poco los sonidos sin nota, como la s, la f o la respiración. Bájala si salen raros o cortados. El efecto es muy pequeño: lo normal es no notarlo.',
  '.deslizador:has(#volumen)': 'Al 100 % la voz sale pareja, sin grandes cambios de volumen. Más bajo sigue mejor los susurros y los gritos del original.',
  'label:has(> #metodo)': 'Cómo se averigua la nota de cada momento. Si la voz se quiebra o desafina en algún punto, prueba con otra.',
  'label:has(> #limpiar)': 'Quita el soplido de fondo de la voz ya cambiada. Márcalo solo si lo oyes, porque puede apagar un poco la voz.',
  'label:has(> #dividir)': 'Corta el audio en los silencios y cambia cada trozo por separado. Ayuda en grabaciones largas; en canciones no hace falta.',
  'label:has(> #autotune)': 'Lleva cada nota a la más cercana del piano, como el Auto-Tune. En una voz hablada suena a robot.'
};
const pista = (e, texto) => { e.dataset.pista = texto; return e; };
for (const [donde, texto] of Object.entries(AYUDAS)) { const e = $(donde); if (e) pista(e, texto); }
const globo = $('#globo'); let espera = 0, deQuien = null;
function quitarGlobo() { clearTimeout(espera); if (!deQuien) return; deQuien = null; if (globo.matches(':popover-open')) globo.hidePopover(); }
function ponerGlobo(e, tarda) {
  if (e === deQuien) return; quitarGlobo(); deQuien = e;
  espera = setTimeout(() => {
    if (!e.isConnected) return; globo.textContent = T(e.dataset.pista); globo.showPopover();
    const r = e.getBoundingClientRect(), g = globo.getBoundingClientRect(), abajo = r.bottom + 8;
    globo.style.left = Math.max(8, Math.min(r.left, innerWidth - g.width - 8)) + 'px';
    globo.style.top = (abajo + g.height < innerHeight - 8 ? abajo : Math.max(8, r.top - g.height - 8)) + 'px';
  }, tarda);
}
document.addEventListener('pointerover', ev => { if (ev.pointerType === 'touch') return; const e = ev.target.closest('[data-pista]'); e ? ponerGlobo(e, 400) : quitarGlobo(); });
document.addEventListener('focusin', ev => { const e = ev.target.matches(':focus-visible') && ev.target.closest('[data-pista]'); e ? ponerGlobo(e, 100) : quitarGlobo(); });
for (const t of ['pointerdown', 'wheel', 'scroll']) document.addEventListener(t, quitarGlobo, {capture: true, passive: true});
document.addEventListener('keydown', ev => { if (ev.key === 'Escape') quitarGlobo(); });
document.documentElement.addEventListener('pointerleave', quitarGlobo);

/* funciones: las que se quitaron en Ajustes no salen en ningun sitio */
const TODAS = ['inventar', 'clonar', 'convertir', 'separar', 'entrenar'], hay = f => est.funciones.includes(f);
function ponerFunciones(lista) {
  if (lista.join() === est.funciones.join()) return false;
  est.funciones = lista;
  $$('nav button').forEach(b => b.hidden = !hay(b.dataset.modo));
  if (!hay('convertir')) est.applio = null;
  modo(hay(est.modo) ? est.modo : lista[0] || est.modo, true);
  return true;
}
const NOMBRES = {inventar: 'Inventar', clonar: 'Clonar', convertir: 'Convertir', separar: 'Separar', entrenar: 'Entrenar'};
const peso = b => { const [g, m] = {fr: ['Go', 'Mo'], ru: ['ГБ', 'МБ']}[AJUSTES.idioma] || ['GB', 'MB']; return b >= 1e9 ? `${decimal(b / 1e9)} ${g}` : `${Math.round(b / 1e6)} ${m}`; };
let bajando = null;      // {funcion, activa, hecho, total, error}: lo que se esta anadiendo, o lo que quedo a medias
async function pintarFunciones() {
  const lista = await api('funciones'), quedan = lista.filter(f => f.instalada).length, ocupado = bajando && bajando.activa;
  $('#funciones').replaceChildren(...lista.map(f => {
    const n = T(NOMBRES[f.id]), mia = bajando && bajando.funcion === f.id && !f.instalada, dice = el('small'), li = el('li', {}, el('span', {textContent: n}), dice);
    const boton = (texto, ayuda) => { const b = el('button', {type: 'button', className: 'suave', textContent: T(texto)}); b.setAttribute('aria-label', T(ayuda, {n})); li.append(b); return b; };
    const anadir = async () => { try { decirFunciones(''); await api('funciones/' + f.id, {method: 'POST'}); await mirar(); await pintarFunciones(); } catch (e) { decirFunciones(e.message); } };
    const dejar = async () => { try { await api('cancelar-descarga', {method: 'POST'}); decirFunciones(''); } catch (e) { decirFunciones(e.message); } await mirar(); await pintarFunciones(); };
    if (f.instalada) {
      dice.textContent = f.libera ? T('Libera {b}', {b: peso(f.libera)}) : T('No libera espacio');
      const b = boton('Quitar', 'Quitar {n}'); b.disabled = quedan === 1 || ocupado;
      confirmar(b, '¿Quitar?', async () => {
        b.disabled = true; decirFunciones(T('Quitando {n}…', {n}));
        try { const r = await api('funciones/' + f.id, {method: 'DELETE'}); decirFunciones(r.liberado ? T('{n} ya no está. Se liberaron {b}.', {n, b: peso(r.liberado)}) : T('{n} ya no está.', {n})); }
        catch (e) { decirFunciones(e.message); }
        await mirar(); await pintarFunciones(); });
    } else if (mia && ocupado) {
      dice.id = 'va-descarga'; li.append(el('div', {className: 'baja'}, el('i', {id: 'barra-descarga'}))); boton('Cancelar', 'Cancelar la descarga de {n}').onclick = dejar; li.insertBefore(li.lastChild, li.children[2]);
    } else if (mia) {
      dice.textContent = T('A medias'); boton('Continuar', 'Continuar la descarga de {n}').onclick = anadir; boton('Descartar', 'Descartar la descarga de {n}').onclick = dejar;
    } else { dice.textContent = T('Descarga {b}', {b: peso(f.descarga)}); const b = boton('Añadir', 'Añadir {n}'); b.disabled = ocupado; b.onclick = anadir; }
    return li;
  }));
  pintarBarra();
}
function pintarBarra() {
  const n = bajando && T(NOMBRES[bajando.funcion]);       // con el menu cerrado tambien se ve como va
  $('#abrir-funciones span').textContent = !bajando ? est.funciones.length === TODAS.length ? T('Todas') : T('{a} de {b}', {a: est.funciones.length, b: TODAS.length}) : bajando.activa ? T('Descargando {n}, {p} %', {n, p: bajando.total ? Math.floor(bajando.hecho / bajando.total * 100) : 0}) : T('{n} quedó a medias', {n});
  const c = $('#va-descarga'); if (!c || !bajando) return; const {hecho, total} = bajando;
  c.textContent = !total ? T('Preparando la descarga…') : hecho >= total ? T('Comprobando…') : T('{a} de {b}', {a: peso(hecho), b: peso(total)}); $('#barra-descarga').style.width = (total ? hecho / total * 100 : 0) + '%';
}
/* llega cada segundo con el estado; solo se vuelve a pintar la lista si empieza, acaba o falla */
function pintarDescarga(d, lista) {
  const antes = bajando, llave = x => x ? x.funcion + x.activa + x.error : ''; bajando = d;
  if (!$('#config').open) return;
  if (llave(antes) !== llave(d)) {
    if (antes && antes.activa && !d && lista.includes(antes.funcion)) decirFunciones(T('{n} ya está listo.', {n: T(NOMBRES[antes.funcion])}));
    if (d && d.error) decirFunciones(T(d.error));
    pintarFunciones().catch(() => {});
  } else pintarBarra();
}
const decirFunciones = t => { $('#dice-funciones').textContent = t; };

/* separar */
const TAREAS = {voz: ['Voz y música', 'Dos pistas: la voz sola y el instrumental'], personas: ['Personas', 'Una pista por cada persona que habla'], coros: ['Voz, coros y música', 'Tres pistas: la voz principal, los coros y el instrumental'], pistas: ['Voz e instrumentos', 'Cuatro pistas: voz, batería, bajo y lo demás'],
  eco: ['Sin eco', 'Quita la reverberación. Necesita audio estéreo: en mono casi no actúa'], ruido: ['Sin ruido', 'Limpia siseos y zumbidos leves de una voz']};
function pintarTareas() {
  pintarMusica();
  const hay = Object.keys(TAREAS).filter(t => est.modelos.some(m => m.tarea === t));
  if (hay.length && !hay.includes(est.tarea)) est.tarea = hay[0];
  $('#tareas').replaceChildren(...hay.length ? hay.map(t => {
    const b = el('button', {type: 'button', className: 'tarea', onclick: () => { est.tarea = t; memoria.poner({tarea: t}); pintarTareas(); receta(); }}, el('b', {textContent: T(TAREAS[t][0])}), el('span', {textContent: T(TAREAS[t][1])}));
    b.setAttribute('role', 'radio'); b.setAttribute('aria-checked', est.tarea === t); return b;
  }) : [el('p', {className: 'ayuda', textContent: T('No hay modelos para separar en la carpeta modelos de Voxforma.')})]);
  const ms = est.modelos.filter(m => m.tarea === est.tarea);
  $('#caja-modelo').hidden = ms.length < 2; $('#caja-personas').hidden = est.tarea !== 'personas';
  $('#ayuda-personas').textContent = $('[name=personas]:checked').value ? T('Cada voz queda en su momento, con silencio cuando hablan los demás. Sirve para editar o doblar un video.') : T('Todo lo que dice cada persona junto, sin los huecos. Sirve para clonar o entrenar.');
  $('#modelo-uvr').replaceChildren(...ms.map((m, i) => el('option', {value: m.id, textContent: m.nombre + (i ? '' : T(' (recomendado)'))})));
}
$$('[name=personas]').forEach(r => r.onchange = () => { memoria.poner({personas: r.value}); pintarTareas(); });
async function usarEn(m, resultado, pista) {
  const a = await api('usar', {json: {resultado, pista}});
  if (m === 'clonar') { est.ref = a; pintarRef(); modo(m); nuevaRef(); } else { est.conv = a; $('#musica').checked = false; pintarConv(); modo(m); }
}

const conMusica = () => est.modo === 'convertir' && $('#musica').checked && !$('#caja-musica').hidden;
function pintarMusica() {
  $('#caja-musica').hidden = !est.modelos.some(m => m.tarea === 'voz');
  const c = conMusica();
  $('#ayuda-musica').textContent = c ? T('Voxforma aparta la voz, la cambia y la vuelve a mezclar con la música original.') : T('Sin marcar, el audio debe ser solo una voz, sin música ni ruido de fondo.');
  const hayCoros = c && est.modelos.some(m => m.tarea === 'coros'); $('#caja-coros').hidden = $('#ayuda-coros').hidden = !hayCoros;
  $('#ayuda-coros').textContent = $('#coros').checked ? T('Solo cambia la voz principal; los coros suenan como en la canción original.') : T('Cambian la voz principal y los coros. Sirve para duetos, pero los coros pueden sonar mal.');
  $('#t-grave').textContent = c ? T('Una octava más grave') : T('Llevar a voz grave'); $('#t-aguda').textContent = c ? T('Una octava más aguda') : T('Llevar a voz aguda');
  $('#ayuda-tono').hidden = !c; $('#caja-semitonos').hidden = c; receta();
}
$('#musica').onchange = pintarMusica;
$('#coros').onchange = () => { memoria.poner({coros: $('#coros').checked}); pintarMusica(); };
function pintarApplio() {
  const lista = est.modo === 'convertir' ? [] : [{id: null, nombre: T('No, dejarla así')}];
  const caja = $('#applio');
  caja.replaceChildren(...[...lista, ...est.voces].map(v => {
    const b = el('button', {type: 'button', textContent: v.nombre, onclick: () => { est.applio = v.id; memoria.poner({applio: v.id}); pintarApplio(); receta(); pintarCinta(); }});
    b.setAttribute('role', 'radio'); b.setAttribute('aria-checked', est.applio === v.id);
    return el('div', {className: 'voz' + (v.id ? '' : ' nada') + (est.applio === v.id ? ' si' : '')}, b);
  }));
  if (!est.voces.length) caja.append(el('p', {className: 'ayuda', textContent: T('Todavía no tienes voces. Añade una con el botón de abajo.')}));
  $('#ajustes').hidden = !est.applio && est.modo !== 'convertir';
}

function pintarGuardadas() {
  const c = $('#guardadas'); c.hidden = !est.guardadas.length;
  c.replaceChildren(...est.guardadas.map(v => {
    const b = el('button', {type: 'button', onclick: () => elegirGuardada(v)}, v.nombre);
    if (v.applio_nombre) b.append(el('small', {textContent: T('con {n}', {n: v.applio_nombre})}));
    b.setAttribute('aria-pressed', est.guardada === v.id);
    const oir = el('button', {type: 'button', className: 'extra', textContent: T('Oír'), onclick: () => sonar('voz:' + v.id, `/api/voces/${v.id}/audio`)});
    oir.setAttribute('aria-label', T('Oír {n}', {n: v.nombre}));
    const x = el('button', {type: 'button', className: 'extra', textContent: T('Quitar')});
    x.setAttribute('aria-label', T('Quitar {n}', {n: v.nombre}));
    confirmar(x, '¿Quitar?', async () => { await api('voces/' + v.id, {method: 'DELETE'}); if (est.guardada === v.id) est.guardada = null; await cargarVoces(); receta(); });
    return el('div', {className: 'voz' + (est.guardada === v.id ? ' si' : '')}, b, oir, x);
  }));
}
function elegirGuardada(v) {
  est.guardada = est.guardada === v.id ? null : v.id;
  if (est.guardada) {
    if (v.idioma) $('#idioma').value = v.idioma;
    est.applio = v.applio && hay('convertir') && est.voces.some(a => a.id === v.applio.voz) ? v.applio.voz : null;
    if (est.applio) ponerAjustes(v.applio);
  }
  $('#fragmento').hidden = !est.ref || !!est.guardada;
  pintarGuardadas(); pintarApplio(); receta(); pintarCinta(); pintarCorte();
}
async function cargarVoces() { est.guardadas = await api('voces'); pintarGuardadas(); }

/* dos pulsaciones para borrar */
function confirmar(b, texto, f) {
  let armado = 0, antes = '';
  b.onclick = intentar(async () => {
    if (!armado) { antes = b.textContent; b.textContent = T(texto); b.classList.add('seguro'); armado = setTimeout(() => { armado = 0; b.textContent = antes; b.classList.remove('seguro'); }, 3500); return; }
    clearTimeout(armado); armado = 0; await f();
  });
}

/* subir o grabar; con varios, cada audio se suma a la lista */
function fuente(caja, clave, alCambiar, varios) {
  const archivo = el('input', {type: 'file', accept: 'audio/*,video/*', hidden: true, multiple: !!varios});
  let grab = null, crono = 0;
  const texto = el('p'), subir = el('button', {type: 'button', className: 'suave', onclick: () => archivo.click()}),
    grabar = el('button', {type: 'button', className: 'suave'}), oir = el('button', {type: 'button', className: 'suave', textContent: T('Escuchar')}), tira = el('div', {className: 'tira'}),
    quitar = el('button', {type: 'button', className: 'suave', onclick: () => {
      if (est.sonando === 'corte' || (est.sonando || '').startsWith(clave + ':')) { audio.pause(); audio.removeAttribute('src'); audio.load(); est.sonando = null; }
      est[clave] = null; if (clave === 'ref') { $('#ref-texto').value = ''; $('#fragmento').hidden = true; } pintar(); receta(); pintarCinta(); subir.focus(); }});
  const pintar = () => {
    const a = varios ? null : est[clave];
    caja.classList.toggle('lleno', !!a);
    texto.textContent = a ? `${a.nombre} (${reloj(a.segundos)})` : varios ? T('Arrastra aquí uno o varios audios o videos') : T('Arrastra aquí un audio o un video');
    if (a) { const u = a.url || `/api/audio/${a.id}`; ponerLinea(tira, clave + ':' + u, u, a.segundos, oir); } tira.hidden = !a;
    subir.textContent = a ? T('Cambiar') : varios ? T('Elegir archivos') : T('Elegir archivo'); oir.hidden = quitar.hidden = !a; quitar.textContent = T('Quitar');
    grabar.textContent = T('Grabar mi voz'); grabar.classList.remove('grabando');
  };
  const enviar = intentar(async (...fs) => {
    fs = varios ? fs.filter(Boolean) : fs.slice(0, 1); if (!fs[0]) return;
    try { for (const f of fs) {
      texto.textContent = fs.length > 1 ? T('Leyendo {n}…', {n: f.name}) : T('Leyendo el audio…');
      const d = new FormData(); d.append('archivo', f, f.name || 'Grabación.webm');
      const a = await api('audio', {method: 'POST', body: d}); if (varios) est[clave].push(a); else est[clave] = a; alCambiar();
    } } finally { pintar(); }
  });
  archivo.onchange = () => { enviar(...archivo.files); archivo.value = ''; };
  grabar.onclick = intentar(async () => {
    if (grab) { grab.stop(); return; }
    let s; try { s = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: false, noiseSuppression: false}}); }
    catch { throw Error(T('No pude usar el micrófono. Revisa que esté conectado y que hayas dado permiso.')); }
    const partes = []; grab = new MediaRecorder(s); const t0 = Date.now();
    grab.ondataavailable = e => partes.push(e.data);
    grab.onstop = () => { clearInterval(crono); s.getTracks().forEach(t => t.stop()); const tipo = grab.mimeType; grab = null; enviar(new File(partes, 'Grabación.webm', {type: tipo})); };
    grab.start(); grabar.classList.add('grabando'); grabar.textContent = T('Terminar ({n})', {n: '0:00'});
    crono = setInterval(() => grabar.textContent = T('Terminar ({n})', {n: reloj((Date.now() - t0) / 1000)}), 500);
  });
  caja.ondragover = e => { e.preventDefault(); caja.classList.add('encima'); };
  caja.ondragleave = () => caja.classList.remove('encima');
  caja.ondrop = e => { e.preventDefault(); caja.classList.remove('encima'); enviar(...e.dataTransfer.files); };
  caja.replaceChildren(texto, oir, subir, quitar, grabar, archivo, tira); pintar();
  return pintar;
}
function nuevaRef() {
  est.guardada = null; $('#ini').value = 0; $('#fin').value = Math.min(est.ref.segundos, 12).toFixed(1);
  $('#ref-texto').value = ''; $('#ref-texto').style.height = ''; $('#fragmento').hidden = false; pintarGuardadas(); receta(); pintarCorte();
}
/* escribir lo que dice el fragmento */
$('#escuchar').onclick = intentar(async () => {
  const ref = est.ref, b = $('#escuchar'); b.disabled = true; $('#ref-texto').disabled = true;
  try {
    const {trabajo: n} = await api('escuchar', {json: {audio: ref.id, inicio: +$('#ini').value, fin: +$('#fin').value}}); await mirar();
    let h; do { await new Promise(si => setTimeout(si, 400)); h = await api('trabajo/' + n); } while (!h.listo);
    if (h.texto && est.ref === ref) { $('#ref-texto').value = h.texto; crecer(); $('#ref-texto').disabled = false; $('#ref-texto').focus(); }
  } finally { b.disabled = $('#ref-texto').disabled = false; }
});
const crecer = () => { const c = $('#ref-texto'); c.style.height = 'auto'; c.style.height = Math.min(c.scrollHeight + 4, 260) + 'px'; };
$('#ref-texto').addEventListener('input', crecer);
const pintarRef = fuente($('#fuente-ref'), 'ref', nuevaRef);
const pintarSep = fuente($('#fuente-sep'), 'sep', () => receta());
const pintarConv = fuente($('#fuente-conv'), 'conv', () => receta());

/* fragmento de muestra */
function pintarCorte() {
  if (!est.ref || $('#fragmento').hidden || est.modo !== 'clonar') return;
  const [g, w, h] = lienzo($('#corte')), total = est.ref.segundos, a = +$('#ini').value / total, b = +$('#fin').value / total;
  g.fillStyle = COLOR.corte; g.fillRect(a * w, 0, (b - a) * w, h);
  barras(g, w, h - 14, est.ref.picos, 5, x => x >= a && x <= b ? MANGO : COLOR.fuera);
  g.fillStyle = MANGO; g.fillRect(a * w - 1.5, 0, 3, h); g.fillRect(b * w - 1.5, 0, 3, h);
  const s = +$('#fin').value - +$('#ini').value;
  $('#ayuda-corte').textContent = s < 3 ? T('Muy corto: elige al menos 3 segundos.') : s > 20 ? T('Muy largo: con 5 a 15 segundos es suficiente y va más rápido.') : T('{n} segundos. Elige una parte clara, con una sola persona hablando.', {n: decimal(s)});
}
{ const c = $('#corte'); let borde = null;
  const en = e => { const r = c.getBoundingClientRect(); return Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * est.ref.segundos; };
  const mover = e => { if (!borde) return; const t = en(e); if (borde === 'ini') $('#ini').value = Math.min(t, +$('#fin').value - 1).toFixed(1); else $('#fin').value = Math.max(t, +$('#ini').value + 1).toFixed(1); pintarCorte(); };
  c.onpointerdown = e => { c.setPointerCapture(e.pointerId); const t = en(e); borde = Math.abs(t - $('#ini').value) < Math.abs(t - $('#fin').value) ? 'ini' : 'fin'; mover(e); };
  c.onpointermove = mover; c.onpointerup = c.onpointercancel = () => borde = null;
  $('#ini').oninput = $('#fin').oninput = pintarCorte;
  $('#oir-corte').onclick = () => sonar('corte', `/api/audio/${est.ref.id}`, +$('#ini').value, +$('#fin').value);
}

/* entrenar */
const preparadoVale = () => { const e = est.entreno; return !!e && e.fase === 'preparado' && e.limpiar === $('#limpiar-ent').checked && e.solo === $('#solo-ent').checked && est.ent.length > 0 && e.audios.join() === est.ent.map(a => a.id).join(); };
const minutos = s => s < 90 ? T('{n} segundos', {n: Math.round(s)}) : T('{n} minutos', {n: s < 600 ? decimal(s / 60) : Math.round(s / 60)});
function pintarEntreno() {
  if (est.reuso && !(est.ent.length === 1 && est.ent[0].id === est.reuso)) { est.reuso = null; $('#limpiar-ent').checked = $('#solo-ent').checked = true; }      // se cambio por otro audio
  const conAudio = est.voces.filter(v => v.audio); $('#caja-reusar').hidden = !conAudio.length || est.ent.length > 0 || !!est.trabajo;
  $('#reusar').replaceChildren(el('option', {value: '', textContent: T('Elige una voz')}), ...conAudio.map(v => el('option', {value: v.id, textContent: v.nombre})));
  const lista = $('#lista-ent'), t = est.trabajo && est.trabajo.tipo === 'entrenar' ? est.trabajo : null, e = est.entreno, vale = preparadoVale();
  const llave = AJUSTES.idioma + est.ent.map(a => a.id);
  if (lista.dataset.k !== llave) lista.replaceChildren(...est.ent.map(a => { const x = el('button', {type: 'button', className: 'enlace', textContent: T('Quitar'), onclick: () => { est.ent = est.ent.filter(o => o !== a); pintarEntreno(); receta(); }}); x.setAttribute('aria-label', T('Quitar {n}', {n: a.nombre}));
    const oir = el('button', {type: 'button', className: 'enlace'}); oir.setAttribute('aria-label', T('Oír {n}', {n: a.nombre}));
    return el('li', {}, el('span', {textContent: a.nombre}), el('small', {textContent: reloj(a.segundos)}), oir, x, linea('ent:' + a.id, '/api/audio/' + a.id, a.segundos, oir)); }));
  lista.dataset.k = llave;
  const seg = vale ? e.util : est.ent.reduce((s, a) => s + a.segundos, 0), nivel = seg < 180 ? 0 : seg < 600 ? 1 : 2;
  $('#medidor').hidden = !seg; $('#medidor').dataset.nivel = nivel; $('.barra i').style.width = Math.min(100, seg < 180 ? seg / 180 * 16 : seg < 600 ? 16 + (seg - 180) / 420 * 34 : 50 + (seg - 600) / 600 * 50) + '%';
  $('#veredicto').textContent = (vale ? T('{n} de voz', {n: minutos(seg)}) : minutos(seg)) + '. ' + (seg < 30 ? T('Falta audio: hacen falta al menos 30 segundos hablando.') : [T('Se parecerá, pero con fallos. Si puedes, añade más audio.'), T('Bien. Con más de 10 minutos quedaría aún mejor.'), T('Cantidad ideal para una buena voz.')][nivel]);
  const sec = (id, ver) => $(id).hidden = est.modo !== 'entrenar' || !ver;
  sec('#preparado', vale && !t); sec('#datos-voz', !t); sec('#en-marcha', (t && t.muestra) || (!t && e && e.fase === 'listo'));
  if (vale) {
    $('#util').textContent = T('{n} de voz lista para entrenar', {n: minutos(e.util)});
    const q = e.quitado.map(x => T(x)), notas = [q.length ? T('Quité {n}.', {n: q.length > 1 ? T('{a} y {b}', {a: q.slice(0, -1).join(', '), b: q.at(-1)}) : q[0]}) : e.limpiar ? T('El audio ya estaba limpio.') : ''];
    if (e.otras >= 1) notas.push(T('Aparté {n} de otras voces.', {n: minutos(e.otras)}));
    const mano = e.a_mano || 0; if (mano >= .5) notas.push(T('Cortaste {n} a mano.', {n: minutos(mano)}));
    if (e.total - e.util - e.otras - mano > 3) notas.push(T('Recorté {n} de silencios y partes sin voz.', {n: minutos(e.total - e.util - e.otras - mano)}));
    pintarVoces(e);
    if (e.banda < 9000) notas.push(T('El original tiene poca calidad, como el de una nota de voz, y la voz sonará algo apagada.'));
    if (e.roto) notas.push(T('Hay partes grabadas demasiado fuerte que suenan rotas.'));
    $('#quitado').textContent = notas.filter(Boolean).join(' ');
    ponerLinea($('#linea-limpio'), 'limpio:' + e.id, '/api/entreno/limpio?v=' + e.id, e.util, $('#oir-limpio'), true);
  }
  tarda(seg);
  if (t && t.muestra) { $('#titulo-marcha').textContent = T('Entrenando la voz'); $('#texto-marcha').textContent = T('Puedes cerrar la ventana y seguir con otra cosa; no apagues la PC. Mientras tanto, lo demás de Voxforma queda en pausa. Al terminar se guarda el mejor momento del entrenamiento.') + (t.epocas ? ' ' + T('Va por la época {a} de unas {b}.', {a: t.epoca, b: t.epocas}) : ''); }
  else if (e && e.fase === 'listo') { $('#titulo-marcha').textContent = T('La voz «{n}» está lista', {n: e.nombre}); $('#texto-marcha').textContent = T('Ya aparece con tus demás voces en Inventar, Clonar y Convertir.') + (!e.epocas ? '' : ' ' + T('Dio {p} pasos, que equivalen a {n} épocas.', {p: miles(e.pasos), n: e.epocas}) + (e.epoca < e.epocas ? ' ' + T('Se guardó la {n}, que fue la mejor.', {n: e.epoca}) : '')); }
  const m = t ? t.muestra : e && e.fase === 'listo' && e.id;
  if (m) { $('#oir-muestra').dataset.texto = t ? 'Escuchar cómo va' : 'Escuchar una muestra'; ponerLinea($('#linea-muestra'), 'muestra:' + m, '/api/entreno/muestra?v=' + m, 0, $('#oir-muestra')); }
  $('#terminar').hidden = !t; $('#usar-voz').hidden = !!t || !hay('convertir'); $('#reusar-ent').hidden = !!t || !e || !conAudio.some(v => v.id === e.voz);
}
let segEnt = 0;
function pintarVoces(e, otraVez) {
  const varias = (e.voces || []).length > 1; $('#caja-voces').hidden = !(e.voces || []).length; if ($('#caja-voces').hidden) return;
  $('#t-voces').textContent = varias ? T('Personas que hablan en el audio') : T('Escucha la voz y quita lo que sobre'); $('#ayuda-voces').hidden = !varias;
  const llave = AJUSTES.idioma + JSON.stringify([e.id, e.voces]); if (!otraVez && $('#voces-ent').dataset.k === llave) return; $('#voces-ent').dataset.k = llave;
  const cambiar = intentar(async () => {
    const si = $$('#voces-ent input').flatMap((c, i) => c.checked ? [i] : []);
    if (!si.length) { pintarVoces(e, true); return; }
    $$('#voces-ent input').forEach(c => c.disabled = true);
    try { est.entreno = await api('elegir-voces', {json: {voces: si, entreno: est.entreno.id}}); } finally { pintarVoces(est.entreno, true); pintarEntreno(); receta(); }
  });
  $('#voces-ent').replaceChildren(...e.voces.map((v, i) => {
    const oir = el('button', {type: 'button', className: 'enlace'});
    oir.setAttribute('aria-label', T('Oír {n}', {n: T('Voz {n}', {n: i + 1})}));
    const clave = 'quien' + i + e.audios.join(), url = `/api/entreno/voz${i}?v=${e.id}`, nombre = e.solo ? T('Voz {n}', {n: i + 1}) : T('Todo el audio'); SALTOS[clave] = v.cortes || [];
    const tijera = el('button', {type: 'button', className: 'enlace', textContent: textoCortar(v.cortes), onclick: () => abrirEditor({nombre, url, onda: `onda?voz=${i}&v=${e.id}`, clave, cortes: v.cortes, guardar: async d => { est.entreno = await api('cortar', {json: {voz: i, ...d}}); pintarEntreno(); receta(); }})});
    tijera.setAttribute('aria-label', T('Cortar trozos de {n}', {n: nombre}));
    return el('li', {}, varias ? el('label', {className: 'casilla'}, el('input', {type: 'checkbox', checked: v.usada, onchange: cambiar}), el('span', {textContent: nombre + (i ? '' : ' ' + T('(la que más habla)'))})) : el('span', {textContent: nombre}), el('small', {textContent: reloj(v.segundos)}), oir, tijera, linea(clave, url, v.segundos, oir));
  }));
}
const miles = n => String(n).replace(/\B(?=(\d{3})+$)/g, conPunto() ? ',' : {fr: '\u202f', ru: '\u00a0'}[AJUSTES.idioma] || '.');
function tarda(seg) {
  if (typeof seg === 'number') segEnt = seg; const e = {util: segEnt}, c = $('[name=calidad]:checked').value, pasos = (1000 + 510 * Math.min(e.util / 60, 14)) * {rapida: .45, normal: 1, maxima: 1.7}[c];
  const m = pasos * (e.util < 300 ? SEG_PASO : SEG_PASO * 1.25) / 60;
  $('#tarda').textContent = (segEnt ? T('Tardará como mucho unos {n} minutos. ', {n: m < 10 ? Math.max(1, Math.round(m)) : Math.round(m / 5) * 5}) + T('Serán unas {n} épocas. ', {n: redondo(pasos * (e.util < 300 ? 4 : 8) * 2.85 / e.util)}) : '') + {rapida: T('Sirve para probar si el audio vale la pena.'), normal: T('El mejor equilibrio para casi todos los casos.'), maxima: T('Solo compensa con 10 minutos de audio o más.')}[c];
}
const SEG_PASO = .52, redondo = n => n < 20 ? Math.max(1, Math.round(n)) : Math.round(n / 10) * 10;     // cada trozo de audio dura unos 2,85 s
const pintarEnt = fuente($('#fuente-ent'), 'ent', () => { pintarEntreno(); receta(); }, true);
$('#limpiar-ent').onchange = $('#solo-ent').onchange = () => { pintarEntreno(); receta(); pintarCinta(); };
$$('[name=calidad]').forEach(r => r.onchange = tarda);
$('#terminar').onclick = intentar(async () => { $('#terminar').disabled = true; await api('terminar', {method: 'POST'}); });
/* el audio de una voz ya esta limpio y recortado: solo hay que prepararlo, y el nombre y el nivel quedan puestos */
const reusar = intentar(async voz => {
  if (est.trabajo) throw Error(T('Ya hay algo en marcha. Espera a que termine o cancélalo.'));
  const a = await api('reusar-audio', {json: {voz}});
  est.ent = [{id: a.id, segundos: a.segundos, nombre: T('Audio de {n}', {n: a.nombre})}]; est.reuso = a.id;
  $('#limpiar-ent').checked = $('#solo-ent').checked = false; $('#nombre-ent').value = a.para; $('[name=calidad][value=maxima]').checked = true;
  pintarEntreno(); receta(); pintarCinta(); $('#form').requestSubmit();
});
$('#reusar-ent').onclick = () => reusar(est.entreno.voz);
$('#reusar').onchange = () => { if ($('#reusar').value) reusar($('#reusar').value); };
$('#usar-voz').onclick = () => { est.applio = est.entreno.voz; memoria.poner({applio: est.applio}); modo('convertir'); };

/* reproductor unico */
let limite = null;
function sonar(clave, url, desde = 0, hasta = null) {
  audio.muted = false;
  if (est.sonando === clave && !audio.paused) { audio.pause(); return; }
  if (est.sonando !== clave || audio.ended || hasta) { if (est.sonando !== clave) audio.src = url; est.sonando = clave; audio.currentTime = desde; }
  limite = hasta; audio.play().catch(() => {});
}
const SALTOS = {};      // por cada audio, los trozos quitados: al escuchar se pasa por encima de ellos
function saltar() {
  if (limite || audio.paused) return;
  const t = audio.currentTime, c = (est.sonando === 'editor' ? ed && ed.cortes : SALTOS[est.sonando] || []).find(([a, b]) => t >= a - .005 && t < b - .02), calla = est.sonando === 'editor' && ed.silencio;
  audio.muted = !!c && calla; if (!c || calla) return;
  if (isFinite(audio.duration) && c[1] >= audio.duration - .05) { audio.pause(); audio.currentTime = 0; } else audio.currentTime = c[1];
}
audio.ontimeupdate = () => { if (limite && audio.currentTime >= limite) audio.pause(); saltar(); };
['play', 'pause', 'ended', 'seeked'].forEach(e => audio.addEventListener(e, () => { ondas(); pintarEditor(); if (!audio.paused) requestAnimationFrame(seguir); }));

/* linea de tiempo de cada «Escuchar»: se arrastra o se pulsa para saltar. Sale al empezar a oir; con fija, esta siempre */
function linea(clave, url, segundos, boton, fija) {
  const r = el('input', {type: 'range', min: 0, max: segundos || 1, step: .1, value: 0}), t = el('span', {className: 'tiempo'}), n = el('div', {className: 'linea-t'}, r, t);
  r.setAttribute('aria-label', T('Posición en el audio'));
  const ir = s => { if (est.sonando === clave) { limite = null; audio.currentTime = s; } else sonar(clave, url, s); pintarLineas(); };
  r.oninput = () => ir(+r.value);
  r.onkeydown = e => { const d = {ArrowRight: 5, ArrowUp: 5, ArrowLeft: -5, ArrowDown: -5}[e.key]; if (d) { e.preventDefault(); ir(Math.max(0, Math.min(+r.max, +r.value + d))); } };
  boton.onclick = () => sonar(clave, url, est.sonando === clave ? 0 : +r.value);
  n.datos = {clave, segundos, boton, fija, r, t}; pintarLinea(n);
  return n;
}
function pintarLinea(n) {
  const {clave, segundos, boton, fija, r, t} = n.datos, mia = est.sonando === clave, suena = mia && !audio.paused, dura = mia && isFinite(audio.duration) && audio.duration || segundos;
  n.hidden = !fija && !mia; if (dura) r.max = dura; r.value = mia ? audio.currentTime : 0;
  const dice = `${reloj(+r.value)} / ${reloj(dura || 0)}`; if (t.textContent !== dice) { t.textContent = dice; r.setAttribute('aria-valuetext', dice); }
  r.style.setProperty('--p', (dura ? r.value / dura * 100 : 0) + '%');
  const estado = AJUSTES.idioma + suena + clave; if (boton.dataset.s === estado) return; boton.dataset.s = estado;
  if (boton.classList.contains('play')) boton.innerHTML = suena ? PAUSA : PLAY; else boton.textContent = suena ? T('Pausar') : T(boton.dataset.texto || 'Escuchar');
}
const pintarLineas = () => $$('.linea-t').forEach(pintarLinea);
/* pone la linea en su sitio y no la toca si ya es la misma, para no cortar un arrastre */
function ponerLinea(caja, clave, url, segundos, boton, fija) {
  const k = AJUSTES.idioma + clave; if (caja.dataset.k === k) return;
  caja.dataset.k = k; caja.replaceChildren(linea(clave, url, segundos, boton, fija));
}
function seguir() { saltar(); ondas(true); pintarEditor(); if (!audio.paused) requestAnimationFrame(seguir); }

/* resultados */
const PLAY = '<svg viewBox="0 0 18 18"><path d="M4 1.500v15l12-7.500z"/></svg>', PAUSA = '<svg viewBox="0 0 18 18"><path d="M3 2h4.500v14H3zM10.500 2H15v14h-4.500z"/></svg>';
const tardanza = s => { s = Math.max(1, Math.round(s)); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60); const [H, M, S] = {ru: ['ч', 'мин', 'с'], hi: ['घं.', 'मि.', 'से.'], id: ['jam', 'mnt', 'dtk']}[AJUSTES.idioma] || ['h', 'min', 's']; return T('Tardó {n}', {n: h ? `${h} ${H} ${m} ${M}` : m ? `${m} ${M} ${s % 60} ${S}` : `${s} ${S}`}); };
const conTiempo = (texto, r) => r.tardo ? `${texto}. ${tardanza(r.tardo)}` : texto;
function describir(r) {
  if (r.tipo === 'novela') return T('Novela'); // audios de una pestana que ya no existe
  const base = r.tipo === 'inventar' ? T('Voz inventada') : r.tipo === 'clonar' ? T('Voz de {n}', {n: r.origen}) : T('Audio convertido');
  return r.applio_nombre ? T('{a} con {b}', {a: base, b: r.applio_nombre}) : base;
}
const claveRes = r => 'res:' + r.id + (r.n != null ? ':' + r.n : est.previo[r.id] ? ':antes' : '');
const urlRes = r => `/api/resultados/${r.id}/audio${r.n != null ? '?pista=' + r.n + (r.v ? '&v=' + r.v : '') : est.previo[r.id] ? '?previo=1' : ''}`;
function ondas(solo) {
  pintarLineas();
  for (const r of est.res.flatMap(r => r.vistas || r)) {
    const n = r.nodo; if (!n) continue;
    const suena = est.sonando === claveRes(r); if (solo && !suena) continue;
    const antes = est.previo[r.id], p = suena && audio.duration ? audio.currentTime / audio.duration : 0;
    const [g, w, h] = lienzo(n.lienzo), tono = x => r.color ? r.color(x) : r.rosa || (r.applio_nombre && !antes) ? ROSA : MANGO;
    g.globalAlpha = .45; barras(g, w, h, antes ? r.picos_previo : r.picos, 5, tono);
    if (p) { g.save(); g.beginPath(); g.rect(0, 0, w * p, h); g.clip(); g.globalAlpha = 1; barras(g, w, h, antes ? r.picos_previo : r.picos, 5, tono); g.restore(); }
    g.globalAlpha = 1;
    const sigue = suena && !audio.paused;
    if (n.boton.dataset.s !== String(sigue)) { n.boton.dataset.s = sigue; n.boton.innerHTML = sigue ? PAUSA : PLAY; n.boton.setAttribute('aria-label', sigue ? T('Pausar') : T('Reproducir')); }
    n.tiempo.textContent = reloj(suena && p ? audio.currentTime : r.segundos);
  }
}
function reproductor(r) {
  const boton = el('button', {type: 'button', className: 'play', onclick: () => sonar(claveRes(r), urlRes(r))}), c = el('canvas'), tiempo = el('span', {className: 'tiempo'});
  c.onclick = e => { const x = e.offsetX / c.clientWidth; if (est.sonando === claveRes(r) && audio.duration) audio.currentTime = x * audio.duration; else sonar(claveRes(r), urlRes(r), x * r.segundos); };
  r.nodo = {lienzo: c, boton, tiempo};
  return el('div', {className: 'repro'}, boton, c, tiempo);
}
const enlace = (texto, f) => el('button', {type: 'button', textContent: texto, onclick: f});
const descargas = r => ['mp3', 'wav'].map(f => el('a', {href: `/api/resultados/${r.id}/audio?formato=${f}&pista=${r.n || 0}`, download: '', textContent: f === 'mp3' ? T('Descargar MP3') : 'WAV'}));
function borrador(r) {
  const b = enlace(T('Borrar')); confirmar(b, '¿Borrar del todo?', async () => { if ((est.sonando || '').startsWith('res:' + r.id)) { audio.pause(); audio.removeAttribute('src'); audio.load(); est.sonando = null; } await api('resultados/' + r.id, {method: 'DELETE'}); await cargarResultados(); });
  return b;
}
function tarjetaPistas(r) {
  r.vistas = r.pistas.map(p => ({...p, id: r.id, rosa: /^(Música|Batería|Bajo|Resto|Guitarra|Piano|Solo)/.test(p.nombre)}));
  return el('article', {className: 'res' + (est.nuevos.includes(r.id) ? ' nuevo' : '')}, el('h3', {textContent: r.titulo}), el('p', {className: 'que', textContent: conTiempo(T('Separado: {n}', {n: AJUSTES.idioma === 'de' ? T(r.tarea) : T(r.tarea).toLowerCase()}), r)}),
    ...r.vistas.map(v => { const acc = el('div', {className: 'acc'}, ...descargas(v));
      if (!v.rosa && hay('convertir')) acc.append(pista(enlace(T('Cambiar la voz'), intentar(() => usarEn('convertir', r.id, v.n))), 'Lleva esta pista a Convertir para ponerle otra voz.'));
      if (!v.rosa && hay('clonar')) acc.append(pista(enlace(T('Clonar'), intentar(() => usarEn('clonar', r.id, v.n))), 'Lleva esta pista a Clonar para que esa voz diga lo que escribas.'));
      acc.append(enlace(textoCortar(v.edicion && v.edicion.cortes), () => cortarPista(r, v)));
      return el('div', {className: 'pista'}, el('h4', {textContent: T(v.nombre)}), reproductor(v), selectorVolumen(v, 'Volumen', v.volumen || 0, 'Sube o baja solo esta pista. El original se conserva, así que en 0 vuelve a quedar como estaba.', async db => { Object.assign(v, await api('volumen-pista', {json: {resultado: r.id, pista: v.n, volumen: db}})); }), acc); }),
    el('div', {className: 'acc pista'}, borrador(r)));
}
/* de -12 a +12 dB; el audio se vuelve a escribir desde el original, asi que se puede mover sin perder calidad */
function selectorVolumen(v, nombre, valor, ayuda, guardar) {
  const s = el('input', {type: 'range', min: -12, max: 12, step: 1, value: valor}), o = el('output'), ver = () => o.textContent = `${s.value > 0 ? '+' : ''}${s.value} dB`;
  s.setAttribute('aria-label', T(nombre)); s.oninput = ver; ver();
  s.onchange = intentar(async () => {
    if (est.sonando === claveRes(v)) { audio.pause(); audio.removeAttribute('src'); audio.load(); est.sonando = null; }
    s.disabled = true; try { await guardar(+s.value); valor = +s.value; ondas(); } catch (e) { s.value = valor; ver(); throw e; } finally { s.disabled = false; } });
  return pista(el('label', {className: 'volumen'}, T(nombre), s, o), ayuda);
}
function tarjetaCancion(r) {
  const color = [mezcla, () => ROSA, () => COLOR.musica];
  r.vistas = r.pistas.map(p => ({...p, id: r.id, color: color[p.n]}));
  const caja = v => { const a = el('div', {className: 'pista'}, el('h4', {textContent: T(v.nombre)}), reproductor(v));
    if (v.n === 0 && r.pistas.length === 3) {
      a.append(selectorVolumen(v, 'Volumen de la voz', r.volumen_voz, 'Sube o baja solo la voz. La música se queda igual.', async db => { Object.assign(v, await api('remezclar', {json: {resultado: r.id, volumen: db}})); v.v = Date.now(); r.volumen_voz = db; }));
    }
    a.append(el('div', {className: 'acc'}, ...descargas(v))); return a; };
  const otra = enlace(T('Probar otra voz'), () => { est.conv = {resultado: r.id, nombre: r.titulo.slice(0, 60), segundos: r.pistas[0].segundos, url: urlRes(r.vistas[0])}; $('#musica').checked = true; pintarConv(); modo('convertir'); });
  pista(otra, 'Vuelve a hacer este audio con otra voz de tu lista. Este se conserva.');
  return el('article', {className: 'res' + (est.nuevos.includes(r.id) ? ' nuevo' : '')}, el('h3', {textContent: r.titulo}), el('p', {className: 'que', textContent: conTiempo(T('Canción con la voz de {n}', {n: r.applio_nombre}), r)}),
    ...r.vistas.map(caja), el('div', {className: 'acc pista'}, ...hay('convertir') ? [otra] : [], borrador(r)));
}
function tarjeta(r) {
  if (r.tipo === 'cancion') return tarjetaCancion(r);
  if (r.pistas) return tarjetaPistas(r);
  const acc = el('div', {className: 'acc'}), nodo = el('article', {className: 'res' + (est.nuevos.includes(r.id) ? ' nuevo' : '')},
    el('h3', {textContent: r.titulo}), el('p', {className: 'que', textContent: conTiempo(describir(r), r)}), reproductor(r), acc);
  if (r.previo) { const b = enlace(est.previo[r.id] ? T('Oír con {n}', {n: r.applio_nombre}) : T('Oír sin cambiar'), () => {
    est.previo[r.id] = !est.previo[r.id]; b.textContent = est.previo[r.id] ? T('Oír con {n}', {n: r.applio_nombre}) : T('Oír sin cambiar'); audio.pause(); est.sonando = null; sonar(claveRes(r), urlRes(r)); }); acc.append(b); }
  acc.append(...descargas(r));
  if (r.tipo === 'inventar' && hay('clonar')) acc.append(pista(enlace(T('Guardar esta voz'), e => {
    if (nodo.querySelector('.guardar')) return;
    const campo = el('input', {placeholder: T('Nombre de la voz'), maxLength: 60}); campo.setAttribute('aria-label', T('Nombre de la voz'));
    const f = el('form', {className: 'guardar', onsubmit: intentar(async ev => { ev.preventDefault(); const v = await api('voces', {json: {resultado: r.id, nombre: campo.value}});
      await cargarVoces(); f.replaceChildren(el('span', {textContent: T('Voz guardada. ')}), el('button', {type: 'button', className: 'suave', textContent: T('Usarla en Clonar'), onclick: () => { est.guardada = null; elegirGuardada(est.guardadas.find(g => g.id === v.id)); modo('clonar'); $('#texto').focus(); }})); })},
      campo, el('button', {className: 'suave', textContent: T('Guardar voz')}));
    nodo.append(f); campo.focus(); }), 'Guarda esta voz inventada para usarla en Clonar con otros textos.'));
  if (hay('convertir')) acc.append(enlace(r.applio_nombre ? T('Probar otra voz') : T('Cambiar la voz'), () => {
    est.conv = {resultado: r.id, nombre: r.titulo.slice(0, 60), segundos: r.segundos, url: `/api/resultados/${r.id}/audio${r.previo ? '?previo=1' : ''}`}; pintarConv(); modo('convertir'); $('.cuerpo').scrollTop = 0; scrollTo({top: 0}); }));
  acc.append(borrador(r)); return nodo;
}
async function cargarResultados() {
  est.res = await api('resultados');
  $('#resultados').replaceChildren(...est.res.length ? est.res.map(tarjeta) : [el('p', {className: 'vacio', textContent: T('Aquí aparecerán los audios que generes. También quedan guardados como WAV en la carpeta de salidas.')})]);
  ondas();
}

/* editor: quitar trozos de una pista o de una voz. Trabaja siempre sobre el audio entero, asi que todo se puede recuperar */
let ed = null;
const textoCortar = c => c && c.length ? T('Cortar trozos ({n})', {n: c.length}) : T('Cortar trozos');
const fino = s => { const d = Math.round(s * 10); return `${Math.floor(d / 600)}:${String(Math.floor(d % 600 / 10)).padStart(2, '0')}${conPunto() ? '.' : ','}${d % 10}`; };
const callar = () => { audio.muted = false; if (est.sonando) { audio.pause(); audio.removeAttribute('src'); audio.load(); est.sonando = null; } };
function cortarPista(r, v) {
  const e = v.edicion, entera = p => p.edicion ? p.edicion.entera : p.segundos, cuadran = r.pistas.length > 1 && r.pistas.every(p => Math.abs(entera(p) - entera(r.pistas[0])) < .1);
  abrirEditor({nombre: `${r.titulo}, ${T(v.nombre)}`, url: `/api/resultados/${r.id}/audio?pista=${v.n}&entera=1`, onda: `onda?resultado=${r.id}&pista=${v.n}`, clave: claveRes(v), cortes: e && e.cortes, silencio: e ? e.silencio : cuadran, junta: true, editada: !!e,
    guardar: async d => { await api('cortar', {json: {resultado: r.id, pista: v.n, ...d}}); await cargarResultados(); }});
}
const abrirEditor = intentar(async o => {
  const desde = est.sonando === o.clave && !(o.editada) ? audio.currentTime : 0; callar();
  const mio = ed = {...o, cortes: (o.cortes || []).map(c => [...c]), pasos: [], sel: null, desde: null, pos: desde, ini: 0, ancho: 30, segundos: 0, picos: null}; ed.antes = JSON.stringify([ed.cortes, !!ed.silencio]);
  $('#ed-de').textContent = o.nombre; $('#ed-modo').hidden = !o.junta; $$('[name=ed-hueco]').forEach(r => r.checked = !!r.value === !!o.silencio);
  $('#ed-error').hidden = true; $('#ed-guardar').textContent = T('Guardar'); $('#ed-cancelar').textContent = T('Cancelar'); $('#ed-cancelar').classList.remove('seguro');
  $('#editor').showModal(); pintarEditor(); $('#ed-onda').focus();
  try { const d = await api(o.onda); if (ed !== mio) return; Object.assign(ed, {segundos: d.segundos, por: d.por_segundo, picos: d.picos.map(x => x / 255), ancho: Math.min(30, d.segundos)}); ed.pos = Math.min(desde, d.segundos); verEn(ed.pos); pintarEditor(); }
  catch (e) { if (ed === mio) $('#editor').close(); throw e; }
});
const edPos = () => ed && est.sonando === 'editor' ? audio.currentTime : ed ? ed.pos : 0;
const enRango = (x, a, b) => Math.max(a, Math.min(b, x));
function verEn(t) { ed.ini = enRango(t - ed.ancho * .1, 0, Math.max(0, ed.segundos - ed.ancho)); }
function irA(t) { ed.pos = enRango(t, 0, ed.segundos); if (est.sonando === 'editor') audio.currentTime = ed.pos; if (ed.pos < ed.ini || ed.pos > ed.ini + ed.ancho) verEn(ed.pos); pintarEditor(); }
function marcado() { return ed.desde === null ? ed.sel : [Math.min(ed.desde, edPos()), Math.max(ed.desde, edPos())]; }
function pintarEditor() {
  if (!ed || !$('#editor').open) return;
  const pos = edPos(), suena = est.sonando === 'editor' && !audio.paused, sel = marcado(), quitado = ed.quitado != null ? ed.cortes[ed.quitado] : null;
  if (suena && !limite && !ed.agarre && (pos > ed.ini + ed.ancho || pos < ed.ini)) verEn(pos);
  const dibuja = (c, ini, ancho, pie, paso) => {
    const [g, w, h] = lienzo(c), alto = h - pie, x = t => (t - ini) / ancho * w; if (!ed.picos) { g.fillStyle = COLOR.tenue; g.font = '15px Atkinson, system-ui, sans-serif'; if (pie) g.fillText(T('Cargando la onda…'), 16, h / 2); return; }
    if (sel) { g.fillStyle = COLOR.corte; g.fillRect(x(sel[0]), 0, Math.max(1, x(sel[1]) - x(sel[0])), alto); }
    const fuera = t => ed.cortes.some(([a, b]) => t >= a && t < b), n = Math.max(1, Math.floor(w / paso)); g.lineWidth = paso * .6; g.lineCap = 'round';
    for (let i = 0; i < n; i++) {
      const t0 = ini + i / n * ancho, a = Math.floor(t0 * ed.por), b = Math.max(a + 1, Math.floor((ini + (i + 1) / n * ancho) * ed.por)); let p = 0; for (let k = a; k < b; k++) p = Math.max(p, ed.picos[k] || 0);
      const no = fuera(t0 + ancho / n / 2), y = Math.max(.5, p * (alto - paso) / 2 * (no ? .6 : 1)), X = (i + .5) * paso; g.strokeStyle = no ? COLOR.fuera : MANGO; g.globalAlpha = no ? .55 : 1; g.beginPath(); g.moveTo(X, alto / 2 - y); g.lineTo(X, alto / 2 + y); g.stroke();
    }
    g.globalAlpha = 1;
    for (const c of ed.cortes) { const a = x(c[0]), b = x(c[1]); if (b < 0 || a > w) continue; g.strokeStyle = c === quitado ? COLOR.avance : COLOR.tenue; g.lineWidth = c === quitado ? 2 : 1; g.beginPath(); g.moveTo(a, alto / 2); g.lineTo(Math.max(b, a + 2), alto / 2); g.stroke(); if (pie) g.strokeRect(a, 2, Math.max(2, b - a), alto - 4); }
    return [g, w, h, alto, x];
  };
  const m = dibuja($('#ed-onda'), ed.ini, ed.ancho, 24, 4), r = dibuja($('#ed-todo'), 0, ed.segundos || 1, 0, 3);
  if (m) {
    const [g, w, h, alto, x] = m, cada = [.1, .2, .5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600].find(c => c / ed.ancho * w >= 66) || 1200;
    g.fillStyle = COLOR.linea; g.fillRect(0, alto, w, 1); g.font = '13px Atkinson, system-ui, sans-serif'; g.textAlign = 'left';
    for (let t = Math.ceil(ed.ini / cada) * cada; t < ed.ini + ed.ancho; t += cada) { const X = x(t); g.fillStyle = COLOR.linea; g.fillRect(X, alto, 1, 6); if (X < w - 44) { g.fillStyle = COLOR.tenue; g.fillText(cada < 1 ? fino(t) : reloj(t + .001), X + 4, h - 6); } }
    if (sel) { g.fillStyle = MANGO; for (const t of sel) { g.fillRect(x(t) - 1.5, 0, 3, alto); g.beginPath(); g.arc(x(t), alto / 2, 5, 0, 7); g.fill(); } }
    g.fillStyle = COLOR.avance; g.fillRect(x(pos) - 1, 0, 2, alto);
    const [o, W, H, , X] = r; o.strokeStyle = COLOR.avance; o.lineWidth = 1.5; if (ed.ancho < ed.segundos - .05) o.strokeRect(X(ed.ini) + 1, 1, Math.max(3, X(ed.ancho) - 2), H - 2); o.fillStyle = COLOR.avance; o.fillRect(X(pos) - 1, 0, 2, H);
  }
  const p = (n, v) => { const b = $(n); if (b.textContent !== v) b.textContent = v; }, estado = AJUSTES.idioma + suena;
  if ($('#ed-play').dataset.s !== estado) { $('#ed-play').dataset.s = estado; $('#ed-play').innerHTML = suena ? PAUSA : PLAY; $('#ed-play').setAttribute('aria-label', suena ? T('Pausar') : T('Reproducir')); }
  p('#ed-tiempo', `${fino(pos)} / ${fino(ed.segundos)}`); p('#ed-marcar', ed.desde === null ? T('Marcar desde aquí') : T('Marcar hasta aquí'));
  const v = quitado || sel, total = ed.cortes.reduce((s, c) => s + c[1] - c[0], 0), listo = !!ed.picos && !ed.guardando;
  p('#ed-marcado', v ? T(quitado ? 'Trozo quitado: de {a} a {b} ({n} s)' : 'Marcado: de {a} a {b} ({n} s)', {a: fino(v[0]), b: fino(v[1]), n: decimal(v[1] - v[0])}) : total ? T('Nada marcado. Has quitado {n}.', {n: minutos(total)}) : T('Nada marcado.'));
  p('#ed-quitar', quitado ? T('Recuperar trozo') : T('Quitar trozo'));
  $('#ed-quitar').disabled = $('#ed-oir').disabled = !listo || !v || ed.desde !== null; $('#ed-deshacer').disabled = !listo || !ed.pasos.length; $('#ed-play').disabled = $('#ed-marcar').disabled = !listo;
  $('#ed-guardar').disabled = !listo || !cambiado(); $('#ed-menos').disabled = !listo || ed.ancho >= ed.segundos - .05; $('#ed-mas').disabled = !listo || ed.ancho <= 1.05;
}
const cambiado = () => JSON.stringify([ed.cortes, !!ed.silencio]) !== ed.antes;
const edTocar = () => { if (!ed.picos) return; const p = edPos(); if (est.sonando !== 'editor' && p >= ed.segundos - .05) ed.pos = 0; sonar('editor', ed.url, est.sonando === 'editor' ? 0 : ed.pos); };
function acercar(k, t = null) {
  if (!ed.picos) return; const pos = edPos(), eje = t ?? (pos >= ed.ini && pos <= ed.ini + ed.ancho ? pos : ed.ini + ed.ancho / 2), lado = (eje - ed.ini) / ed.ancho;
  ed.ancho = enRango(ed.ancho * k, Math.min(1, ed.segundos), ed.segundos); ed.ini = enRango(eje - lado * ed.ancho, 0, Math.max(0, ed.segundos - ed.ancho)); pintarEditor();
}
function quitarTrozo() {
  if ($('#ed-quitar').disabled) return; ed.pasos.push(JSON.stringify(ed.cortes));
  if (ed.quitado != null) { ed.cortes.splice(ed.quitado, 1); ed.quitado = null; pintarEditor(); return; }
  const [a, b] = ed.sel, todos = [...ed.cortes, [+a.toFixed(3), +b.toFixed(3)]].sort((x, y) => x[0] - y[0]), juntos = [];
  for (const c of todos) if (juntos.length && c[0] <= juntos.at(-1)[1]) juntos.at(-1)[1] = Math.max(c[1], juntos.at(-1)[1]); else juntos.push([...c]);
  ed.cortes = juntos; ed.sel = null; pintarEditor();
}
{ const c = $('#ed-onda'), en = e => { const r = c.getBoundingClientRect(); return ed.ini + (e.clientX - r.left) / r.width * ed.ancho; }, margen = () => ed.ancho * 9 / c.clientWidth, dentro = t => enRango(t, 0, ed.segundos);
  c.onpointerdown = e => {
    if (!ed.picos || ed.guardando || e.button) return; c.setPointerCapture(e.pointerId); const t = en(e), s = ed.desde === null && ed.sel, k = s ? s.findIndex(b => Math.abs(b - t) < margen()) : -1;
    ed.agarre = k >= 0 ? {fijo: s[1 - k], movio: true} : {fijo: dentro(t), x: e.clientX}; };
  c.onpointermove = e => {
    if (!ed || !ed.picos) return; const g = ed.agarre, t = en(e);
    if (!g) { c.style.cursor = ed.desde === null && ed.sel && ed.sel.some(b => Math.abs(b - t) < margen()) ? 'ew-resize' : ed.cortes.some(([a, b]) => t >= a && t < b) ? 'pointer' : ''; return; }
    if (!g.movio && Math.abs(e.clientX - g.x) < 4) return; g.movio = true; ed.desde = null; ed.quitado = null;
    if (t < ed.ini || t > ed.ini + ed.ancho) ed.ini = enRango(ed.ini + (t < ed.ini ? -.03 : .03) * ed.ancho, 0, Math.max(0, ed.segundos - ed.ancho));
    ed.sel = [Math.min(g.fijo, dentro(t)), Math.max(g.fijo, dentro(t))]; pintarEditor(); };
  c.onpointerup = c.onpointercancel = e => {
    const g = ed && ed.agarre; if (!g) return; ed.agarre = null;
    if (g.movio) { if (ed.sel && ed.sel[1] - ed.sel[0] < .03) ed.sel = null; }
    else { const k = ed.cortes.findIndex(([a, b]) => g.fijo >= a && g.fijo < b); if (ed.desde === null) { ed.sel = null; ed.quitado = k >= 0 ? k : null; } irA(g.fijo); }
    pintarEditor(); };
  c.addEventListener('wheel', e => { if (!ed || !ed.picos) return; e.preventDefault(); if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) { ed.ini = enRango(ed.ini + (e.deltaX || e.deltaY) / 600 * ed.ancho, 0, Math.max(0, ed.segundos - ed.ancho)); pintarEditor(); } else acercar(e.deltaY > 0 ? 1.25 : .8, en(e)); }, {passive: false});
  const todo = $('#ed-todo'), llevar = e => { const r = todo.getBoundingClientRect(), t = dentro((e.clientX - r.left) / r.width * ed.segundos); ed.ini = enRango(t - ed.ancho / 2, 0, Math.max(0, ed.segundos - ed.ancho)); irA(t); };
  todo.onpointerdown = e => { if (ed.picos) { todo.setPointerCapture(e.pointerId); llevar(e); } }; todo.onpointermove = e => { if (ed && ed.picos && todo.hasPointerCapture(e.pointerId)) llevar(e); };
  $('#ed-play').onclick = edTocar; $('#ed-mas').onclick = () => acercar(.5); $('#ed-menos').onclick = () => acercar(2); $('#ed-quitar').onclick = quitarTrozo;
  $('#ed-marcar').onclick = () => { if (ed.desde === null) { ed.desde = edPos(); ed.sel = null; ed.quitado = null; } else { const s = marcado(); ed.desde = null; ed.sel = s[1] - s[0] >= .03 ? s : null; } pintarEditor(); };
  $('#ed-deshacer').onclick = () => { if (!ed.pasos.length) return; ed.cortes = JSON.parse(ed.pasos.pop()); ed.quitado = null; pintarEditor(); };
  $('#ed-oir').onclick = () => { const v = ed.quitado != null ? ed.cortes[ed.quitado] : ed.sel; audio.pause(); sonar('editor', ed.url, v[0], v[1]); };
  $$('[name=ed-hueco]').forEach(r => r.onchange = () => { ed.silencio = !!r.value; audio.muted = false; pintarEditor(); });
  $('#editor').onkeydown = e => {
    if (!ed || !ed.picos || ed.guardando) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') { e.preventDefault(); $('#ed-deshacer').onclick(); }
    else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); quitarTrozo(); }
    else if (e.key === ' ' && !e.target.closest('button,input')) { e.preventDefault(); edTocar(); }
    else if (/^Arrow(Left|Right)$/.test(e.key) && !e.target.closest('input')) { e.preventDefault(); irA(edPos() + (e.key === 'ArrowLeft' ? -1 : 1) * (e.shiftKey ? .1 : 1)); } };
  const salir = () => $('#editor').close(), pregunta = $('#ed-cancelar'); confirmar(pregunta, '¿Salir sin guardar?', async () => { pregunta.textContent = T('Cancelar'); pregunta.classList.remove('seguro'); salir(); });
  const armar = pregunta.onclick; pregunta.onclick = () => { if (ed && ed.guardando) return; if (!ed || !cambiado()) salir(); else armar(); };
  $('#editor').addEventListener('cancel', e => { if (ed && (cambiado() || ed.guardando)) { e.preventDefault(); pregunta.click(); } });
  $('#editor').addEventListener('close', () => { if (est.sonando === 'editor') callar(); ed = null; ondas(); });
  $('#ed-guardar').onclick = async () => {
    const mio = ed; callar(); mio.guardando = true; mio.desde = null; $('#ed-error').hidden = true; $('#ed-guardar').textContent = T('Guardando…'); pintarEditor();
    try { await mio.guardar({cortes: mio.cortes, silencio: !!mio.silencio}); if (ed === mio) salir(); }
    catch (e) { mio.guardando = false; $('#ed-guardar').textContent = T('Guardar'); $('#ed-error').textContent = e.message; $('#ed-error').hidden = false; pintarEditor(); }
  };
}

/* mostrar u ocultar la lista, y recargarla desde la carpeta */
function panel(abierto) {
  document.body.classList.toggle('sin-panel', !abierto); memoria.poner({panel: abierto});
  const b = $('#panel'), t = abierto ? T('Ocultar tus audios') : T('Mostrar tus audios');
  b.title = t; b.setAttribute('aria-label', t); b.setAttribute('aria-expanded', abierto); if (abierto) b.classList.remove('aviso');
  pintarCinta(); pintarCorte(); if (abierto) ondas();
}
/* boton de arriba: todo de nuevo, y reinicia Voxforma si se actualizo */
let webVista = null;
async function recargarTodo() {
  const r = await api('recargar', {method: 'POST'});
  if (r.reinicia) { avisar('listo', T('Actualizando Voxforma…'), true); return; }     // mirar() ve la version nueva y recarga la pagina
  const s = await api('estado');
  if (!s.trabajo && webVista && s.web !== webVista) { location.reload(); return; }
  await recargar(); await cargarVoces(); await mirar();
  avisar('listo', T('Todo al día. Voces: {a}. Modelos para separar: {b}. Audios: {c}.', {a: est.voces.length, b: est.modelos.length, c: est.res.length}), true);
  clearTimeout(recargarTodo.t); recargarTodo.t = setTimeout(() => avisar('listo', null), 4000);
}
async function recargar() {
  const ids = l => l.map(r => r.id + (r.pistas ? ':' + r.pistas.length : '')).join(), nueva = await api('resultados');
  if (ids(nueva) !== ids(est.res)) {
    const s = est.sonando || '';
    if (s.startsWith('res:') && !nueva.some(r => s.startsWith('res:' + r.id))) { audio.pause(); audio.removeAttribute('src'); audio.load(); est.sonando = null; }
    await cargarResultados();
  }
  const mods = await api('separadores'); if (ids(mods) !== ids(est.modelos)) { est.modelos = mods; pintarTareas(); pintarMusica(); }
  const voces = await api('applio');
  if (ids(voces) !== ids(est.voces)) { est.voces = voces; if (!voces.some(v => v.id === est.applio)) est.applio = null; pintarApplio(); receta(); pintarCinta(); }
}

/* ajustes de Applio */
const AJ = ['semitonos', 'parecido', 'proteccion', 'volumen'], CAS = ['limpiar', 'dividir', 'autotune'];
const ajustes = () => ({voz: est.applio, formantes: +$('[name=formantes]:checked').value * $('#fuerza').value, ajuste: $('[name=ajuste]:checked').value, metodo: $('#metodo').value,
  ...Object.fromEntries(AJ.map(k => [k, +$('#' + k).value])), ...Object.fromEntries(CAS.map(k => [k, $('#' + k).checked]))});
function mostrarAjustes() { $('#caja-fuerza').hidden = !+$('[name=formantes]:checked').value; $('output[for=fuerza]').textContent = `${$('#fuerza').value} %`; for (const k of AJ) { const v = +$('#' + k).value; $(`output[for=${k}]`).textContent = k === 'semitonos' ? (v === 0 ? T('Sin cambio') : T(Math.abs(v) > 1 ? '{n} semitonos' : '{n} semitono', {n: (v > 0 ? '+' : '') + v})) : `${Math.round(v / (k === 'proteccion' ? .5 : 1) * 100)} %`; } }
function ponerAjustes(a) {
  for (const k of AJ) if (a[k] != null) $('#' + k).value = a[k];
  for (const k of CAS) $('#' + k).checked = !!a[k];
  if (a.metodo) $('#metodo').value = a.metodo;
  $(`[name=formantes][value="${Math.sign(a.formantes || 0)}"]`).checked = true; if (a.formantes) $('#fuerza').value = Math.abs(a.formantes);
  const r = $(`[name=ajuste][value=${a.ajuste === 'grave' || a.ajuste === 'aguda' ? a.ajuste : 'igual'}]`); r.checked = true; mostrarAjustes();
}

/* ventana de ajustes */
function campana() {
  const c = new AudioContext();
  [660, 880].forEach((f, i) => { const o = c.createOscillator(), g = c.createGain(), t = c.currentTime + i * .16; o.frequency.value = f; g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(.18, t + .02); g.gain.exponentialRampToValueAtTime(.001, t + .7); o.connect(g).connect(c.destination); o.start(t); o.stop(t + .75); });
  setTimeout(() => c.close(), 1500);
}
function medidas() { const w = innerWidth / AJUSTES.texto; for (const n of [1380, 1100, 820]) for (const e of [document.body]) e.classList.toggle('m' + n, w <= n); }
function redibujar() { medidas(); pintarCinta(); pintarCorte(); ondas(); pintarEditor(); }
function pintarConfig() {
  $$('[data-idioma-op]').forEach(b => { const si = b.dataset.idiomaOp === AJUSTES.idioma; b.setAttribute('role', 'radio'); b.setAttribute('aria-checked', si); if (si) { const s = $('#abrir-idiomas span'); s.textContent = b.textContent; s.lang = b.lang; } });
  for (const k of ['texto', 'ventana']) $$(`[name=c-${k}]`).forEach(i => i.checked = i.value === String(AJUSTES[k]));
  $$('[data-tema-op]').forEach(b => { b.setAttribute('role', 'radio'); b.setAttribute('aria-checked', b.dataset.temaOp === AJUSTES.tema); });
  const op = $(`[data-tema-op="${AJUSTES.tema}"]`), caja = $('#abrir-temas'); caja.querySelector('i').replaceWith(op.querySelector('i').cloneNode()); caja.querySelector('span').textContent = op.querySelector('span').textContent;
  $('#c-negro').checked = AJUSTES.negro; $('#ayuda-negro').textContent = T('Los colores del tema quedan solo en los botones y los detalles.') + (document.documentElement.dataset.tema === 'claro' ? ' ' + T('Con el tema claro no hace nada.') : '');
  $('#c-sonido').checked = AJUSTES.sonido; $('#c-fondo').checked = AJUSTES.fondo; $('#c-soltar').value = AJUSTES.soltar;
}
function aplicarAjustes() { ponerTema(); leerColores(); pintarConfig(); redibujar(); }
/* sin nada elegido a mano, la voz lee en el idioma del programa. Las voces no hablan indonesio ni hindi */
const idiomaVoz = () => { if (!memoria.leer().idioma) $('#idioma').value = {es: 'Spanish', pt: 'Portuguese', fr: 'French', de: 'German', it: 'Italian', ru: 'Russian'}[AJUSTES.idioma] || 'English'; };
const traerIdioma = i => i === 'es' || IDIOMAS[i] ? null : new Promise(ya => document.head.append(el('script', {src: `idiomas/${i}.js?v=${VERSION}`, onload: ya, onerror: ya})));
function cambiarIdioma() {
  idiomaVoz();
  traducirFijos(); pintarFichas(); [pintarRef, pintarConv, pintarSep, pintarEnt].forEach(f => f()); $('#ayuda-soltar').textContent = T(SOLTAR);
  modo(est.modo, true); pintarTareas(); pintarGuardadas(); mostrarAjustes(); cuenta(); panel(!document.body.classList.contains('sin-panel')); return cargarResultados();
}
const SOLTAR = 'Suéltala antes de abrir un juego u otro programa que la use. El siguiente audio tardará un poco más en empezar.';
const ajustar = intentar(async d => { const antes = AJUSTES.idioma; const n = await api('ajustes', {json: d}); await traerIdioma(n.idioma); Object.assign(AJUSTES, n); aplicarAjustes(); if (antes !== AJUSTES.idioma) { await cambiarIdioma(); pintarConfig(); decirFunciones(''); await pintarFunciones(); } });
$('#abrir-config').onclick = () => { verTemas(false); verIdiomas(false); verFunciones(false); pintarConfig(); decirFunciones(''); pintarFunciones().catch(() => {}); $('#ayuda-soltar').textContent = T(SOLTAR); $('#config').showModal(); };
if (APOYO) {
  $('#caja-apoyo').hidden = false; $('#ir-apoyo').href = APOYO; $('#ver-apoyo').textContent = APOYO.replace(/^https:\/\/(www\.)?/, '');
  $('#abrir-apoyo').onclick = () => { $('#ir-apoyo').textContent = T('Donar con {n}', {n: /paypal/.test(APOYO) ? 'PayPal' : /ko-fi/.test(APOYO) ? 'Ko-fi' : 'GitHub'}); $('#apoyo').showModal(); };
  $('#cerrar-apoyo').onclick = $('#ir-apoyo').onclick = () => $('#apoyo').close();
  $('#apoyo').onclick = e => { if (e.target === $('#apoyo')) $('#apoyo').close(); };
}
$('#cerrar-config').onclick = () => $('#config').close();
$('#config').onclick = e => { if (e.target === $('#config')) $('#config').close(); };
for (const k of ['texto', 'ventana']) $$(`[name=c-${k}]`).forEach(i => i.onchange = () => ajustar({[k]: k === 'texto' ? +i.value : i.value}));
const verFunciones = si => { $('#caja-funciones').hidden = !si; $('#abrir-funciones').setAttribute('aria-expanded', si); };
$('#abrir-funciones').onclick = () => { verFunciones($('#caja-funciones').hidden); if (!$('#caja-funciones').hidden) $('#caja-funciones').scrollIntoView({behavior: quieto ? 'auto' : 'smooth', block: 'nearest'}); };
const verIdiomas = si => { $('#idiomas').hidden = !si; $('#abrir-idiomas').setAttribute('aria-expanded', si); };
$('#abrir-idiomas').onclick = () => verIdiomas($('#idiomas').hidden);
$$('[data-idioma-op]').forEach(b => b.onclick = () => { verIdiomas(false); $('#abrir-idiomas').focus(); ajustar({idioma: b.dataset.idiomaOp}); });
const verTemas = si => { $('#temas').hidden = !si; $('#abrir-temas').setAttribute('aria-expanded', si); };
$('#abrir-temas').onclick = () => { verTemas($('#temas').hidden); if (!$('#temas').hidden) $('#temas').scrollIntoView({behavior: quieto ? 'auto' : 'smooth', block: 'nearest'}); };
$$('[data-tema-op]').forEach(b => b.onclick = () => { ajustar({tema: b.dataset.temaOp}); verTemas(false); $('#abrir-temas').focus(); });
$('#c-negro').onchange = () => ajustar({negro: $('#c-negro').checked});
$('#c-sonido').onchange = () => { if ($('#c-sonido').checked) campana(); ajustar({sonido: $('#c-sonido').checked}); };
$('#c-fondo').onchange = () => ajustar({fondo: $('#c-fondo').checked});
$('#c-soltar').onchange = () => ajustar({soltar: +$('#c-soltar').value});
$('#soltar-ya').onclick = async () => { try { await api('soltar-gpu', {method: 'POST'}); $('#ayuda-soltar').textContent = T('Listo: la tarjeta gráfica está libre.'); } catch (e) { $('#ayuda-soltar').textContent = e.message; } };
$('#c-audios').onclick = intentar(() => api('abrir-carpeta', {method: 'POST'}));
$('#c-voces').onclick = intentar(() => api('abrir-carpeta?cual=voces', {method: 'POST'}));
confirmar($('#de-fabrica'), '¿Restaurar todo?', () => { $('#de-fabrica').textContent = T('Restaurar los ajustes de fábrica'); $('#de-fabrica').classList.remove('seguro'); return ajustar({idioma: AJUSTES.idioma, tema: 'oscuro', negro: false, texto: 1, ventana: 'maximizada', sonido: false, soltar: 10, fondo: false}); });
matchMedia('(prefers-color-scheme: light)').addEventListener('change', () => { if (AJUSTES.tema === 'sistema') aplicarAjustes(); });

/* generar */
let seguro = 0, cancelado = false;
$('#nombre-ent').addEventListener('input', () => receta());
$('#form').onsubmit = intentar(async e => {
  e.preventDefault();
  if (est.trabajo) {
    if (est.trabajo.muestra && !seguro) { seguro = setTimeout(() => { seguro = 0; receta(); }, 4000); $('#generar').textContent = T('¿Perder lo entrenado?'); return; }
    clearTimeout(seguro); seguro = 0; cancelado = true; await api('cancelar', {method: 'POST'}); return; }
  if (est.modo === 'entrenar') {
    if (preparadoVale()) await api('entrenar', {json: {nombre: $('#nombre-ent').value, calidad: $('[name=calidad]:checked').value, entreno: est.entreno.id}});
    else await api('preparar-voz', {json: {audios: est.ent.map(({id, nombre, segundos}) => ({id, nombre, segundos})), limpiar: $('#limpiar-ent').checked, solo: $('#solo-ent').checked}});
    $('#terminar').disabled = false; await mirar(); return;
  }
  const p = {tipo: est.modo, applio: est.applio ? ajustes() : null, texto: $('#texto').value, idioma: $('#idioma').value};
  if (est.modo === 'inventar') Object.assign(p, {descripcion: $('#descripcion').value, versiones: +$('#versiones').value});
  if (est.modo === 'clonar') p.referencia = est.guardada ? {voz: est.guardada} : est.ref ? {audio: est.ref.id, nombre: est.ref.nombre, inicio: +$('#ini').value, fin: +$('#fin').value, texto: $('#ref-texto').value} : null;
  if (est.modo === 'convertir' && est.conv) Object.assign(p, {musica: conMusica(), coros: $('#coros').checked, audio: est.conv.id, resultado: est.conv.resultado, nombre: est.conv.nombre});
  if (est.modo === 'separar') { Object.assign(p, {tarea: est.tarea, modelo: $('#modelo-uvr').value, silencios: !!$('[name=personas]:checked').value}); if (est.sep) Object.assign(p, {audio: est.sep.id, resultado: est.sep.resultado, nombre: est.sep.nombre}); }
  await api('generar', {json: p});
  est.nuevos = []; await mirar();
});

let vistos = '', vistoEnt = false, versionVista = null;
async function mirar() {
  let s;
  try { s = await api('estado'); } catch (e) { est.trabajo = null; receta(); avisar('cerrado', e.message, true); return; }
  avisar('cerrado', null);
  if (versionVista && s.version !== versionVista) { location.reload(); return; }
  versionVista = s.version; $('#caja-solo').hidden = !s.huellas; webVista ||= s.web;
  avisar('otro', s.otro_servidor ? T('El otro servidor de Qwen3-TTS está abierto y ocupa la tarjeta gráfica. Cierra su ventana negra para que Voxforma no se quede sin memoria.') : null, true);
  avisar('faltan', s.faltan.length ? T('Falta {n}. Puede que se haya movido o borrado algo de la carpeta Voxforma.', {n: s.faltan.map(x => T(x)).join(', ')}) : null, true);
  pintarDescarga(s.descarga, s.funciones); $('#peso-oido').hidden = s.oido;
  if (ponerFunciones(s.funciones)) { await recargar(); await cargarResultados(); if ($('#config').open) await pintarFunciones(); }
  const antes = est.trabajo, idEnt = (est.entreno || {}).id; est.trabajo = s.trabajo; est.entreno = s.entreno;
  if (!vistoEnt) { vistoEnt = true; if (s.entreno && s.entreno.fase === 'preparado') { est.ent = s.entreno.lista; $('#limpiar-ent').checked = s.entreno.limpiar; $('#solo-ent').checked = s.entreno.solo; } } // la ventana se volvio a abrir
  if (!antes !== !s.trabajo) pintarCinta();
  if (antes || s.trabajo) receta();
  if (est.modo === 'entrenar' && (antes || s.trabajo) || idEnt !== (s.entreno || {}).id) {
    pintarEntreno();
    if (idEnt !== (s.entreno || {}).id) { receta(); pintarCinta(); if (antes) { if (s.entreno.fase === 'listo') { $('#nombre-ent').value = ''; est.ent = []; $('#limpiar-ent').checked = $('#solo-ent').checked = true; await recargar(); pintarEntreno(); receta(); } $(s.entreno.fase === 'listo' ? '#en-marcha' : '#preparado').scrollIntoView({behavior: quieto ? 'auto' : 'smooth', block: 'nearest'}); } }
  }
  if (s.resultados.join() !== vistos) { vistos = s.resultados.join(); if (vistos) { est.nuevos = s.resultados; await cargarResultados(); if (document.body.classList.contains('sin-panel')) $('#panel').classList.add('aviso'); } }
  if (antes && !s.trabajo && !cancelado && AJUSTES.sonido) campana();
  if (!s.trabajo) cancelado = false;
  if (antes && !s.trabajo && s.error) avisar('error', T(s.error));
}

/* inicio */
const FICHAS = ['mujer joven', 'hombre mayor', 'niña', 'voz grave', 'voz ronca', 'acento latino neutro', 'habla despacio', 'habla rápido', 'susurrando', 'alegre y con energía', 'triste', 'misteriosa', 'narrador de documental', 'locutor de radio'];
const cuenta = () => { const n = $('#texto').value.trim().length; $('#cuenta').textContent = n ? T('Unos {n} de audio', {n: reloj(Math.max(1, n / 15))}) : ''; };
const pintarFichas = () => $('#fichas').replaceChildren(...FICHAS.map(x => T(x)).map(f => el('button', {type: 'button', className: 'ficha', textContent: f, onclick: () => {
  const d = $('#descripcion'), v = d.value.trim(); d.value = v ? v.replace(/[,.]$/, '') + ', ' + f : f[0].toUpperCase() + f.slice(1); d.dispatchEvent(new Event('input')); }})));
pintarFichas();
$$('nav button').forEach(b => b.onclick = () => modo(b.dataset.modo));
$('#panel').onclick = () => panel(document.body.classList.contains('sin-panel'));
$('#recargar').onclick = intentar(async () => { const b = $('#recargar'); b.classList.remove('gira'); void b.offsetWidth; b.classList.add('gira'); await recargarTodo(); });
addEventListener('focus', () => recargar().catch(() => {}));
$('#carpeta-voces').onclick = intentar(() => api('abrir-carpeta?cual=voces', {method: 'POST'}));
$('#anadir-voz').onclick = () => $('#archivo-voz').click();
$('#archivo-voz').onchange = intentar(async () => {
  const fs = [...$('#archivo-voz').files], b = $('#anadir-voz'); $('#archivo-voz').value = ''; if (!fs.length) return;
  const d = new FormData(); fs.forEach(f => d.append('archivos', f, f.name));
  b.disabled = true; b.textContent = T('Añadiendo…');
  try { const r = await api('voces-rvc', {method: 'POST', body: d}); est.voces = await api('applio'); est.applio = r.voces[0]; memoria.poner({applio: est.applio}); pintarApplio(); receta(); pintarCinta();
    $('#ayuda-voz').textContent = T('Voz añadida: {n}.', {n: est.voces.find(v => v.id === est.applio).nombre}); }
  finally { b.disabled = false; b.textContent = T('Añadir voz'); }
});
$('#carpeta').onclick = intentar(() => api('abrir-carpeta', {method: 'POST'}));
{ const m = memoria.leer(); medidas();
  idiomaVoz();
  for (const k of ['descripcion', 'texto', 'idioma']) { if (m[k]) $('#' + k).value = m[k]; $('#' + k).addEventListener('input', () => memoria.poner({[k]: $('#' + k).value})); }
  $('#texto').addEventListener('input', cuenta); cuenta();
  if (m.ajustes) ponerAjustes(m.ajustes); mostrarAjustes();
  $('#ajustes').addEventListener('input', () => { mostrarAjustes(); memoria.poner({ajustes: ajustes()}); });
  $$('[name=personas]').forEach(r => r.checked = r.value === (m.personas || ''));
  if (TAREAS[m.tarea]) est.tarea = m.tarea; pintarTareas(); if (m.coros === false) $('#coros').checked = false;
  est.funciones = FUNCIONES; $$('nav button').forEach(b => b.hidden = !hay(b.dataset.modo));
  modo(hay(m.modo) ? m.modo : FUNCIONES[0] || 'inventar');
  panel(m.panel !== false);
  addEventListener('resize', redibujar);
  intentar(async () => {
    est.modelos = await api('separadores'); pintarTareas();
    est.voces = await api('applio'); if (hay('convertir') && est.voces.some(v => v.id === m.applio)) est.applio = m.applio;
    pintarApplio(); receta(); pintarCinta(); await cargarVoces(); vistos = (await api('estado')).resultados.join(); await cargarResultados(); await mirar();
    setInterval(mirar, 1000);
  })();
}

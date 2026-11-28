// Cliente de la API. Con VITE_USE_MOCK=true usa datos simulados en memoria.
const BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000';
export const MOCK = import.meta.env.VITE_USE_MOCK === 'true';
let token = null; // el token vive solo en memoria, no en localStorage
export const setToken = t => { token = t; };

async function real(method, path, body) {
  const r = await fetch(BASE + path, {
    method,
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: 'Bearer ' + token } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    let m = 'Error ' + r.status;
    try { const j = await r.json(); if (typeof j.detail === 'string') m = j.detail; } catch { /* sin cuerpo */ }
    throw Object.assign(new Error(m), { status: r.status });
  }
  return r.status === 204 ? null : r.json();
}

// ---------- Simulación (solo para demostración) ----------
const db = { n: 0, p: [], log: [] };
const U = { recepcion: 'Recepción', triage: 'Enfermería', medico: 'Médico', admin: 'Administrador' };
const bad = (m, s = 400) => { throw Object.assign(new Error(m), { status: s }); };
const log = (a, c) => db.log.unshift({ fecha: new Date().toISOString(), rol: token || 'público', accion: a, codigo_turno: c });
const need = r => { if (token !== r) bad('Acción no permitida para este rol', 403); };
const queue = () => db.p.filter(p => p.estado === 'en_cola').sort((a, b) => a.categoria - b.categoria || a.llegada - b.llegada);
const pub = p => ({ id: p.id, codigo_turno: p.codigo, nombre: p.nombre, estado: p.estado });
const full = p => ({ ...pub(p), motivo: p.motivo, categoria: p.categoria, vitales: p.v, llegada: p.llegada });
const add = (b, ago = 0) => {
  if (!b.nombre || !b.rut || !b.motivo) bad('Faltan datos', 422);
  const p = { id: ++db.n, codigo: 'A-' + String(db.n).padStart(3, '0'), nombre: b.nombre, rut: b.rut, motivo: b.motivo, estado: 'esperando_triage', categoria: null, llegada: Date.now() - ago * 60000, v: null };
  db.p.push(p); return p;
};
[['María González Pérez', '12345678-5', 'Dolor abdominal intenso', 40, 3], ['José Soto Rojas', '9876543-3', 'Dificultad para respirar', 30, 2], ['Pedro Araya Lagos', '11222333-9', 'Esguince de tobillo', 10, 0]].forEach(([nombre, rut, motivo, ago, c]) => {
  const p = add({ nombre, rut, motivo }, ago);
  if (c) { p.categoria = c; p.estado = 'en_cola'; p.v = { fc: 100, pas: 120, spo2: 95, temperatura: 37 }; }
});

async function mock(m, path, b) {
  await new Promise(r => setTimeout(r, 120));
  let x;
  if (path === '/api/auth/login') {
    if (!U[b.username] || b.password !== 'demo1234') bad('Usuario o contraseña incorrectos', 401);
    return { access_token: b.username, rol: b.username, nombre: U[b.username] };
  }
  if (path === '/api/publico/ingreso') { const p = add(b); log('Ingreso autónomo', p.codigo); return pub(p); }
  if (path === '/api/pantalla') {
    return {
      llamados: db.p.filter(p => p.estado === 'llamado' || p.estado === 'en_box').map(p => ({ codigo_turno: p.codigo, box: 'Box 1' })),
      proximos: queue().slice(0, 6).map((p, i) => ({ codigo_turno: p.codigo, espera_min: 5 + i * 8 })),
      pendientes: db.p.filter(p => p.estado === 'esperando_triage').length,
    };
  }
  if (path === '/api/atenciones') {
    need('recepcion');
    if (m === 'POST') { const p = add(b); log('Ingreso de paciente', p.codigo); return pub(p); }
    return db.p.slice().reverse().map(pub);
  }
  if (path === '/api/triage/pendientes') {
    need('triage');
    return db.p.filter(p => p.estado === 'esperando_triage').map(p => ({ id: p.id, codigo_turno: p.codigo, nombre: p.nombre, rut: p.rut, motivo: p.motivo, llegada: p.llegada }));
  }
  if ((x = path.match(/^\/api\/triage\/(\d+)$/))) {
    need('triage');
    const p = db.p.find(q => q.id === +x[1] && q.estado === 'esperando_triage');
    if (!p) bad('Atención no encontrada', 404);
    p.v = { fc: b.fc, pas: b.pas, spo2: b.spo2, temperatura: b.temperatura }; p.categoria = b.categoria_final; p.estado = 'en_cola';
    log('Categorización C' + p.categoria, p.codigo); return pub(p);
  }
  if (path === '/api/cola') {
    need('medico');
    const a = db.p.find(p => p.estado === 'llamado' || p.estado === 'en_box');
    return { actual: a ? full(a) : null, cola: queue().map(full) };
  }
  if (path === '/api/medico/llamar') {
    need('medico');
    if (db.p.some(p => p.estado === 'llamado' || p.estado === 'en_box')) bad('Finaliza la atención actual antes de llamar al siguiente', 409);
    const p = queue()[0]; if (!p) bad('No hay pacientes en cola', 404);
    p.estado = 'llamado'; log('Llamado a Box 1', p.codigo); return full(p);
  }
  if ((x = path.match(/^\/api\/medico\/(\d+)\/(ingreso-box|finalizar)$/))) {
    need('medico');
    const p = db.p.find(q => q.id === +x[1]); if (!p) bad('Atención no encontrada', 404);
    p.estado = x[2] === 'finalizar' ? 'atendido' : 'en_box';
    log(x[2] === 'finalizar' ? 'Atención finalizada' : 'Ingreso a box', p.codigo); return full(p);
  }
  if (path === '/api/auditoria') { need('admin'); return db.log.slice(0, 50); }
  return bad('Ruta no encontrada', 404);
}

export const api = (method, path, body) => (MOCK ? mock(method, path, body) : real(method, path, body));

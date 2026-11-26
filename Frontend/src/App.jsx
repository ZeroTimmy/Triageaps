import { useState, useEffect, useCallback } from 'react';
import { api, setToken, MOCK } from './api.js';

const CATN = { 1: 'C1 Riesgo vital', 2: 'C2 Emergencia', 3: 'C3 Urgencia', 4: 'C4 Urgencia menor', 5: 'C5 Sin urgencia' };
const ESTADO = { esperando_triage: 'Esperando triage', en_cola: 'En cola', llamado: 'Llamado', en_box: 'En box', atendido: 'Atendido' };
const ROL = { recepcion: 'Recepción', triage: 'Enfermería de Triage', medico: 'Médico de Box', admin: 'Administrador' };
const RNG = { fc: [20, 250], pas: [40, 260], spo2: [50, 100], temperatura: [30, 43] };

const dv = b => { let s = 0, m = 2; for (let i = b.length - 1; i >= 0; i--) { s += +b[i] * m; m = m === 7 ? 2 : m + 1; } const r = 11 - (s % 11); return r === 11 ? '0' : r === 10 ? 'K' : String(r); };
const rutOk = r => { r = r.replace(/[.\s-]/g, '').toUpperCase(); return /^\d{7,8}[\dK]$/.test(r) && dv(r.slice(0, -1)) === r.slice(-1); };
const sugerir = v => (v.spo2 < 85 || v.pas < 70 ? 1 : v.spo2 < 90 || v.fc > 150 || v.fc < 40 || v.pas < 80 ? 2 : v.spo2 < 94 || v.fc > 120 || v.temperatura >= 39.5 || v.pas < 90 ? 3 : v.temperatura >= 38 || v.fc > 100 ? 4 : 5);
const mins = t => Math.max(0, Math.round((Date.now() - new Date(t)) / 60000));

function usePoll(path, ms = 5000) {
  const [data, setData] = useState(null);
  const [err, setErr] = useState('');
  const load = useCallback(async () => {
    try { setData(await api('GET', path)); setErr(''); } catch (e) { setErr(e.message); }
  }, [path]);
  useEffect(() => { load(); const t = setInterval(load, ms); return () => clearInterval(t); }, [load, ms]);
  return [data, err, load];
}

const Msg = ({ m }) => (m ? <p className={m.bad ? 'bad' : 'ok'} role="status">{m.t}</p> : null);
const Err = ({ e }) => (e ? <p className="bad" role="alert">{e}</p> : null);
const Table = ({ heads, rows }) => (
  <div className="scroll"><table>
    <thead><tr>{heads.map(h => <th key={h}>{h}</th>)}</tr></thead>
    <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody>
  </table></div>
);

function Login({ onLogin }) {
  const [f, setF] = useState({ username: '', password: '' });
  const [msg, setMsg] = useState(null);
  const submit = async e => {
    e.preventDefault();
    try {
      const r = await api('POST', '/api/auth/login', f);
      setToken(r.access_token); onLogin({ rol: r.rol, nombre: r.nombre });
    } catch (x) { setMsg({ bad: true, t: x.message }); }
  };
  return (
    <main className="narrow">
      <h1>Triage y turnos APS</h1>
      <form className="card" onSubmit={submit}>
        <h2>Iniciar sesión</h2>
        <label>Usuario<input value={f.username} onChange={e => setF({ ...f, username: e.target.value })} autoComplete="username" maxLength={50} /></label>
        <label>Contraseña<input type="password" value={f.password} onChange={e => setF({ ...f, password: e.target.value })} autoComplete="current-password" maxLength={128} /></label>
        <Msg m={msg} />
        <button className="primary" type="submit">Entrar</button>
      </form>
      {MOCK && <p className="dim">Modo demostración con datos simulados. Usuarios: recepcion, triage, medico, admin. Contraseña: demo1234.</p>}
      <p className="dim"><a href="#/totem">Ver tótem de ingreso</a> · <a href="#/sala">Ver pantalla de sala</a></p>
    </main>
  );
}

function IngresoForm({ path, big }) {
  const [f, setF] = useState({ nombre: '', rut: '', motivo: '' });
  const [msg, setMsg] = useState(null);
  const set = k => e => setF({ ...f, [k]: e.target.value });
  const submit = async e => {
    e.preventDefault();
    const n = f.nombre.trim(), r = f.rut.trim(), m = f.motivo.trim(), err = [];
    if (n.length < 3 || n.length > 80 || !/^[\p{L}\s.'’-]+$/u.test(n)) err.push('Escribe un nombre válido.');
    if (!rutOk(r)) err.push('El RUT no es válido.');
    if (m.length < 3 || m.length > 200) err.push('El motivo debe tener entre 3 y 200 caracteres.');
    if (err.length) return setMsg({ bad: true, t: err.join(' ') });
    try {
      const a = await api('POST', path, { nombre: n, rut: r, motivo: m });
      setMsg({ t: 'Turno emitido', code: a.codigo_turno }); setF({ nombre: '', rut: '', motivo: '' });
    } catch (x) { setMsg({ bad: true, t: x.message }); }
  };
  return (
    <form className={'card' + (big ? ' big-form' : '')} onSubmit={submit} noValidate>
      <h2>Ingreso de paciente</h2>
      <label>Nombre completo<input value={f.nombre} onChange={set('nombre')} maxLength={80} autoComplete="off" /></label>
      <label>RUT, por ejemplo 12.345.678-5<input value={f.rut} onChange={set('rut')} maxLength={12} autoComplete="off" /></label>
      <label>Motivo de consulta<textarea value={f.motivo} onChange={set('motivo')} maxLength={200} rows={3} /></label>
      <Msg m={msg && !msg.code ? msg : null} />
      {msg?.code && <p className="ticket">Tu turno es <b>{msg.code}</b>. Espera a ser llamado en pantalla.</p>}
      <button className="primary" type="submit">Emitir turno</button>
    </form>
  );
}

function Recepcion() {
  const [lista, err] = usePoll('/api/atenciones');
  return (<>
    <IngresoForm path="/api/atenciones" />
    <div className="card"><h2>Pacientes del día</h2><Err e={err} />
      {lista?.length ? <Table heads={['Turno', 'Paciente', 'Estado']} rows={lista.map(p => [p.codigo_turno, p.nombre, ESTADO[p.estado]])} /> : <p className="dim">Aún no hay ingresos.</p>}
      <p className="dim">Recepción no ve el motivo de consulta ni los signos vitales.</p>
    </div>
  </>);
}

function Triage() {
  const [lista, err, reload] = usePoll('/api/triage/pendientes');
  const [sel, setSel] = useState(null);
  const [v, setV] = useState({ fc: '', pas: '', spo2: '', temperatura: '' });
  const [cat, setCat] = useState(5);
  const [touched, setTouched] = useState(false);
  const [msg, setMsg] = useState(null);
  const nums = () => {
    const o = {};
    for (const k in RNG) { const x = parseFloat(v[k]); if (!Number.isFinite(x) || x < RNG[k][0] || x > RNG[k][1]) return null; o[k] = x; }
    return o;
  };
  const n = nums(), s = n ? sugerir(n) : null;
  useEffect(() => { if (s && !touched) setCat(s); }, [s, touched]);
  const pick = p => { setSel(p); setV({ fc: '', pas: '', spo2: '', temperatura: '' }); setTouched(false); setMsg(null); };
  const save = async e => {
    e.preventDefault();
    if (!n) return setMsg({ bad: true, t: 'Revisa los signos vitales: faltan datos o están fuera de rango.' });
    try {
      await api('POST', '/api/triage/' + sel.id, { ...n, categoria_final: Number(cat) });
      setMsg({ t: 'Paciente ' + sel.codigo_turno + ' categorizado como C' + cat + '.' }); setSel(null); reload();
    } catch (x) { setMsg({ bad: true, t: x.message }); }
  };
  const fv = (l, k, step) => <label>{l}<input type="number" step={step} value={v[k]} onChange={e => setV({ ...v, [k]: e.target.value })} /></label>;
  return (<>
    <div className="card"><h2>Pacientes por evaluar ({lista?.length ?? 0})</h2><Err e={err} />
      {lista?.map(p => (
        <button key={p.id} className={'item' + (sel?.id === p.id ? ' on' : '')} onClick={() => pick(p)}>
          <b>{p.codigo_turno}</b> {p.nombre}, espera {mins(p.llegada)} min
        </button>
      ))}
      {lista?.length === 0 && <p className="dim">No hay pacientes esperando triage.</p>}
      <Msg m={msg} />
    </div>
    {sel && (
      <form className="card" onSubmit={save} noValidate>
        <h2>Evaluación de {sel.codigo_turno}</h2>
        <p><b>{sel.nombre}</b>, RUT {sel.rut}</p>
        <p>Motivo: {sel.motivo}</p>
        <div className="g4">{fv('FC (lpm)', 'fc', 1)}{fv('PAS (mmHg)', 'pas', 1)}{fv('SpO₂ (%)', 'spo2', 1)}{fv('Temperatura (°C)', 'temperatura', 0.1)}</div>
        <p className="dim">{s ? 'Sugerencia del sistema: ' + CATN[s] + '. Enfermería valida o cambia la categoría.' : 'Ingresa los signos vitales para ver la sugerencia.'}</p>
        <label>Categoría clínica
          <select value={cat} onChange={e => { setCat(e.target.value); setTouched(true); }}>
            {[1, 2, 3, 4, 5].map(c => <option key={c} value={c}>{CATN[c]}</option>)}
          </select>
        </label>
        <button className="primary" type="submit">Confirmar categoría</button>
      </form>
    )}
  </>);
}

function Medico() {
  const [d, err, reload] = usePoll('/api/cola', 3000);
  const [msg, setMsg] = useState(null);
  const run = async (m, p) => { try { await api(m, p); setMsg(null); } catch (x) { setMsg({ bad: true, t: x.message }); } reload(); };
  const a = d?.actual;
  return (<>
    <div className="card"><h2>Box 1</h2><Err e={err} /><Msg m={msg} />
      {a ? (<>
        <p className="big">{a.codigo_turno}, {ESTADO[a.estado].toLowerCase()}</p>
        <p><span className={'chip c' + a.categoria}>C{a.categoria}</span><b>{a.nombre}</b></p>
        <p>Motivo: {a.motivo}</p>
        {a.vitales && <p>FC {a.vitales.fc} lpm, PAS {a.vitales.pas} mmHg, SpO₂ {a.vitales.spo2}%, temperatura {a.vitales.temperatura} °C</p>}
        {a.estado === 'llamado'
          ? <button className="primary" onClick={() => run('POST', `/api/medico/${a.id}/ingreso-box`)}>Registrar ingreso a box</button>
          : <button className="primary" onClick={() => run('POST', `/api/medico/${a.id}/finalizar`)}>Finalizar atención</button>}
      </>) : (<>
        <p className="dim">Box libre.</p>
        <button className="primary" disabled={!d?.cola?.length} onClick={() => run('POST', '/api/medico/llamar')}>Llamar al siguiente paciente</button>
      </>)}
    </div>
    <div className="card"><h2>Cola priorizada ({d?.cola?.length ?? 0})</h2>
      {d?.cola?.map(p => <p key={p.id}><span className={'chip c' + p.categoria}>C{p.categoria}</span><b>{p.codigo_turno}</b> {p.nombre}, espera {mins(p.llegada)} min</p>)}
      {d?.cola?.length === 0 && <p className="dim">No hay pacientes en cola.</p>}
    </div>
  </>);
}

function Admin() {
  const [log, err] = usePoll('/api/auditoria');
  return (
    <div className="card"><h2>Registro de auditoría</h2><Err e={err} />
      {log?.length ? <Table heads={['Hora', 'Rol', 'Acción', 'Turno']} rows={log.map(l => [new Date(l.fecha).toLocaleTimeString('es-CL'), l.rol, l.accion, l.codigo_turno])} /> : <p className="dim">Aún no hay eventos.</p>}
    </div>
  );
}

function Totem() {
  return (
    <main className="narrow">
      <h1>Bienvenido a urgencia</h1>
      <IngresoForm path="/api/publico/ingreso" big />
      <p className="dim"><a href="#">Volver</a></p>
    </main>
  );
}

function Sala() {
  const [d, err] = usePoll('/api/pantalla', 3000);
  return (
    <main className="sala-page">
      <section className="sala">
        <h1>Sala de espera</h1><Err e={err} />
        <h3>Pase a box</h3>
        {d?.llamados?.length ? d.llamados.map(p => <div key={p.codigo_turno} className="row call"><span>{p.codigo_turno}</span><span>{p.box}</span></div>) : <p className="dim">Sin llamados por ahora.</p>}
        <h3>Próximos turnos</h3>
        {d?.proximos?.length ? d.proximos.map(p => <div key={p.codigo_turno} className="row"><span>{p.codigo_turno}</span><span>unos {p.espera_min} min</span></div>) : <p className="dim">No hay turnos en cola.</p>}
        <p className="dim">{d?.pendientes ?? 0} esperando evaluación de enfermería. Los tiempos son referenciales.</p>
      </section>
      <p className="dim"><a href="#">Volver</a></p>
    </main>
  );
}

export default function App() {
  const [hash, setHash] = useState(window.location.hash);
  const [user, setUser] = useState(null);
  useEffect(() => {
    const f = () => setHash(window.location.hash);
    window.addEventListener('hashchange', f);
    return () => window.removeEventListener('hashchange', f);
  }, []);
  if (hash === '#/sala') return <Sala />;
  if (hash === '#/totem') return <Totem />;
  if (!user) return <Login onLogin={setUser} />;
  const View = { recepcion: Recepcion, triage: Triage, medico: Medico, admin: Admin }[user.rol];
  return (
    <>
      <header>
        <div><b>Triage y turnos APS</b><div className="dim">{ROL[user.rol]}, {user.nombre}</div></div>
        <button className="ghost" onClick={() => { setToken(null); setUser(null); }}>Cerrar sesión</button>
      </header>
      <main className="wrap"><View /></main>
    </>
  );
}

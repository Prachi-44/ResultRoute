import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  Activity,
  BarChart3,
  CheckCircle2,
  ClipboardList,
  GraduationCap,
  LayoutDashboard,
  LogIn,
  RefreshCcw,
  Route,
  Search,
  Server,
  ShieldCheck,
  Shuffle,
  TriangleAlert,
  Users,
  Zap,
} from 'lucide-react';
import { api } from './api';
import './styles.css';

const departments = [
  'Computer Engineering',
  'Information Technology',
  'Electronics',
  'Artificial Intelligence',
  'Data Science',
];

const examNames = [
  'Winter 2026',
  'Summer 2026',
  'Winter 2025',
  'Summer 2025',
];

const centers = [
  'Mumbai-A',
  'Mumbai-B',
  'Pune-A',
  'Pune-B',
  'Nagpur-A',
];

const semesters = ['3', '4', '5', '6'];

const initialExamForm = {
  student_name: 'Aarav Sharma',
  roll_no: '231001',
  department: departments[0],
  exam_name: examNames[0],
  center: centers[0],
};

const algorithms = [
  { id: 'ml_predictive', label: 'ML Predictive', note: 'Learns from latency, failures, load, and traffic history.' },
  { id: 'adaptive', label: 'Adaptive', note: 'Balances load, latency, and success rate.' },
  { id: 'least_load', label: 'Least Load', note: 'Prefers the node with the smallest active load.' },
  { id: 'round_robin', label: 'Round Robin', note: 'Cycles evenly across all healthy nodes.' },
];

function isValidRollNo(value) {
  return /^231(00[1-9]|0[1-9]\d|[1-4]\d{2}|500)$/.test(value);
}

function App() {
  const [page, setPage] = useState('student');
  const [login, setLogin] = useState({ username: 'aarav', password: 'pass123' });
  const [examForm, setExamForm] = useState(initialExamForm);
  const [resultQuery, setResultQuery] = useState({ roll_no: '231001', semester: '3' });
  const [loginResponse, setLoginResponse] = useState(null);
  const [formResponse, setFormResponse] = useState(null);
  const [resultResponse, setResultResponse] = useState(null);
  const [metrics, setMetrics] = useState(null);
  const [servers, setServers] = useState([]);
  const [logs, setLogs] = useState([]);
  const [busy, setBusy] = useState('');
  const [logFilter, setLogFilter] = useState('ALL');
  const [lastUpdated, setLastUpdated] = useState('');
  const [controlMessage, setControlMessage] = useState('');
  const [toast, setToast] = useState(null);

  const refreshDashboard = async () => {
    try {
      const [metricRes, serverRes, logRes] = await Promise.all([
        api.get('/dashboard/metrics'),
        api.get('/dashboard/servers'),
        api.get('/dashboard/logs'),
      ]);
      setMetrics(metricRes.data);
      setServers(serverRes.data.servers || []);
      setLogs(logRes.data.logs || metricRes.data.logs || []);
      setLastUpdated(new Date().toLocaleTimeString());
    } catch (error) {
      setLogs((items) => [
        {
          time: new Date().toLocaleTimeString(),
          action: 'DASHBOARD',
          server: 'api',
          ok: false,
          response_time_ms: 0,
          message: error.message,
        },
        ...items,
      ]);
    }
  };

  const showToast = (message, type = 'info') => {
    setToast({ message, type });
    window.setTimeout(() => setToast(null), 3500);
  };

  useEffect(() => {
    refreshDashboard();
    const timer = window.setInterval(refreshDashboard, 2000);
    return () => window.clearInterval(timer);
  }, []);



  const submitLogin = async (event) => {
    event.preventDefault();
    setBusy('login');
    const response = await api.post('/login', login).then((res) => res.data).catch(apiError);
    setLoginResponse(response);
    setBusy('');
    refreshDashboard();
  };

  const submitExamForm = async (event) => {
    event.preventDefault();
    setBusy('exam');
    const response = await api.post('/exam-form', examForm).then((res) => res.data).catch(apiError);
    setFormResponse(response);
    setBusy('');
    refreshDashboard();
  };

  const fetchResult = async (event) => {
    event.preventDefault();
    setBusy('result');
    const response = await api.post('/result', resultQuery).then((res) => res.data).catch(apiError);
    setResultResponse(response);
    setBusy('');
    refreshDashboard();
  };

  const changeAlgorithm = async (algorithm) => {
    setBusy(`algorithm-${algorithm}`);
    const response = await api
      .post('/dashboard/algorithm', { algorithm })
      .then((res) => res.data)
      .catch(apiError);
    setControlMessage(response.message || response.error);
    showToast(response.message || response.error, response.ok === false ? 'error' : 'info');
    setBusy('');
    refreshDashboard();
  };

  const changeServerState = async (serverId, enabled) => {
    setBusy(`server-${serverId}`);
    await api
      .post('/dashboard/server-state', { server_id: serverId, enabled })
      .then((res) => {
        setControlMessage(res.data.message);
        showToast(res.data.message, enabled ? 'info' : 'warning');
      })
      .catch((error) => {
        const message = error.response?.data?.detail || error.message;
        setControlMessage(message);
        showToast(message, 'error');
      });
    setBusy('');
    refreshDashboard();
  };



  const activeAlgorithm = algorithms.find((item) => item.id === metrics?.algorithm) || algorithms[0];

  return (
    <main className="app-shell">
      <header className="app-header">
        <div>
          <p className="eyebrow">Distributed Exam System</p>
          <h1>{page === 'student' ? 'Student Portal' : 'Admin Dashboard'}</h1>
          <p className="lead">
            {page === 'student'
              ? 'Login, submit exam forms, and view semester results through the distributed backend.'
              : 'Monitor server health, routing decisions, request traffic, and SQLite data counts.'}
          </p>
        </div>
        <nav className="page-tabs" aria-label="Application pages">
          <button className={page === 'student' ? 'active' : ''} onClick={() => setPage('student')}>
            <GraduationCap size={18} /> Student Portal
          </button>
          <button className={page === 'admin' ? 'active' : ''} onClick={() => setPage('admin')}>
            <LayoutDashboard size={18} /> Admin Dashboard
          </button>
        </nav>
      </header>

      {page === 'student' ? (
        <StudentPortal
          busy={busy}
          examForm={examForm}
          formResponse={formResponse}
          login={login}
          loginResponse={loginResponse}
          resultQuery={resultQuery}
          resultResponse={resultResponse}
          setExamForm={setExamForm}
          setLogin={setLogin}
          setResultQuery={setResultQuery}
          submitExamForm={submitExamForm}
          submitLogin={submitLogin}
          fetchResult={fetchResult}
        />
      ) : (
        <AdminDashboard
          activeAlgorithm={activeAlgorithm}
          busy={busy}
          changeAlgorithm={changeAlgorithm}
          changeServerState={changeServerState}
          controlMessage={controlMessage}
          lastUpdated={lastUpdated}
          logFilter={logFilter}
          logs={logs}
          metrics={metrics}
          refreshDashboard={refreshDashboard}
          servers={servers}
          setLogFilter={setLogFilter}
        />
      )}
      {toast && <div className={`toast ${toast.type}`}>{toast.message}</div>}
    </main>
  );
}

function StudentPortal({
  busy,
  examForm,
  fetchResult,
  formResponse,
  login,
  loginResponse,
  resultQuery,
  resultResponse,
  setExamForm,
  setLogin,
  setResultQuery,
  submitExamForm,
  submitLogin,
}) {
  return (
    <section className="student-page">
      <article className="welcome-card">
        <p className="eyebrow">Student Access</p>
        <h2>Student examination services</h2>
        <p>Each request is sent to the FastAPI gateway, routed by the TCP load balancer, handled by one backend node, and read or written from SQLite.</p>
        <div className="credential-card">
          <span>Demo Login</span>
          <strong>aarav / pass123</strong>
          <em>Roll 231001, semester 3</em>
        </div>
      </article>

      <div className="student-grid">
        <article className="panel">
          <PanelTitle icon={LogIn} title="Login" />
          <form onSubmit={submitLogin} className="form-stack">
            <TextInput label="Username" value={login.username} onChange={(value) => setLogin({ ...login, username: value })} />
            <TextInput label="Password" type="password" value={login.password} onChange={(value) => setLogin({ ...login, password: value })} />
            <button className="primary-button" disabled={busy === 'login'}>Login</button>
          </form>
          <ResponsePill response={loginResponse} />
        </article>

        <article className="panel wide">
          <PanelTitle icon={ClipboardList} title="Exam Form Submission" />
          <form onSubmit={submitExamForm} className="form-grid">
            <TextInput label="Student name" value={examForm.student_name} onChange={(value) => setExamForm({ ...examForm, student_name: value })} />
            <TextInput label="Roll number" value={examForm.roll_no} onChange={(value) => setExamForm({ ...examForm, roll_no: value })} placeholder="231001 – 231500" error={examForm.roll_no && !isValidRollNo(examForm.roll_no) ? 'Must be 231001–231500' : ''} />
            <SelectInput label="Department" value={examForm.department} options={departments} onChange={(value) => setExamForm({ ...examForm, department: value })} />
            <SelectInput label="Exam name" value={examForm.exam_name} options={examNames} onChange={(value) => setExamForm({ ...examForm, exam_name: value })} />
            <SelectInput label="Center" value={examForm.center} options={centers} onChange={(value) => setExamForm({ ...examForm, center: value })} />
            <button className="primary-button align-end" disabled={busy === 'exam' || !isValidRollNo(examForm.roll_no)}>Submit Form</button>
          </form>
          <ResponsePill response={formResponse} />
        </article>

        <article className="panel result-panel">
          <PanelTitle icon={Search} title="Result Fetch with Result Card" />
          <form onSubmit={fetchResult} className="inline-form">
            <TextInput label="Roll number" value={resultQuery.roll_no} onChange={(value) => setResultQuery({ ...resultQuery, roll_no: value })} placeholder="231001 – 231500" error={resultQuery.roll_no && !isValidRollNo(resultQuery.roll_no) ? 'Must be 231001–231500' : ''} />
            <SelectInput label="Semester" value={resultQuery.semester} options={semesters} onChange={(value) => setResultQuery({ ...resultQuery, semester: value })} />
            <button className="primary-button" disabled={busy === 'result' || !isValidRollNo(resultQuery.roll_no)}>Fetch</button>
          </form>
          <ResultCard response={resultResponse} />
        </article>
      </div>
    </section>
  );
}

function AdminDashboard({
  activeAlgorithm,
  busy,
  changeAlgorithm,
  changeServerState,
  controlMessage,
  lastUpdated,
  logFilter,
  logs,
  metrics,
  refreshDashboard,
  servers,
  setLogFilter,
}) {
  const filteredLogs = useMemo(() => {
    if (logFilter === 'ALL') return logs;
    if (logFilter === 'ERRORS') return logs.filter((log) => !log.ok);
    return logs.filter((log) => log.action === logFilter);
  }, [logs, logFilter]);

  const actionDistribution = metrics?.action_distribution || {};
  const actionMax = Math.max(1, ...Object.values(actionDistribution));
  const maxRequests = Math.max(1, ...servers.map((server) => server.total_requests || 0));
  const persisted = metrics?.persisted_counts?.totals || {};
  const statCards = [
    { label: 'Active Servers', value: `${metrics?.active_servers ?? 0}/3`, icon: Server },
    { label: 'Total Requests', value: metrics?.total_requests ?? 0, icon: Route },
    { label: 'Success Rate', value: `${metrics?.success_rate || 0}%`, icon: ShieldCheck },
    { label: 'ML Samples', value: metrics?.ml_training_samples ?? 0, icon: Zap },
  ];

  return (
    <section className="admin-page">
      <section className="admin-hero">
        <div>
          <p className="eyebrow"><Zap size={16} /> Live Operations</p>
          <h2>Load balancer monitoring</h2>
          <p>Real-time view of server health, routing decisions, and request traffic across the distributed backend nodes.</p>
          <div className="hero-actions">
            <button className="ghost-button" onClick={refreshDashboard}>
              <RefreshCcw size={18} /> Refresh
            </button>
            <em className="sync-time">Last sync: {lastUpdated || 'waiting...'}</em>
          </div>
        </div>
      </section>

      <section className="stats-grid">
        {statCards.map((item) => {
          const Icon = item.icon;
          return (
            <article className="stat-card" key={item.label}>
              <Icon size={21} />
              <span>{item.label}</span>
              <strong>{item.value}</strong>
            </article>
          );
        })}
      </section>

      <section className="admin-grid">
        <article className="panel">
          <PanelTitle icon={Shuffle} title="Routing Algorithm" />
          <div className="algorithm-grid">
            {algorithms.map((algorithm) => (
              <button
                className={algorithm.id === metrics?.algorithm ? 'algorithm-card active' : 'algorithm-card'}
                disabled={busy === `algorithm-${algorithm.id}`}
                key={algorithm.id}
                onClick={() => changeAlgorithm(algorithm.id)}
              >
                <strong>{algorithm.label}</strong>
                <span>{algorithm.note}</span>
              </button>
            ))}
          </div>
          <div className="recommendation">
            <span>
              Current: <strong>{activeAlgorithm.label}</strong>.
              {' '}
              {metrics?.algorithm === 'ml_predictive'
                ? `Training samples: ${metrics?.ml_training_samples || 0}, last prediction error: ${metrics?.ml_last_error || 0}`
                : controlMessage || metrics?.autoscaling_recommendation || 'Waiting for metrics.'}
            </span>
          </div>
        </article>

        <article className="panel scaling-card">
          <PanelTitle icon={Activity} title="Autoscaling Signal" />
          <strong>{Math.round((metrics?.utilization || 0) * 100)}%</strong>
          <span>Current utilization</span>
          <p className="muted">{metrics?.autoscaling_recommendation || 'Start simulation to generate a scaling signal.'}</p>
        </article>
      </section>

      <section className="admin-grid lower">
        <article className="panel table-panel">
          <PanelTitle icon={Server} title="Per-server Health and Load" />
          <div className="server-table">
            <div className="table-head">
              <span>Server</span><span>Status</span><span>Load</span><span>Latency</span><span>ML Score</span><span>Requests</span><span>Control</span>
            </div>
            {servers.map((server) => (
              <ServerRow
                busy={busy}
                changeServerState={changeServerState}
                key={server.id}
                maxRequests={maxRequests}
                server={server}
              />
            ))}
          </div>
        </article>

        <article className="panel">
          <PanelTitle icon={BarChart3} title="Action Distribution Bars" />
          <div className="bar-list">
            {Object.entries(actionDistribution).map(([action, count]) => (
              <div className="bar-row" key={action}>
                <span>{action.replace('_', ' ')}</span>
                <div className="soft-bar"><i style={{ width: `${(count / actionMax) * 100}%` }} /></div>
                <strong>{count}</strong>
              </div>
            ))}
          </div>
          <div className="persisted-card">
            <Users size={18} />
            <span>Students stored: <strong>{persisted.students ?? 0}</strong></span>
          </div>
        </article>
      </section>

      <section className="panel">
        <PanelTitle icon={Activity} title="Recent Events Feed" />
        <div className="filter-row">
          {['ALL', 'LOGIN', 'EXAM_FORM', 'RESULT', 'CONTROL', 'ERRORS'].map((filter) => (
            <button className={filter === logFilter ? 'filter-chip active' : 'filter-chip'} key={filter} onClick={() => setLogFilter(filter)}>
              {filter.replace('_', ' ')}
            </button>
          ))}
        </div>
        <div className="event-feed">
          {filteredLogs.map((log, index) => (
            <div className={log.ok ? 'event-row ok' : 'event-row error'} key={`${log.time}-${index}`}>
              {log.ok ? <CheckCircle2 size={17} /> : <TriangleAlert size={17} />}
              <span>{log.time}</span>
              <strong>{log.action}</strong>
              <span>{log.server}</span>
              <span>{log.response_time_ms} ms</span>
              <em>{log.message}</em>
            </div>
          ))}
        </div>
      </section>
    </section>
  );
}

function ServerRow({ busy, changeServerState, maxRequests, server }) {
  const enabled = server.enabled !== false;

  return (
    <div className={enabled ? 'table-row' : 'table-row disabled-server'}>
      <strong>{server.id}<em>{server.host}:{server.port}</em></strong>
      <StatusBadge enabled={enabled} healthy={server.healthy} />
      <span>{server.active_connections}/{server.capacity}</span>
      <span>{server.avg_response_ms || server.last_response_ms} ms</span>
      <span>{server.ml_score ?? 0}</span>
      <div>
        <span>{server.total_requests}</span>
        <div className="mini-bar"><i style={{ width: `${((server.total_requests || 0) / maxRequests) * 100}%` }} /></div>
      </div>
      <button
        className={enabled ? 'danger-button' : 'restore-button'}
        disabled={busy === `server-${server.id}`}
        onClick={() => changeServerState(server.id, !enabled)}
      >
        {enabled ? 'Disable' : 'Enable'}
      </button>
    </div>
  );
}



function apiError(error) {
  return { ok: false, error: error.response?.data?.detail || error.message, handled_by: 'api' };
}

function PanelTitle({ icon: Icon, title }) {
  return (
    <div className="panel-title">
      <Icon size={20} />
      <h2>{title}</h2>
    </div>
  );
}

function TextInput({ label, value, onChange, type = 'text', placeholder = '', error = '' }) {
  return (
    <label className="field">
      <span>{label}</span>
      <input type={type} value={value} placeholder={placeholder} onChange={(event) => onChange(event.target.value)} />
      {error && <em className="field-error">{error}</em>}
    </label>
  );
}

function SelectInput({ label, value, options, onChange }) {
  return (
    <label className="field">
      <span>{label}</span>
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        {options.map((opt) => (
          <option key={opt} value={opt}>{opt}</option>
        ))}
      </select>
    </label>
  );
}

function ResponsePill({ response }) {
  if (!response) return null;
  return (
    <div className={response.ok ? 'response ok' : 'response error'}>
      <strong>{response.ok ? 'Success' : 'Failed'}</strong>
      <span>{response.message || response.error || response.student?.name}</span>
      <em>{response.end_to_end_ms ? `${response.end_to_end_ms} ms via ` : 'Handled by '}{response.handled_by || response.server || 'unknown'}</em>
    </div>
  );
}

function ResultCard({ response }) {
  if (!response) return null;
  if (!response.ok) return <ResponsePill response={response} />;
  const result = response.result;
  const isPassed = result.result === 'Pass';
  return (
    <div className="result-card">
      <div><span>Student Name</span><strong>{result.student_name || 'N/A'}</strong></div>
      <div><span>Roll number</span><strong>{result.roll_no}</strong></div>
      <div><span>Semester</span><strong>{result.semester}</strong></div>
      <div><span>Exam Center</span><strong>{result.center || 'N/A'}</strong></div>
      <div className="dept-badge"><span>Department</span><strong>{result.department || 'N/A'}</strong></div>
      {[1, 2, 3, 4, 5].map((index) => (
        <div key={index}><span>{result[`subject${index}`]}</span><strong>{result[`marks${index}`]}</strong></div>
      ))}
      <div className="total highlight"><span>Total</span><strong>{result.total} / 500</strong></div>
      <div className="total highlight"><span>Percentage</span><strong>{result.percentage}%</strong></div>
      <div className={isPassed ? 'total highlight pass' : 'total highlight fail'}><span>Result</span><strong>{result.result}</strong></div>
      <p>Handled by {response.handled_by || response.server}</p>
    </div>
  );
}

function StatusBadge({ enabled = true, healthy }) {
  if (!enabled) return <span className="status disabled">Disabled</span>;
  return <span className={healthy ? 'status healthy' : 'status down'}>{healthy ? 'Healthy' : 'Down'}</span>;
}

createRoot(document.getElementById('root')).render(<App />);

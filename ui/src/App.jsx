import React, { useState, useEffect, useCallback, useRef } from 'react';
import {
  Chart as ChartJS, CategoryScale, LinearScale, BarElement, Tooltip,
} from 'chart.js';
import { Bar } from 'react-chartjs-2';
import './App.css';

ChartJS.register(CategoryScale, LinearScale, BarElement, Tooltip);

const API     = process.env.REACT_APP_API_URL || 'http://localhost:8000';
const WS_URL  = API.replace(/^http/, 'ws') + '/ws';
const SOURCES = ['All','Dice','Judge','Kforce','Insight','TEKsystems','LinkedIn','Apex'];
const AGE_OPTS = [
  { label: 'All',    value: 'all'    },
  { label: 'Fresh',  value: 'fresh'  },
  { label: 'Recent', value: 'recent' },
];
// -1 = "Today" sentinel: minutes since local midnight, computed at query time
const TIME_OPTS = [
  { label: 'Today', minutes: -1   },
  { label: '15m',   minutes: 15   },
  { label: '1h',    minutes: 60   },
  { label: '24h',   minutes: 1440 },
];

const DEFAULT_FILTERS = {
  search: '', track: '', source: '', remote: false,
  sort: 'newest', minutes: -1, age: 'all', minScore: 0, minRate: 0,
};

function minutesSinceMidnight() {
  const now = new Date();
  return now.getHours() * 60 + now.getMinutes() + 1; // +1 so we always get at least 1m
}

// ── helpers ──────────────────────────────────────────────────────────────────
function timeAgo(iso) {
  if (!iso) return '';
  const s = Math.floor((Date.now() - new Date(iso)) / 1000);
  if (s < 60)    return `${s}s ago`;
  if (s < 3600)  return `${Math.floor(s/60)}m ago`;
  if (s < 86400) return `${Math.floor(s/3600)}h ago`;
  return `${Math.floor(s/86400)}d ago`;
}
function dots(score) {
  const n = Math.round((score || 0) * 5);
  return Array.from({length:5}, (_,i) => (
    <span key={i} className={i < n ? 'dot dot-on' : 'dot dot-off'} />
  ));
}
function isFiltered(f) {
  return f.search || f.track || f.source || f.remote ||
    f.sort !== 'newest' || f.minutes !== -1 ||
    f.age !== 'all' || f.minScore > 0 || f.minRate > 0;
}

// ── sub-components ────────────────────────────────────────────────────────────
function StatCard({ label, value, color }) {
  return (
    <div className="stat" style={{ '--c': color }}>
      <strong>{value ?? '—'}</strong>
      <small>{label}</small>
    </div>
  );
}

function JobCard({ job, fresh }) {
  const isB = job.track === 'B';
  return (
    <div className={`card${fresh ? ' card--new' : ''}`}>
      <div className="card-r1">
        <span className="card-title">{job.job_title}</span>
        <span className={`badge ${isB ? 'badge-b' : 'badge-a'}`}>
          {isB ? 'Track B · AI' : 'Track A'}
        </span>
      </div>
      <div className="card-r2">
        {job.company && <span>{job.company}</span>}
        {job.company && job.agency && job.company !== job.agency && <span className="sep">·</span>}
        {job.agency  && job.agency !== job.company && <span className="ag">{job.agency}</span>}
        {job.location && <><span className="sep">·</span><span className="loc">{job.location}</span></>}
        {job.discovered_at && <><span className="sep">·</span><span className="ago">{timeAgo(job.discovered_at)}</span></>}
      </div>
      <div className="card-r3">
        {job.source          && <span className="tag tag-src">{job.source}</span>}
        {job.employment_type && <span className="tag tag-emp">{job.employment_type}</span>}
        {job.rate_raw        && <span className="tag tag-rate">{job.rate_raw}</span>}
        <span className="dots-row">{dots(job.relevance_score)}</span>
      </div>
      <a href={job.job_url} target="_blank" rel="noopener noreferrer" className="apply-btn">
        Apply Now →
      </a>
    </div>
  );
}

function SourceHealth({ sources }) {
  if (!sources || sources.length === 0) return null;
  const statusColor = { healthy: '#16a34a', degraded: '#d97706', error: '#dc2626', disabled: '#94a3b8' };
  return (
    <div className="source-health">
      <span className="chart-label">Source health</span>
      <div className="source-health-grid">
        {sources.map(s => (
          <div key={s.source} className="sh-item">
            <span className="sh-dot" style={{ background: statusColor[s.status] || '#94a3b8' }} />
            <span className="sh-name">{s.source}</span>
            <span className="sh-jobs">{s.total_jobs}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function ActiveFilterBadges({ filters, onClear }) {
  const tags = [];
  if (filters.source)             tags.push(`Source: ${filters.source}`);
  if (filters.track)              tags.push(`Track ${filters.track}`);
  if (filters.age !== 'all')      tags.push(`Age: ${filters.age}`);
  if (filters.minutes !== -1)     tags.push(`Last ${filters.minutes < 60 ? filters.minutes + 'm' : filters.minutes/60 + 'h'}`);
  if (filters.remote)             tags.push('Remote only');
  if (filters.minScore > 0)       tags.push(`Score ≥ ${filters.minScore}`);
  if (filters.minRate  > 0)       tags.push(`Rate ≥ $${filters.minRate}/hr`);
  if (filters.search)             tags.push(`"${filters.search}"`);

  if (tags.length === 0) return null;
  return (
    <div className="active-filters">
      <span className="af-label">Active filters:</span>
      {tags.map(t => <span key={t} className="af-tag">{t}</span>)}
      <button className="af-clear" onClick={onClear}>✕ Clear all</button>
    </div>
  );
}

function Toast({ list, dismiss }) {
  return (
    <div className="toasts">
      {list.map(t => (
        <div key={t.id} className="toast" onClick={() => dismiss(t.id)}>{t.msg}</div>
      ))}
    </div>
  );
}

// ── main ──────────────────────────────────────────────────────────────────────
export default function App() {
  const [jobs,       setJobs]       = useState([]);
  const [freshIds,   setFreshIds]   = useState(new Set());
  const [stats,      setStats]      = useState(null);
  const [sources,    setSources]    = useState([]);
  const [totalAll,   setTotalAll]   = useState(0);
  const [loading,    setLoading]    = useState(false);
  const [hasMore,    setHasMore]    = useState(true);
  const [offset,     setOffset]     = useState(0);
  const [lastUpdate, setLastUpdate] = useState(null);
  const [toasts,     setToasts]     = useState([]);
  const toastRef = useRef(0);

  // filters — default 24h so user sees jobs immediately
  const [search,   setSearch]   = useState('');
  const [track,    setTrack]    = useState('');
  const [source,   setSource]   = useState('');
  const [remote,   setRemote]   = useState(false);
  const [sort,     setSort]     = useState('newest');
  const [minutes,  setMinutes]  = useState(-1);
  const [age,      setAge]      = useState('all');
  const [minScore, setMinScore] = useState(0);
  const [minRate,  setMinRate]  = useState(0);

  const searchRef   = useRef(null);
  const wsRef       = useRef(null);
  const debounceRef = useRef(null);

  const currentFilters = { search, track, source, remote, sort, minutes, age, minScore, minRate };

  function clearFilters() {
    setSearch(''); setTrack(''); setSource(''); setRemote(false);
    setSort('newest'); setMinutes(-1); setAge('all'); setMinScore(0); setMinRate(0);
  }

  // keyboard: / focuses search, Esc clears
  useEffect(() => {
    const handler = e => {
      if (e.key === '/' && document.activeElement !== searchRef.current) {
        e.preventDefault();
        searchRef.current?.focus();
      }
      if (e.key === 'Escape') { setSearch(''); searchRef.current?.blur(); }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, []);

  // ── data helpers ────────────────────────────────────────────────────────────
  const loadStats = useCallback(async () => {
    try { setStats(await (await fetch(`${API}/jobs/stats`)).json()); } catch(_){}
  }, []);

  const loadSources = useCallback(async () => {
    try { setSources(await (await fetch(`${API}/sources`)).json()); } catch(_){}
  }, []);

  // Load unfiltered total to detect "filters hiding results"
  const loadTotal = useCallback(async () => {
    try {
      const data = await (await fetch(`${API}/jobs?limit=1&offset=0&sort=newest`)).json();
      // Use stats total instead
    } catch(_){}
  }, []);

  const buildQS = useCallback((off) => {
    const p = new URLSearchParams({ limit: 20, offset: off, sort });
    if (track)                   p.set('track', track);
    if (source && source !== 'All') p.set('source', source);
    if (remote)                  p.set('remote', 'true');
    if (search)                  p.set('search', search);
    const resolvedMinutes = minutes === -1 ? minutesSinceMidnight() : minutes;
    if (resolvedMinutes)         p.set('minutes', resolvedMinutes);
    if (age && age !== 'all')    p.set('age', age);
    if (minScore > 0)            p.set('min_score', minScore);
    if (minRate  > 0)            p.set('min_rate',  minRate);
    return p.toString();
  }, [track, source, remote, sort, search, minutes, age, minScore, minRate]);

  const loadJobs = useCallback(async (replace = false) => {
    setLoading(true);
    try {
      const off  = replace ? 0 : offset;
      const data = await (await fetch(`${API}/jobs?${buildQS(off)}`)).json();
      setJobs(prev => replace ? data : [...prev, ...data]);
      setOffset(off + data.length);
      setHasMore(data.length === 20);
      if (replace) setLastUpdate(new Date());
    } catch(_) {}
    setLoading(false);
  }, [buildQS, offset]);

  useEffect(() => { loadStats(); loadSources(); loadJobs(true); }, []); // eslint-disable-line

  useEffect(() => { setOffset(0); setHasMore(true); loadJobs(true); }, // eslint-disable-line
    [track, source, remote, sort, minutes, age, minScore, minRate]); // eslint-disable-line

  useEffect(() => {
    clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => { setOffset(0); setHasMore(true); loadJobs(true); }, 400);
    return () => clearTimeout(debounceRef.current);
  }, [search]); // eslint-disable-line

  // ── WebSocket ───────────────────────────────────────────────────────────────
  useEffect(() => {
    let retryTimer;
    function connect() {
      const ws = new WebSocket(WS_URL);
      wsRef.current = ws;
      ws.onmessage = ev => {
        try {
          const msg = JSON.parse(ev.data);
          if (msg.type === 'new_jobs' && msg.count > 0) {
            const incoming = msg.jobs || [];
            setJobs(prev => {
              const ids = new Set(prev.map(j => j.id));
              return [...incoming.filter(j => !ids.has(j.id)), ...prev];
            });
            setFreshIds(prev => { const s = new Set(prev); incoming.forEach(j => s.add(j.id)); return s; });
            setLastUpdate(new Date());
            loadStats(); loadSources();
            push(`✓ ${msg.count} new job${msg.count > 1 ? 's' : ''} found`);
          }
        } catch(_) {}
      };
      ws.onclose = () => { retryTimer = setTimeout(connect, 5000); };
      ws.onerror = () => ws.close();
      const ping = setInterval(() => ws.readyState === 1 && ws.send('ping'), 25000);
      ws.addEventListener('close', () => clearInterval(ping));
    }
    connect();
    return () => { clearTimeout(retryTimer); wsRef.current?.close(); };
  }, []); // eslint-disable-line

  function push(msg) {
    const id = ++toastRef.current;
    setToasts(p => [...p, { id, msg }]);
    setTimeout(() => setToasts(p => p.filter(t => t.id !== id)), 4000);
  }

  function exportCsv() {
    const p = new URLSearchParams({ sort });
    if (track)                   p.set('track', track);
    if (source && source !== 'All') p.set('source', source);
    if (remote)                  p.set('remote', 'true');
    if (search)                  p.set('search', search);
    const exportMinutes = minutes === -1 ? minutesSinceMidnight() : minutes;
    if (exportMinutes)           p.set('minutes', exportMinutes);
    if (age && age !== 'all')    p.set('age', age);
    if (minScore > 0)            p.set('min_score', minScore);
    if (minRate  > 0)            p.set('min_rate',  minRate);
    window.open(`${API}/jobs/export?${p.toString()}`, '_blank');
  }

  // ── countdown ───────────────────────────────────────────────────────────────
  const [ago, setAgo] = useState('');
  useEffect(() => {
    const tick = () => {
      if (!lastUpdate) { setAgo(''); return; }
      const s = Math.floor((Date.now() - lastUpdate) / 1000);
      setAgo(s < 60 ? `${s}s ago` : s < 3600 ? `${Math.floor(s/60)}m ago` : `${Math.floor(s/3600)}h ago`);
    };
    tick();
    const id = setInterval(tick, 5000);
    return () => clearInterval(id);
  }, [lastUpdate]);

  // ── chart ───────────────────────────────────────────────────────────────────
  const chartData = stats?.by_day ? {
    labels:   stats.by_day.map(d => d.date.slice(5)),
    datasets: [{ data: stats.by_day.map(d => d.count), backgroundColor: '#3b82f6', borderRadius: 3 }],
  } : null;
  const chartOpts = {
    responsive: true, maintainAspectRatio: false,
    plugins: { legend: { display: false } },
    scales: {
      x: { ticks: { font:{size:10} }, grid:{ display:false } },
      y: { ticks: { stepSize:1, font:{size:10} }, grid:{ color:'#f1f5f9' } },
    },
  };

  const filtersActive = isFiltered(currentFilters);
  const total = stats?.total || 0;
  const emptyBecauseFilters = jobs.length === 0 && !loading && filtersActive && total > 0;

  // ── render ───────────────────────────────────────────────────────────────────
  return (
    <div className="shell">
      <Toast list={toasts} dismiss={id => setToasts(p => p.filter(t => t.id !== id))} />

      {/* ── sticky top bar ── */}
      <div className="topbar">
        <div className="topbar-inner">
          <span className="topbar-title">Job Feed</span>
          <div className="stat-row">
            <StatCard label="Total"      value={stats?.total}          color="#6366f1" />
            <StatCard label="Today"      value={stats?.new_today}      color="#3b82f6" />
            <StatCard label="Fresh"      value={stats?.fresh}          color="#10b981" />
            <StatCard label="Track A"    value={stats?.track_a}        color="#0ea5e9" />
            <StatCard label="Track B·AI" value={stats?.track_b}        color="#f59e0b" />
            <StatCard label="Avg Score"  value={stats?.avg_relevance_score} color="#8b5cf6" />
          </div>
          <div className="topbar-actions">
            {ago && <span className="topbar-ago">Updated {ago}</span>}
            <button className="export-btn" onClick={exportCsv} title="Export CSV">⬇ CSV</button>
          </div>
        </div>
      </div>

      {/* ── sticky filter bar ── */}
      <div className="filterbar">
        <input
          ref={searchRef}
          className="f-search"
          placeholder="Search… (press / to focus)"
          value={search}
          onChange={e => setSearch(e.target.value)}
        />

        {/* time */}
        <div className="chip-group">
          {TIME_OPTS.map(o => (
            <button key={o.label}
              className={`chip ${minutes === o.minutes ? 'chip-time' : ''}`}
              onClick={() => setMinutes(o.minutes)}
            >{o.label}</button>
          ))}
        </div>

        {/* age */}
        <div className="chip-group">
          {AGE_OPTS.map(o => (
            <button key={o.value}
              className={`chip ${age === o.value ? 'chip-age' : ''}`}
              onClick={() => setAge(o.value)}
            >{o.label}</button>
          ))}
        </div>

        {/* track */}
        <div className="chip-group">
          {[['', 'All'], ['A', 'Track A'], ['B', 'Track B']].map(([v, lbl]) => (
            <button key={v}
              className={`chip ${track === v ? 'chip-track' : ''}`}
              onClick={() => setTrack(v)}
            >{lbl}</button>
          ))}
        </div>

        <select className="f-select" value={source} onChange={e => setSource(e.target.value)}>
          {SOURCES.map(s => <option key={s} value={s === 'All' ? '' : s}>{s}</option>)}
        </select>

        <label className="f-toggle">
          <input type="checkbox" checked={remote} onChange={e => setRemote(e.target.checked)} />
          Remote only
        </label>

        <select className="f-select" value={sort} onChange={e => setSort(e.target.value)}>
          <option value="newest">Newest first</option>
          <option value="relevance">By relevance</option>
        </select>

        <select className="f-select" value={minScore} onChange={e => setMinScore(parseFloat(e.target.value))}>
          <option value={0}>Any score</option>
          <option value={0.4}>Score ≥ 0.4</option>
          <option value={0.6}>Score ≥ 0.6</option>
          <option value={0.8}>Score ≥ 0.8</option>
        </select>

        <select className="f-select" value={minRate} onChange={e => setMinRate(parseInt(e.target.value, 10))}>
          <option value={0}>Any rate</option>
          <option value={60}>≥ $60/hr</option>
          <option value={80}>≥ $80/hr</option>
          <option value={100}>≥ $100/hr</option>
        </select>

        {filtersActive && (
          <button className="clear-btn" onClick={clearFilters}>✕ Reset</button>
        )}
      </div>

      {/* ── active filter badges ── */}
      <ActiveFilterBadges filters={currentFilters} onClear={clearFilters} />

      {/* ── chart + source health ── */}
      <div className="info-row">
        {chartData && (
          <div className="chart-section">
            <span className="chart-label">Jobs discovered — last 14 days</span>
            <div className="chart-wrap"><Bar data={chartData} options={chartOpts} /></div>
          </div>
        )}
        <SourceHealth sources={sources} />
      </div>

      {/* ── job grid ── */}
      <main className="grid">
        {jobs.map(job => (
          <JobCard key={job.id} job={job} fresh={freshIds.has(job.id)} />
        ))}

        {emptyBecauseFilters && (
          <div className="empty-filtered">
            <p className="empty-filtered-msg">
              <strong>{total} jobs</strong> in the database, but none match your current filters.
            </p>
            <button className="clear-btn-lg" onClick={clearFilters}>
              ✕ Clear all filters
            </button>
          </div>
        )}

        {jobs.length === 0 && !loading && !filtersActive && (
          <p className="empty">
            No jobs yet — agent runs every 15 min.
          </p>
        )}
      </main>

      {hasMore && jobs.length > 0 && (
        <div className="load-wrap">
          <button className="load-btn" onClick={() => loadJobs(false)} disabled={loading}>
            {loading ? 'Loading…' : 'Load more'}
          </button>
        </div>
      )}
    </div>
  );
}

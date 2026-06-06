import { useEffect, useState } from 'react';
import { api } from '../api';
import { useToast } from '../context/ToastContext';

function Dot({ ok }) {
  const c = ok === true ? 'bg-emerald-500' : ok === false ? 'bg-red-500' : 'bg-gray-300';
  return <span className={`inline-block w-2.5 h-2.5 rounded-full ${c} mr-2`} />;
}

export default function DeliverabilityPanel() {
  const [status, setStatus] = useState(null);
  const [domain, setDomain] = useState('');
  const [domainAuth, setDomainAuth] = useState(null);
  const [checking, setChecking] = useState(false);
  const toast = useToast();

  useEffect(() => { load(); }, []);

  async function load() {
    try { setStatus(await api('/deliverability/status')); } catch { /* ignore */ }
  }

  async function checkDomain() {
    if (!domain.trim()) return;
    setChecking(true);
    try {
      const r = await api(`/deliverability/status?domain=${encodeURIComponent(domain.trim())}`);
      setDomainAuth(r.domain_auth);
    } catch (e) { toast.error('Domain check failed'); }
    finally { setChecking(false); }
  }

  async function toggleEnforce() {
    if (!status) return;
    try {
      const r = await api('/deliverability/config', {
        method: 'PUT',
        body: JSON.stringify({ enforce: !status.config.enforce }),
      });
      setStatus(s => ({ ...s, config: r.config }));
    } catch { toast.error('Save failed'); }
  }

  if (!status) {
    return <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6 mb-6 h-32 animate-pulse" />;
  }

  const w = status.warmup;
  const pct = w.daily_cap ? Math.round((w.used_today / w.daily_cap) * 100) : 0;

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6 mb-6">
      <h2 className="text-lg font-semibold text-gray-900 mb-1">Deliverability & warmup</h2>
      <p className="text-xs text-gray-500 mb-4">
        We block sends that would hurt your domain — spammy content or over your daily warmup cap.
        This is why your proven leads actually land in the inbox.
      </p>

      {/* Warmup */}
      <div className="mb-4">
        <div className="flex items-center justify-between text-sm mb-1">
          <span className="text-gray-700 font-medium">
            Today's sends: {w.used_today} / {w.daily_cap}
          </span>
          <span className="text-xs text-gray-500">
            {w.fully_warmed ? 'Fully warmed 🔥' : `Warming · day ${w.account_age_days}`}
          </span>
        </div>
        <div className="w-full bg-gray-100 rounded-full h-2 overflow-hidden">
          <div className={`h-full ${pct >= 100 ? 'bg-red-500' : 'bg-indigo-500'}`} style={{ width: `${Math.min(100, pct)}%` }} />
        </div>
        <p className="text-xs text-gray-500 mt-1">{w.remaining_today} sends remaining today.</p>
      </div>

      {/* Enforce toggle */}
      <div className="flex items-center justify-between py-3 border-t border-gray-100">
        <div>
          <p className="text-sm font-medium text-gray-900">Enforce the gate</p>
          <p className="text-xs text-gray-500">When on, risky/over-cap emails are blocked (and logged in the Trust Ledger).</p>
        </div>
        <button
          onClick={toggleEnforce}
          className={`w-11 h-6 rounded-full relative transition-colors ${status.config.enforce ? 'bg-indigo-600' : 'bg-gray-200'}`}
        >
          <span className={`absolute top-1 w-4 h-4 bg-white rounded-full shadow transition-transform ${status.config.enforce ? 'translate-x-6' : 'translate-x-1'}`} />
        </button>
      </div>

      {/* Domain auth */}
      <div className="pt-3 border-t border-gray-100">
        <p className="text-sm font-medium text-gray-900 mb-2">Check sending-domain authentication</p>
        <div className="flex gap-2">
          <input
            value={domain}
            onChange={e => setDomain(e.target.value)}
            placeholder="yourcompany.com"
            className="border border-gray-300 rounded-lg px-3 py-2 text-sm flex-1 focus:ring-2 focus:ring-indigo-500 outline-none"
          />
          <button onClick={checkDomain} disabled={checking} className="bg-gray-100 text-gray-700 px-3 py-2 rounded-lg text-sm font-medium hover:bg-gray-200 disabled:opacity-50">
            {checking ? 'Checking…' : 'Check'}
          </button>
        </div>
        {domainAuth && (
          <div className="mt-3 text-sm text-gray-700 space-y-1">
            <p><Dot ok={domainAuth.spf} /> SPF {domainAuth.spf === null ? 'unknown' : domainAuth.spf ? 'present' : 'missing'}</p>
            <p><Dot ok={domainAuth.dkim} /> DKIM {domainAuth.dkim === null ? 'unknown' : domainAuth.dkim ? 'found' : 'not found (common selectors)'}</p>
            <p><Dot ok={domainAuth.dmarc} /> DMARC {domainAuth.dmarc === null ? 'unknown' : domainAuth.dmarc ? 'present' : 'missing'}</p>
            {domainAuth.detail && <p className="text-xs text-gray-400">{domainAuth.detail}</p>}
            {domainAuth.ok === false && (
              <p className="text-xs text-amber-700 mt-1">⚠️ Add SPF + DMARC records at your DNS host to maximise inbox placement.</p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

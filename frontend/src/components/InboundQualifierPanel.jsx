import { useState } from 'react';
import { api } from '../api';
import { useToast } from '../context/ToastContext';

export default function InboundQualifierPanel() {
  const [form, setForm] = useState({ full_name: '', company_name: '', email: '', message: '' });
  const [res, setRes] = useState(null);
  const [running, setRunning] = useState(false);
  const toast = useToast();
  const upd = (k) => (e) => setForm(f => ({ ...f, [k]: e.target.value }));

  async function run() {
    setRunning(true); setRes(null);
    try {
      const r = await api('/agents/inbound/qualify', {
        method: 'POST',
        body: JSON.stringify({ ...form, source: 'manual_test' }),
      });
      setRes(r);
    } catch (e) { toast.error(e.message || 'Qualify failed'); }
    finally { setRunning(false); }
  }

  const endpoint = `${window.location.origin.replace(':5173', ':8000')}/api/agents/inbound/qualify`;

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6 mb-6">
      <h2 className="text-lg font-semibold text-gray-900 mb-1">Inbound qualifier</h2>
      <p className="text-xs text-gray-500 mb-4">
        Point your website forms / chat / inbound replies at this endpoint. Each inbound is
        scored through the <span className="font-medium">same Conviction bar</span> as outbound —
        qualified ones become a 🔥 "act today" recommendation instantly.
      </p>
      <div className="bg-gray-50 rounded-lg p-3 mb-4 text-xs">
        <span className="text-gray-500">POST</span> <code className="break-all">{endpoint}</code>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <input value={form.full_name} onChange={upd('full_name')} placeholder="Full name"
          className="border border-gray-300 rounded-lg px-3 py-2 text-sm" />
        <input value={form.company_name} onChange={upd('company_name')} placeholder="Company"
          className="border border-gray-300 rounded-lg px-3 py-2 text-sm" />
        <input value={form.email} onChange={upd('email')} placeholder="Email"
          className="border border-gray-300 rounded-lg px-3 py-2 text-sm" />
        <input value={form.message} onChange={upd('message')} placeholder="Their message"
          className="border border-gray-300 rounded-lg px-3 py-2 text-sm" />
      </div>
      <button onClick={run} disabled={running || !form.email}
        className="mt-3 bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50">
        {running ? 'Qualifying…' : 'Test qualify'}
      </button>

      {res && (
        <div className={`mt-4 rounded-lg border p-3 text-sm ${res.qualified ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-gray-50 border-gray-200 text-gray-700'}`}>
          <p className="font-semibold">
            {res.qualified ? '✅ Qualified' : '⏸ Not qualified'} · conviction {Math.round(res.conviction)}/{Math.round(res.threshold)} bar
          </p>
          {res.why && <p className="text-xs mt-1">{res.why}</p>}
          {res.qualified && <p className="text-xs mt-1">Routed to "Act today" on your For You page.</p>}
        </div>
      )}
    </div>
  );
}

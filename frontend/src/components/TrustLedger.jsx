import { useEffect, useState } from 'react';
import { api } from '../api';
import { useToast } from '../context/ToastContext';

const STATUS_TONE = {
  executed: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  reverted: 'bg-gray-100 text-gray-500 border-gray-200',
  flagged: 'bg-amber-50 text-amber-700 border-amber-200',
  irreversible: 'bg-gray-50 text-gray-500 border-gray-200',
};

const ACTION_LABEL = {
  auto_approved_message: '✉️ Auto-approved a message',
  auto_reply: '↩️ Queued an auto-reply',
  qualified_lead: '🔬 Qualified a lead',
};

export default function TrustLedger() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const toast = useToast();

  useEffect(() => { load(); }, []);

  async function load() {
    setLoading(true);
    try {
      const r = await api('/agents/ledger?limit=50');
      setItems(Array.isArray(r) ? r : []);
    } catch (e) {
      // ledger table may not exist yet (migration not run) — fail quiet
    } finally {
      setLoading(false);
    }
  }

  async function revert(id) {
    try {
      const r = await api(`/agents/ledger/${id}/revert`, { method: 'POST' });
      toast.success(r.note || `Action ${r.status}`);
      load();
    } catch (e) {
      toast.error(e.message || 'Revert failed');
    }
  }

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6 mb-6">
      <div className="flex items-center justify-between mb-1">
        <h2 className="text-lg font-semibold text-gray-900">Trust ledger</h2>
        <button onClick={load} className="text-xs text-indigo-600 hover:underline">Refresh</button>
      </div>
      <p className="text-xs text-gray-500 mb-4">
        Every action LeadPilot took on your behalf — with the reasoning, and a one-click undo
        where possible. Nothing happens silently.
      </p>

      {loading ? (
        <div className="h-20 bg-gray-50 rounded-lg animate-pulse" />
      ) : items.length === 0 ? (
        <p className="text-sm text-gray-400">
          No autonomous actions yet. Turn on Autopilot above and LeadPilot's moves will appear here.
        </p>
      ) : (
        <div className="space-y-2">
          {items.map(a => (
            <div key={a.id} className="border border-gray-100 rounded-lg p-3">
              <div className="flex items-start justify-between gap-3">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-gray-900">
                      {ACTION_LABEL[a.action_type] || a.action_type}
                    </span>
                    <span className={`text-[10px] uppercase font-bold px-1.5 py-0.5 rounded border ${STATUS_TONE[a.status] || ''}`}>
                      {a.status}
                    </span>
                  </div>
                  <p className="text-xs text-gray-600 mt-1">{a.reasoning}</p>
                  <p className="text-[10px] text-gray-400 mt-1">
                    {a.agent} · {a.created_at ? new Date(a.created_at).toLocaleString() : ''}
                  </p>
                </div>
                {a.reversible && a.status === 'executed' && (
                  <button
                    onClick={() => revert(a.id)}
                    className="text-xs border border-gray-300 text-gray-700 px-2.5 py-1 rounded-lg hover:bg-gray-50 shrink-0"
                  >
                    Undo
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

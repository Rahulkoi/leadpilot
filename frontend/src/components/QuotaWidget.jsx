import { useEffect, useState } from 'react';
import { api } from '../api';

const STATUS_TONE = {
  ahead: 'bg-emerald-50 border-emerald-200 text-emerald-800',
  on_track: 'bg-indigo-50 border-indigo-200 text-indigo-800',
  behind: 'bg-amber-50 border-amber-200 text-amber-800',
  at_risk: 'bg-red-50 border-red-200 text-red-800',
};

const KIND_LABEL = {
  meetings: 'meetings',
  deals_won: 'deals',
  revenue_inr: '₹',
};

export default function QuotaWidget() {
  const [data, setData] = useState(null);
  const [editing, setEditing] = useState(false);
  const [draftTarget, setDraftTarget] = useState('');
  const [draftKind, setDraftKind] = useState('meetings');

  useEffect(() => { load(); }, []);

  async function load() {
    try {
      const r = await api('/agents/quota');
      setData(r);
      setDraftTarget(r.target?.target || '');
      setDraftKind(r.target?.kind || 'meetings');
    } catch (e) {
      console.error(e);
    }
  }

  async function save() {
    if (!draftTarget) return;
    try {
      const r = await api('/agents/quota', {
        method: 'PUT',
        body: JSON.stringify({ target: parseInt(draftTarget), kind: draftKind }),
      });
      setData(r);
      setEditing(false);
    } catch (e) {
      console.error(e);
    }
  }

  if (!data) {
    return <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 h-32 animate-pulse" />;
  }

  if (!data.progress.has_target || editing) {
    return (
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
        <p className="text-xs text-gray-500 uppercase tracking-wide mb-3">
          {editing ? 'Update monthly target' : 'Set monthly target'}
        </p>
        <div className="flex gap-2">
          <input
            type="number"
            value={draftTarget}
            onChange={e => setDraftTarget(e.target.value)}
            placeholder="10"
            className="border border-gray-300 rounded-lg px-3 py-2 text-sm w-24 focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none"
          />
          <select
            value={draftKind}
            onChange={e => setDraftKind(e.target.value)}
            className="border border-gray-300 rounded-lg px-3 py-2 text-sm flex-1 focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none"
          >
            <option value="meetings">meetings / month</option>
            <option value="deals_won">deals won / month</option>
            <option value="revenue_inr">₹ revenue / month</option>
          </select>
          <button
            onClick={save}
            disabled={!draftTarget}
            className="bg-indigo-600 text-white px-3 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50"
          >
            {editing ? 'Save' : 'Set'}
          </button>
          {editing && (
            <button onClick={() => setEditing(false)} className="text-sm text-gray-500 px-2">
              Cancel
            </button>
          )}
        </div>
        {!editing && (
          <p className="text-xs text-gray-500 mt-2">{data.progress.nudge}</p>
        )}
      </div>
    );
  }

  const p = data.progress;
  const tone = STATUS_TONE[p.status] || STATUS_TONE.on_track;
  const pct = Math.min(100, p.percent_complete || 0);

  return (
    <div className={`rounded-xl border p-5 ${tone}`}>
      <div className="flex items-start justify-between mb-2">
        <div>
          <p className="text-xs uppercase tracking-wide opacity-80">Monthly target</p>
          <p className="text-2xl font-bold mt-1">
            {p.actual}
            <span className="text-base font-normal opacity-70"> / {p.target} {KIND_LABEL[p.kind] || ''}</span>
          </p>
        </div>
        <button
          onClick={() => setEditing(true)}
          className="text-xs underline opacity-70 hover:opacity-100"
        >
          Edit
        </button>
      </div>
      <div className="w-full bg-white/60 rounded-full h-2 overflow-hidden mb-2">
        <div className="h-full bg-current opacity-80" style={{ width: `${pct}%` }} />
      </div>
      <p className="text-xs opacity-80 mb-1">
        {pct}% complete · {p.pace_percent_through_month}% through month · {p.days_left}d left
      </p>
      <p className="text-sm mt-1">{p.nudge}</p>
      {p.suggested_daily_runrate > 0 && (
        <p className="text-xs opacity-70 mt-1">
          Run-rate to hit target: {p.suggested_daily_runrate} per day.
        </p>
      )}
    </div>
  );
}

import { useEffect, useState } from 'react';
import { api } from '../api';

const URGENCY_TONE = {
  today: 'bg-red-50 border-red-200 text-red-800',
  this_week: 'bg-amber-50 border-amber-200 text-amber-800',
  this_month: 'bg-slate-50 border-slate-200 text-slate-700',
};

const ACTION_EMOJI = {
  send_followup: '✉️',
  reach_via_linkedin: '🔗',
  call_phone: '📞',
  wait: '⏸',
  escalate_to_referral: '🤝',
  send_case_study: '📑',
  go_dark: '🌙',
};

export default function DealCoachCard({ leadId }) {
  const [coach, setCoach] = useState(null);
  const [loading, setLoading] = useState(true);
  const [showDraft, setShowDraft] = useState(false);

  useEffect(() => {
    if (!leadId) return;
    setLoading(true);
    api(`/agents/coach/lead/${leadId}`)
      .then(setCoach)
      .catch(() => setCoach(null))
      .finally(() => setLoading(false));
  }, [leadId]);

  if (loading) {
    return <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 h-32 animate-pulse" />;
  }

  if (!coach || coach.error) return null;

  const m = coach.primary_move || {};
  const tone = URGENCY_TONE[m.urgency] || URGENCY_TONE.this_month;
  const emoji = ACTION_EMOJI[m.action] || '💡';

  return (
    <div className={`rounded-xl border p-5 ${tone}`}>
      <div className="flex items-center justify-between mb-2">
        <p className="text-xs uppercase tracking-wide opacity-80">Next move from your AI coach</p>
        {m.urgency && (
          <span className="text-[10px] uppercase font-bold tracking-wide opacity-90">
            {m.urgency.replace(/_/g, ' ')}
          </span>
        )}
      </div>
      <p className="text-lg font-bold">
        {emoji} {m.headline}
      </p>
      <p className="text-sm mt-1 opacity-90">{m.rationale}</p>

      {m.draft_message && (
        <div className="mt-3">
          <button
            onClick={() => setShowDraft(s => !s)}
            className="text-xs underline opacity-80 hover:opacity-100"
          >
            {showDraft ? 'Hide draft' : 'Show draft message'}
          </button>
          {showDraft && (
            <div className="mt-2 bg-white/70 rounded-lg p-3 text-sm whitespace-pre-wrap">
              {m.draft_message}
            </div>
          )}
        </div>
      )}

      {(coach.alternates || []).length > 0 && (
        <div className="mt-4 pt-3 border-t border-current/20">
          <p className="text-xs uppercase tracking-wide opacity-70 mb-2">Alternates</p>
          <ul className="space-y-1 text-sm">
            {coach.alternates.map((a, i) => (
              <li key={i} className="flex gap-2">
                <span>{ACTION_EMOJI[a.action] || '·'}</span>
                <span><span className="font-medium">{a.headline}</span> — {a.rationale}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {(coach.risk || coach.skip_if) && (
        <details className="mt-3 text-xs opacity-80">
          <summary className="cursor-pointer">Details</summary>
          {coach.risk && <p className="mt-1">⚠️ Risk: {coach.risk}</p>}
          {coach.skip_if && <p className="mt-1">⏭ Skip if: {coach.skip_if}</p>}
        </details>
      )}
    </div>
  );
}

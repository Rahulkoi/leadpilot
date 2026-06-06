import { useState } from 'react';

const OUTCOMES = [
  { value: 'interested', label: 'Interested', emoji: '🟢', tone: 'bg-emerald-50 border-emerald-200 text-emerald-700' },
  { value: 'thinking', label: 'Need to think', emoji: '🟡', tone: 'bg-yellow-50 border-yellow-200 text-yellow-700' },
  { value: 'not_a_fit', label: 'Not a fit', emoji: '🔴', tone: 'bg-red-50 border-red-200 text-red-700' },
  { value: 'competitor', label: 'Going with competitor', emoji: '⚔️', tone: 'bg-purple-50 border-purple-200 text-purple-700' },
  { value: 'deal_won', label: 'Closed — won', emoji: '🏆', tone: 'bg-indigo-50 border-indigo-200 text-indigo-700' },
];

const REASONS = {
  interested: ['price', 'feature', 'case_study', 'reference', 'timing'],
  not_a_fit: ['too_expensive', 'wrong_timing', 'no_need', 'using_competitor'],
};

export default function DebriefModal({ meeting, onClose, onSubmit }) {
  const [outcome, setOutcome] = useState(null);
  const [reason, setReason] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  async function submit() {
    if (!outcome) return;
    setSubmitting(true);
    try {
      await onSubmit(outcome, reason);
    } finally {
      setSubmitting(false);
    }
  }

  const reasons = REASONS[outcome] || [];

  return (
    <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-xl max-w-md w-full p-6 shadow-xl">
        <p className="text-xs uppercase tracking-wide text-gray-500">Quick debrief</p>
        <h2 className="text-lg font-semibold text-gray-900 mt-1">
          How did the meeting with {meeting.lead_name || 'this lead'} go?
        </h2>
        <p className="text-xs text-gray-500 mt-1">
          One tap. This makes LeadPilot smarter for your next campaign.
        </p>

        <div className="grid grid-cols-1 gap-2 mt-4">
          {OUTCOMES.map(o => (
            <button
              key={o.value}
              onClick={() => { setOutcome(o.value); setReason(null); }}
              className={`flex items-center gap-2 px-3 py-2 rounded-lg border text-sm text-left transition ${
                outcome === o.value
                  ? o.tone + ' border-current'
                  : 'bg-white border-gray-200 text-gray-700 hover:bg-gray-50'
              }`}
            >
              <span>{o.emoji}</span> {o.label}
            </button>
          ))}
        </div>

        {reasons.length > 0 && (
          <div className="mt-4">
            <p className="text-xs text-gray-500 mb-2">Why? (optional)</p>
            <div className="flex flex-wrap gap-2">
              {reasons.map(r => (
                <button
                  key={r}
                  onClick={() => setReason(r === reason ? null : r)}
                  className={`text-xs px-2 py-1 rounded-full border ${
                    reason === r
                      ? 'bg-indigo-50 border-indigo-200 text-indigo-700'
                      : 'bg-gray-50 border-gray-200 text-gray-600 hover:bg-gray-100'
                  }`}
                >
                  {r.replace(/_/g, ' ')}
                </button>
              ))}
            </div>
          </div>
        )}

        <div className="mt-6 flex justify-end gap-2">
          <button
            onClick={onClose}
            className="px-3 py-2 rounded-lg text-sm text-gray-600 hover:bg-gray-100"
          >
            Skip
          </button>
          <button
            onClick={submit}
            disabled={!outcome || submitting}
            className="bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50"
          >
            {submitting ? 'Saving…' : 'Save debrief'}
          </button>
        </div>
      </div>
    </div>
  );
}

import { useState } from 'react';
import { api } from '../api';

export default function ReplyCoach({ inboundReply, leadContext }) {
  const [draft, setDraft] = useState('');
  const [grading, setGrading] = useState(false);
  const [feedback, setFeedback] = useState(null);

  async function grade() {
    if (!draft.trim()) return;
    setGrading(true);
    setFeedback(null);
    try {
      const r = await api('/agents/reply-coach', {
        method: 'POST',
        body: JSON.stringify({
          inbound_reply: inboundReply,
          user_draft: draft,
          lead_context: leadContext || {},
        }),
      });
      setFeedback(r);
    } catch (e) {
      setFeedback({ error: e.message });
    } finally {
      setGrading(false);
    }
  }

  const gradeColor = (g) =>
    g >= 80 ? 'text-emerald-700' :
    g >= 60 ? 'text-amber-700' :
    'text-red-700';
  const verdictTone = (v) => ({
    send_it: 'bg-emerald-50 border-emerald-200 text-emerald-800',
    tighten_first: 'bg-amber-50 border-amber-200 text-amber-800',
    rewrite: 'bg-red-50 border-red-200 text-red-800',
  }[v] || 'bg-gray-50 border-gray-200 text-gray-700');

  return (
    <div className="bg-white border border-gray-200 rounded-lg p-3">
      <p className="text-xs font-medium text-gray-700 mb-2">✍️ Draft your reply</p>
      <textarea
        value={draft}
        onChange={e => setDraft(e.target.value)}
        rows={4}
        placeholder="Type your reply here…"
        className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none"
      />
      <div className="flex items-center justify-between mt-2">
        <p className="text-[10px] text-gray-400">{draft.split(/\s+/).filter(Boolean).length} words</p>
        <button
          onClick={grade}
          disabled={!draft.trim() || grading}
          className="bg-indigo-600 text-white text-xs px-3 py-1.5 rounded-lg font-medium hover:bg-indigo-700 disabled:opacity-50"
        >
          {grading ? 'Grading…' : '🎓 Grade my reply'}
        </button>
      </div>

      {feedback && !feedback.error && (
        <div className={`mt-3 rounded-lg border p-3 ${verdictTone(feedback.verdict)}`}>
          <div className="flex items-center justify-between">
            <p className="text-sm font-semibold">
              Grade: <span className={gradeColor(feedback.grade)}>{feedback.grade}/100</span>
            </p>
            <span className="text-[10px] uppercase font-bold tracking-wide">
              {feedback.verdict?.replace(/_/g, ' ')}
            </span>
          </div>

          {(feedback.issues || []).length > 0 && (
            <div className="mt-2">
              <p className="text-[10px] uppercase opacity-70">Issues</p>
              <ul className="list-disc pl-5 text-xs mt-1 space-y-0.5">
                {feedback.issues.map((s, i) => <li key={i}>{s}</li>)}
              </ul>
            </div>
          )}

          {(feedback.wins || []).length > 0 && (
            <div className="mt-2">
              <p className="text-[10px] uppercase opacity-70">What's working</p>
              <ul className="list-disc pl-5 text-xs mt-1 space-y-0.5">
                {feedback.wins.map((s, i) => <li key={i}>{s}</li>)}
              </ul>
            </div>
          )}

          {feedback.rewrite && (
            <div className="mt-3">
              <p className="text-[10px] uppercase opacity-70 mb-1">Suggested rewrite</p>
              <div className="bg-white/70 rounded-lg p-2 text-xs whitespace-pre-wrap">
                {feedback.rewrite}
              </div>
              <button
                onClick={() => { setDraft(feedback.rewrite); setFeedback(null); }}
                className="mt-2 text-[10px] underline opacity-80 hover:opacity-100"
              >
                Use this rewrite →
              </button>
            </div>
          )}

          {feedback.next_micro_step && (
            <p className="text-xs mt-2 opacity-80">→ {feedback.next_micro_step}</p>
          )}
        </div>
      )}

      {feedback && feedback.error && (
        <p className="text-xs text-red-600 mt-2">{feedback.error}</p>
      )}
    </div>
  );
}

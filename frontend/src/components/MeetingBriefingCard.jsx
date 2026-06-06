import { useEffect, useState } from 'react';
import { api } from '../api';

export default function MeetingBriefingCard({ meetingId }) {
  const [brief, setBrief] = useState(null);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);

  async function load() {
    if (brief) return;
    setLoading(true);
    try {
      const r = await api(`/agents/briefing/meeting/${meetingId}`);
      setBrief(r);
    } catch (e) {
      setBrief({ error: 'failed' });
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (open) load();
  }, [open]);

  if (!meetingId) return null;

  return (
    <div className="bg-gradient-to-br from-violet-50 to-indigo-50 border border-violet-100 rounded-xl p-5">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-xs uppercase tracking-wide text-violet-700 font-medium">
            Meeting briefing
          </p>
          <p className="text-sm text-violet-900 mt-1">
            One-page prep — talking points, likely objections, suggested opener.
          </p>
        </div>
        <button
          onClick={() => setOpen(o => !o)}
          className="bg-violet-600 text-white text-xs px-3 py-2 rounded-lg font-medium hover:bg-violet-700"
        >
          {open ? 'Hide' : 'Generate briefing'}
        </button>
      </div>

      {open && (
        <div className="mt-4">
          {loading && <div className="h-24 animate-pulse bg-white/60 rounded-lg" />}
          {!loading && brief && brief.error && (
            <p className="text-sm text-red-700">Couldn't generate the briefing. Try again later.</p>
          )}
          {!loading && brief && !brief.error && <BriefingBody b={brief} />}
        </div>
      )}
    </div>
  );
}

function BriefingBody({ b }) {
  return (
    <div className="space-y-3 text-sm text-violet-950">
      <p className="font-semibold">{b.headline}</p>

      {b.company_snapshot && (
        <Section title="Company snapshot">
          <p>{b.company_snapshot.what_they_do}</p>
          {b.company_snapshot.stage_or_size && (
            <p className="text-xs opacity-80">{b.company_snapshot.stage_or_size}</p>
          )}
          {(b.company_snapshot.recent_news || []).length > 0 && (
            <ul className="list-disc pl-5 mt-1 text-xs">
              {b.company_snapshot.recent_news.map((n, i) => <li key={i}>{n}</li>)}
            </ul>
          )}
        </Section>
      )}

      {b.decision_maker && (
        <Section title="Decision maker">
          <p>{b.decision_maker.background}</p>
          {(b.decision_maker.likely_priorities || []).length > 0 && (
            <p className="text-xs opacity-80 mt-1">
              Priorities: {b.decision_maker.likely_priorities.join(' · ')}
            </p>
          )}
          {b.decision_maker.communication_style_guess && (
            <p className="text-xs opacity-80">Style: {b.decision_maker.communication_style_guess}</p>
          )}
        </Section>
      )}

      {(b.likely_objections || []).length > 0 && (
        <Section title="Likely objections">
          <ul className="space-y-1.5">
            {b.likely_objections.map((o, i) => (
              <li key={i} className="text-xs">
                <span className="font-medium">“{o.objection}”</span> — {o.your_response}
              </li>
            ))}
          </ul>
        </Section>
      )}

      {(b.case_studies_to_mention || []).length > 0 && (
        <Section title="Case studies to mention">
          <ul className="list-disc pl-5 text-xs">
            {b.case_studies_to_mention.map((c, i) => <li key={i}>{c}</li>)}
          </ul>
        </Section>
      )}

      {b.suggested_opener && (
        <Section title="Suggested opener">
          <p className="bg-white/70 rounded-lg p-3 italic text-xs">{b.suggested_opener}</p>
        </Section>
      )}

      {(b.questions_to_ask || []).length > 0 && (
        <Section title="Questions to ask">
          <ul className="list-disc pl-5 text-xs">
            {b.questions_to_ask.map((q, i) => <li key={i}>{q}</li>)}
          </ul>
        </Section>
      )}

      {b.watch_outs && (
        <p className="text-xs bg-amber-50 border border-amber-200 text-amber-900 rounded-lg p-2">
          ⚠️ {b.watch_outs}
        </p>
      )}
    </div>
  );
}

function Section({ title, children }) {
  return (
    <div>
      <p className="text-[10px] uppercase font-bold tracking-wide opacity-70 mb-1">{title}</p>
      {children}
    </div>
  );
}

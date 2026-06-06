import { useEffect, useState } from 'react';
import { api } from '../api';

const TONE = {
  good: 'bg-emerald-50 border-emerald-200 text-emerald-800',
  ok: 'bg-amber-50 border-amber-200 text-amber-800',
  risky: 'bg-red-50 border-red-200 text-red-800',
};

// Inline deliverability score for a draft. Debounced lint call.
export default function DeliverabilityCheck({ subject, body }) {
  const [res, setRes] = useState(null);

  useEffect(() => {
    if (!body) { setRes(null); return; }
    const t = setTimeout(async () => {
      try {
        const r = await api('/deliverability/lint', {
          method: 'POST',
          body: JSON.stringify({ subject: subject || '', body }),
        });
        setRes(r);
      } catch { /* ignore */ }
    }, 400);
    return () => clearTimeout(t);
  }, [subject, body]);

  if (!res) return null;
  const tone = TONE[res.verdict] || TONE.ok;

  return (
    <div className={`rounded-lg border p-3 mt-2 ${tone}`}>
      <div className="flex items-center justify-between">
        <p className="text-sm font-semibold">
          Deliverability: {res.score}/100 · {res.verdict.toUpperCase()}
        </p>
        <span className="text-[11px] opacity-70">{res.word_count} words</span>
      </div>
      {res.issues?.length > 0 && (
        <ul className="list-disc pl-5 mt-1 text-xs space-y-0.5">
          {res.issues.map((s, i) => <li key={i}>{s}</li>)}
        </ul>
      )}
      {res.verdict === 'good' && (!res.issues || res.issues.length === 0) && (
        <p className="text-xs mt-1">Clean — this should land in the inbox.</p>
      )}
    </div>
  );
}

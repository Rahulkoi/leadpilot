const LABELS = {
  icp_clarity: 'ICP clarity',
  feedback_volume: 'Feedback volume',
  speed_to_contact: 'Speed to contact',
  conversion_rate: 'Conversion rate',
  outreach_quality: 'Outreach quality',
  followup_discipline: 'Follow-up discipline',
};

function Bar({ value }) {
  const v = Math.max(0, Math.min(100, Math.round(value || 0)));
  const tone =
    v >= 75 ? 'bg-emerald-500' :
    v >= 40 ? 'bg-indigo-500' :
    'bg-amber-500';
  return (
    <div className="w-20 h-1.5 bg-gray-100 rounded-full overflow-hidden">
      <div className={`h-full ${tone}`} style={{ width: `${v}%` }} />
    </div>
  );
}

export default function ScoreCard({ score, confidence }) {
  const overall = score?.overall != null ? Math.round(score.overall) : null;
  const breakdown = score?.breakdown || {};
  const metrics = score?.metrics || {};

  const overdue = metrics.overdue_followups;
  const replyRate = metrics.reply_rate_pct;

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
      <p className="text-xs text-gray-500 uppercase tracking-wide">Your LeadPilot score</p>
      <p className="text-3xl font-bold text-gray-900 mt-2">
        {overall != null ? overall : '—'}
        <span className="text-base font-normal text-gray-400">/100</span>
      </p>
      {confidence != null && (
        <p className="text-xs text-gray-500 mt-1">
          ICP confidence: {Math.round(confidence * 100)}%
        </p>
      )}
      <dl className="mt-3 space-y-1.5">
        {Object.entries(breakdown).map(([k, v]) => (
          <div key={k} className="flex items-center justify-between text-xs">
            <dt className="text-gray-500">{LABELS[k] || k.replace(/_/g, ' ')}</dt>
            <dd className="flex items-center gap-2">
              <Bar value={v} />
              <span className="text-gray-800 font-medium w-6 text-right">{Math.round(v)}</span>
            </dd>
          </div>
        ))}
      </dl>
      {(overdue > 0 || (replyRate != null && replyRate > 0)) && (
        <div className="mt-3 pt-3 border-t border-gray-100 text-[11px] text-gray-500 space-y-0.5">
          {overdue > 0 && (
            <p>⚠️ {overdue} lead{overdue > 1 ? 's' : ''} waiting on follow-up.</p>
          )}
          {replyRate != null && replyRate > 0 && (
            <p>✉️ Reply rate so far: {replyRate}%.</p>
          )}
        </div>
      )}
    </div>
  );
}

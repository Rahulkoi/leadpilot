export default function WhyModal({ rec, onClose }) {
  const sd = rec.signal_data || {};
  const reasons = [
    sd.why_match,
    sd.why_now,
    sd.why_it_fits,
    sd.re_engagement_angle,
    sd.intro_path,
    sd.competitor_issue,
    sd.expansion_signal,
    sd.pitch_angle,
  ].filter(Boolean);

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4" onClick={onClose}>
      <div
        className="bg-white rounded-xl shadow-xl max-w-lg w-full p-6"
        onClick={(e) => e.stopPropagation()}
      >
        <h3 className="text-lg font-semibold text-gray-900 mb-1">Why I recommended this</h3>
        <p className="text-sm text-gray-500 mb-4">{rec.title}</p>

        {reasons.length ? (
          <ol className="list-decimal pl-5 space-y-2 text-sm text-gray-800 mb-4">
            {reasons.map((r, i) => <li key={i}>{r}</li>)}
          </ol>
        ) : (
          <p className="text-sm text-gray-600 mb-4">No specific reasoning attached.</p>
        )}

        {rec.explanation && (
          <div className="bg-gray-50 rounded-lg p-3 text-xs text-gray-700 mb-4 whitespace-pre-wrap">
            {rec.explanation}
          </div>
        )}

        <div className="flex justify-end">
          <button
            onClick={onClose}
            className="bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700"
          >
            Got it
          </button>
        </div>
      </div>
    </div>
  );
}

import { useRef, useState } from 'react';

const URGENCY_COLORS = {
  red: 'bg-red-50 border-red-200 text-red-700',
  orange: 'bg-orange-50 border-orange-200 text-orange-700',
  yellow: 'bg-yellow-50 border-yellow-200 text-yellow-700',
  green: 'bg-emerald-50 border-emerald-200 text-emerald-700',
};

// Pixel threshold for a swipe to count as a decision.
const SWIPE_THRESHOLD = 90;
// Drag amount at which we fully commit (card flies off-screen).
const SWIPE_COMMIT = 220;

export default function RecommendationCard({ rec, onAccept, onReject, onSnooze, onWhy, onFeedback }) {
  const sd = rec.signal_data || {};
  const lead = sd.lead || sd.existing_client || {};
  const company = lead.company_name || sd.company_name || rec.title;
  const person = lead.full_name ? `${lead.full_name}${lead.title ? `, ${lead.title}` : ''}` : null;
  const signal = sd.signal || sd.expansion_signal || sd.competitor_issue || sd.new_signal;
  const why = sd.why_match || sd.why_now || sd.why_it_fits || sd.re_engagement_angle || sd.intro_path;
  const urgencyClass = URGENCY_COLORS[rec.urgency] || 'bg-gray-50 border-gray-200 text-gray-600';

  const startX = useRef(null);
  const [dx, setDx] = useState(0);
  const [committed, setCommitted] = useState(null);  // 'accept' | 'reject' | null

  function onTouchStart(e) {
    if (committed) return;
    startX.current = e.touches[0].clientX;
  }

  function onTouchMove(e) {
    if (startX.current == null || committed) return;
    setDx(e.touches[0].clientX - startX.current);
  }

  function onTouchEnd() {
    if (startX.current == null || committed) {
      setDx(0);
      startX.current = null;
      return;
    }
    if (dx > SWIPE_THRESHOLD) {
      setCommitted('accept');
      setDx(SWIPE_COMMIT);
      setTimeout(() => onAccept(), 200);
    } else if (dx < -SWIPE_THRESHOLD) {
      setCommitted('reject');
      setDx(-SWIPE_COMMIT);
      setTimeout(() => onReject(), 200);
    } else {
      setDx(0);
    }
    startX.current = null;
  }

  const rotate = Math.max(-12, Math.min(12, dx / 18));
  const tint =
    dx > 30 ? 'rgba(16, 185, 129, ' + Math.min(0.15, dx / 800) + ')' :
    dx < -30 ? 'rgba(239, 68, 68, ' + Math.min(0.15, -dx / 800) + ')' :
    'transparent';
  const overlay =
    dx > SWIPE_THRESHOLD ? '👍 Approve' :
    dx < -SWIPE_THRESHOLD ? '👎 Reject' :
    null;

  return (
    <div
      className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 relative touch-pan-y select-none"
      style={{
        transform: `translateX(${dx}px) rotate(${rotate}deg)`,
        transition: startX.current == null ? 'transform 200ms ease-out' : 'none',
        backgroundColor: tint,
      }}
      onTouchStart={onTouchStart}
      onTouchMove={onTouchMove}
      onTouchEnd={onTouchEnd}
    >
      {overlay && (
        <div
          className={`absolute top-3 ${dx > 0 ? 'left-3' : 'right-3'} px-3 py-1 rounded-full text-xs font-bold ${
            dx > 0 ? 'bg-emerald-600 text-white' : 'bg-red-600 text-white'
          }`}
        >
          {overlay}
        </div>
      )}

      <div className="flex items-start justify-between gap-4">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 mb-1">
            {rec.urgency && (
              <span className={`text-xs font-medium px-2 py-0.5 rounded-full border ${urgencyClass}`}>
                {rec.urgency.toUpperCase()}
              </span>
            )}
            {rec.score != null && (
              <span className="text-xs text-gray-400">score {Math.round(rec.score)}/100</span>
            )}
          </div>
          <p className="text-sm font-semibold text-gray-900">{company}</p>
          {person && <p className="text-xs text-gray-500 mt-0.5">{person}</p>}
          {signal && (
            <p className="text-sm text-gray-700 mt-2">
              <span className="font-medium">🔥 Signal:</span> {signal}
            </p>
          )}
          {why && <p className="text-sm text-gray-600 mt-1">💡 {why}</p>}
          {sd.suggested_message && (
            <details className="mt-2 text-sm">
              <summary className="text-xs text-indigo-600 cursor-pointer">Suggested message</summary>
              <p className="text-gray-700 whitespace-pre-wrap mt-1 text-sm">{sd.suggested_message}</p>
            </details>
          )}
        </div>
      </div>

      <p className="mt-3 text-[10px] text-gray-400 sm:hidden">
        Swipe right to approve · swipe left to reject
      </p>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <button
          onClick={onAccept}
          className="bg-indigo-600 text-white px-3 py-1.5 rounded-lg text-xs font-medium hover:bg-indigo-700"
        >
          Add to pipeline
        </button>
        <button
          onClick={onWhy}
          className="bg-gray-100 text-gray-700 px-3 py-1.5 rounded-lg text-xs font-medium hover:bg-gray-200"
        >
          ❓ Why this lead?
        </button>
        <button
          onClick={onSnooze}
          className="bg-gray-100 text-gray-700 px-3 py-1.5 rounded-lg text-xs font-medium hover:bg-gray-200"
        >
          ⏰ Not now
        </button>
        <button
          onClick={onReject}
          className="bg-red-50 text-red-700 px-3 py-1.5 rounded-lg text-xs font-medium hover:bg-red-100"
        >
          Reject
        </button>
        <div className="ml-auto flex gap-1">
          <button
            onClick={() => onFeedback('thumbs_up')}
            className="text-gray-400 hover:text-green-600 text-base"
            title="More like this"
          >👍</button>
          <button
            onClick={() => onFeedback('thumbs_down')}
            className="text-gray-400 hover:text-red-600 text-base"
            title="Less like this"
          >👎</button>
        </div>
      </div>
    </div>
  );
}

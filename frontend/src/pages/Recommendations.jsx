import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api';
import { useToast } from '../context/ToastContext';
import { SkeletonTable } from '../components/Skeleton';
import RecommendationCard from '../components/RecommendationCard';
import WhyModal from '../components/WhyModal';
import SnoozeModal from '../components/SnoozeModal';
import WeatherBar from '../components/WeatherBar';
import ScoreCard from '../components/ScoreCard';
import DebriefModal from '../components/DebriefModal';

const SECTIONS = [
  { key: 'act_today', title: '🔴 Act today', endpoint: '/recommendations/act-today' },
  { key: 'comeback_opportunities', title: '🔄 Comeback opportunities', endpoint: '/recommendations/comebacks' },
  { key: 'lookalike_leads', title: '🏢 Lookalike leads', endpoint: '/recommendations/lookalikes' },
  { key: 'warm_intros', title: '🤝 Warm intros possible', endpoint: '/recommendations/warm-intros' },
  { key: 'expansion_alerts', title: '📈 Expansion alerts', endpoint: '/recommendations/expansion' },
  { key: 'competitor_alerts', title: '⚔️  Competitor weak spots', endpoint: '/recommendations/competitor-intel' },
];

export default function Recommendations() {
  const [brief, setBrief] = useState(null);
  const [weather, setWeather] = useState(null);
  const [score, setScore] = useState(null);
  const [sections, setSections] = useState({});
  const [pendingDebriefs, setPendingDebriefs] = useState([]);
  const [debriefOpen, setDebriefOpen] = useState(null);
  const [learningNotes, setLearningNotes] = useState([]);
  const [dismissedNotes, setDismissedNotes] = useState(
    () => new Set(JSON.parse(localStorage.getItem('lp_dismissed_notes') || '[]'))
  );
  const [loading, setLoading] = useState(true);
  const [whyOpen, setWhyOpen] = useState(null);
  const [snoozeOpen, setSnoozeOpen] = useState(null);
  const [running, setRunning] = useState(false);
  const toast = useToast();
  const navigate = useNavigate();

  useEffect(() => {
    // Bounce new users into the wizard the first time they land here.
    api('/agents/onboarding/status')
      .then(s => {
        if (s && s.onboarded === false) {
          navigate('/onboarding', { replace: true });
        } else {
          load();
        }
      })
      .catch(() => load());
  }, []);

  async function load() {
    setLoading(true);
    try {
      const [b, w, s, d, ln, ...lists] = await Promise.all([
        api('/recommendations/daily-brief').catch(() => null),
        api('/recommendations/weather').catch(() => null),
        api('/recommendations/score').catch(() => null),
        api('/meetings/pending-debrief').catch(() => []),
        api('/recommendations/learning-notes').catch(() => []),
        ...SECTIONS.map(sec => api(sec.endpoint).catch(() => [])),
      ]);
      setBrief(b);
      setWeather(w);
      setScore(s);
      setPendingDebriefs(Array.isArray(d) ? d : []);
      setLearningNotes(Array.isArray(ln) ? ln : []);
      const byKey = {};
      SECTIONS.forEach((sec, i) => { byKey[sec.key] = lists[i] || []; });
      setSections(byKey);
    } catch (e) {
      toast.error('Failed to load recommendations');
    } finally {
      setLoading(false);
    }
  }

  function dismissNote(id) {
    const next = new Set(dismissedNotes);
    next.add(id);
    setDismissedNotes(next);
    localStorage.setItem('lp_dismissed_notes', JSON.stringify(Array.from(next)));
  }

  async function submitDebrief(outcome, reason) {
    if (!debriefOpen) return;
    try {
      await api(`/meetings/${debriefOpen.id}/debrief`, {
        method: 'POST',
        body: JSON.stringify({ outcome, reason }),
      });
      toast.success('Got it — that teaches LeadPilot a lot.');
      setDebriefOpen(null);
      setPendingDebriefs(prev => prev.filter(m => m.id !== debriefOpen.id));
    } catch (e) {
      toast.error(e.message || 'Failed to save debrief');
    }
  }

  async function runEngine() {
    setRunning(true);
    try {
      await api('/recommendations/run-engine', {
        method: 'POST', body: JSON.stringify({}),
      });
      toast.success('Engine running in background. Check back in a minute.');
    } catch (e) {
      toast.error(e.message || 'Failed to run engine');
    } finally {
      setRunning(false);
    }
  }

  async function feedback(rec, value) {
    try {
      await api(`/recommendations/${rec.id}/feedback`, {
        method: 'POST', body: JSON.stringify({ feedback: value }),
      });
      toast.success('Thanks — that helps me learn');
    } catch (e) { toast.error(e.message); }
  }

  async function accept(rec) {
    try {
      await api(`/recommendations/${rec.id}/accept`, { method: 'POST' });
      toast.success('Added to your pipeline');
      load();
    } catch (e) { toast.error(e.message); }
  }

  async function reject(rec) {
    try {
      await api(`/recommendations/${rec.id}/reject`, { method: 'POST' });
      load();
    } catch (e) { toast.error(e.message); }
  }

  async function snooze(rec, when, condition) {
    try {
      await api(`/recommendations/${rec.id}/not-now`, {
        method: 'POST',
        body: JSON.stringify({ when, condition }),
      });
      toast.success('Snoozed');
      setSnoozeOpen(null);
      load();
    } catch (e) { toast.error(e.message); }
  }

  const greeting = useMemo(() => brief?.greeting || 'Welcome back.', [brief]);

  if (loading) return <SkeletonTable rows={6} />;

  return (
    <div>
      <div className="flex items-start justify-between mb-6 gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">{greeting}</h1>
          {brief?.streak ? (
            <p className="text-sm text-gray-500 mt-1">🔥 {brief.streak}-day streak</p>
          ) : null}
        </div>
        <button
          onClick={runEngine}
          disabled={running}
          className="bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50"
        >
          {running ? 'Running…' : 'Refresh recommendations'}
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
        <ScoreCard score={score} confidence={brief?.icp_confidence} />
        <WeatherBar weather={weather} seasonal={brief?.seasonal} />
        <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
          <p className="text-xs text-gray-500 uppercase tracking-wide">This week</p>
          {brief?.weekly_stats ? (
            <>
              <p className="text-2xl font-bold text-gray-900 mt-2">
                {brief.weekly_stats.replies}
                <span className="text-base font-normal text-gray-400">
                  {' '}replies ({brief.weekly_stats.reply_rate}%)
                </span>
              </p>
              <p className="text-xs text-gray-500 mt-1">
                {brief.weekly_stats.leads_found} leads · {brief.weekly_stats.contacted} contacted ·{' '}
                {brief.weekly_stats.meetings} meetings
              </p>
            </>
          ) : (
            <p className="text-sm text-gray-500 mt-2">No activity yet this week.</p>
          )}
        </div>
      </div>

      {learningNotes.filter(n => !dismissedNotes.has(n.id)).length > 0 && (
        <div className="mb-4 flex flex-wrap gap-2">
          {learningNotes
            .filter(n => !dismissedNotes.has(n.id))
            .slice(0, 4)
            .map(n => (
              <div
                key={n.id}
                className="flex items-start gap-2 bg-purple-50 border border-purple-100 text-purple-900 rounded-full pl-3 pr-1 py-1 text-xs max-w-md"
              >
                <span className="font-medium">
                  {n.action === 'icp_evolved' ? '🎯 ICP sharper:' : '📊 Learned:'}
                </span>
                <span className="truncate" title={n.details?.pattern || n.details?.headline}>
                  {n.details?.recommendation || n.details?.pattern || n.details?.headline || 'New insight'}
                </span>
                <button
                  onClick={() => dismissNote(n.id)}
                  className="text-purple-400 hover:text-purple-700 px-1.5"
                  aria-label="Dismiss"
                >×</button>
              </div>
            ))}
        </div>
      )}

      {pendingDebriefs.length > 0 && (
        <div className="bg-indigo-50 border border-indigo-100 rounded-xl p-4 mb-6">
          <p className="text-xs font-medium text-indigo-700 mb-2">
            🗒️ {pendingDebriefs.length} meeting{pendingDebriefs.length > 1 ? 's' : ''} need a quick debrief
          </p>
          <div className="flex flex-wrap gap-2">
            {pendingDebriefs.slice(0, 5).map(m => (
              <button
                key={m.id}
                onClick={() => setDebriefOpen(m)}
                className="bg-white border border-indigo-200 text-indigo-700 text-xs px-3 py-1.5 rounded-full hover:bg-indigo-100"
              >
                Debrief: {m.lead_name || m.company_name || 'meeting'} →
              </button>
            ))}
          </div>
        </div>
      )}

      {brief?.pattern_discovered && (
        <div className="bg-yellow-50 border border-yellow-100 rounded-xl p-4 mb-6">
          <p className="text-xs font-medium text-yellow-700 mb-1">📊 Pattern discovered</p>
          <p className="text-sm text-yellow-900">
            {brief.pattern_discovered.pattern || JSON.stringify(brief.pattern_discovered)}
          </p>
          {brief.pattern_discovered.recommendation && (
            <p className="text-xs text-yellow-700 mt-2">{brief.pattern_discovered.recommendation}</p>
          )}
        </div>
      )}

      {brief?.adjacent_opportunity && (
        <div className="bg-emerald-50 border border-emerald-100 rounded-xl p-4 mb-6">
          <p className="text-xs font-medium text-emerald-700 mb-1">🌱 New market idea</p>
          <p className="text-sm text-emerald-900 font-medium">{brief.adjacent_opportunity.title}</p>
          <p className="text-xs text-emerald-800 mt-1">{brief.adjacent_opportunity.explanation}</p>
        </div>
      )}

      {SECTIONS.map(sec => (
        <RecommendationSection
          key={sec.key}
          title={sec.title}
          items={sections[sec.key] || []}
          onAccept={accept}
          onReject={reject}
          onSnooze={(r) => setSnoozeOpen(r)}
          onWhy={(r) => setWhyOpen(r)}
          onFeedback={feedback}
        />
      ))}

      {whyOpen && <WhyModal rec={whyOpen} onClose={() => setWhyOpen(null)} />}
      {snoozeOpen && (
        <SnoozeModal
          rec={snoozeOpen}
          onClose={() => setSnoozeOpen(null)}
          onConfirm={(when, condition) => snooze(snoozeOpen, when, condition)}
        />
      )}
      {debriefOpen && (
        <DebriefModal
          meeting={debriefOpen}
          onClose={() => setDebriefOpen(null)}
          onSubmit={submitDebrief}
        />
      )}
    </div>
  );
}

function RecommendationSection({ title, items, onAccept, onReject, onSnooze, onWhy, onFeedback }) {
  if (!items.length) return null;
  return (
    <div className="mb-8">
      <div className="flex items-center justify-between mb-3">
        <h2 className="text-lg font-semibold text-gray-900">{title}</h2>
        <span className="text-xs text-gray-400">({items.length})</span>
      </div>
      <div className="space-y-3">
        {items.map(r => (
          <RecommendationCard
            key={r.id}
            rec={r}
            onAccept={() => onAccept(r)}
            onReject={() => onReject(r)}
            onSnooze={() => onSnooze(r)}
            onWhy={() => onWhy(r)}
            onFeedback={(v) => onFeedback(r, v)}
          />
        ))}
      </div>
    </div>
  );
}

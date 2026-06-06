import { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import { api } from '../api';
import StatusBadge from '../components/StatusBadge';
import DealCoachCard from '../components/DealCoachCard';
import MeetingBriefingCard from '../components/MeetingBriefingCard';

export default function LeadDetail() {
  const { id } = useParams();
  const [data, setData] = useState(null);
  const [prediction, setPrediction] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api(`/leads/${id}`).then(setData).catch(console.error).finally(() => setLoading(false));
    api(`/leads/${id}/predict`).then(setPrediction).catch(() => setPrediction(null));
  }, [id]);

  if (loading) return <div className="skeleton w-full h-96 rounded-xl" />;
  if (!data) return <p className="text-gray-500">Lead not found.</p>;

  const { lead, messages, activities, meetings = [] } = data;
  const signals = lead.signals || [];
  const upcomingMeeting = meetings.find(m => m.status === 'booked' || m.status === 'pending');
  const enrichment = lead.raw_data?.enrichment;
  const waterfall = lead.raw_data?.contact_waterfall;
  const dossier = lead.raw_data?.conviction;

  const signalIcons = {
    hiring: { emoji: 'briefcase', color: 'bg-blue-100 text-blue-700' },
    funding: { emoji: 'dollar', color: 'bg-green-100 text-green-700' },
    default: { emoji: 'info', color: 'bg-gray-100 text-gray-700' },
  };

  const scoreColor = lead.icp_score >= 80 ? 'bg-green-100 text-green-700' : lead.icp_score >= 60 ? 'bg-yellow-100 text-yellow-700' : 'bg-gray-100 text-gray-600';

  return (
    <div>
      <Link to="/leads" className="text-sm text-indigo-600 hover:underline mb-4 inline-block">&larr; Back to Leads</Link>

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        {/* Left column - 3/5 */}
        <div className="lg:col-span-3 space-y-6">
          {/* Header Card */}
          <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
            <div className="flex items-start justify-between">
              <div>
                <h1 className="text-2xl font-bold text-gray-900">{lead.full_name}</h1>
                <p className="text-gray-600 mt-1">{lead.title} at {lead.company_name}</p>
                <div className="flex items-center gap-3 mt-3">
                  <StatusBadge status={lead.status} />
                  {lead.icp_score != null && (
                    <span className={`text-sm font-semibold px-3 py-1 rounded-full ${scoreColor}`}>
                      ICP Score: {Math.round(lead.icp_score)}
                    </span>
                  )}
                </div>
              </div>
              {lead.linkedin_url && (
                <a href={lead.linkedin_url} target="_blank" rel="noopener noreferrer" className="text-blue-600 hover:text-blue-800 text-sm">LinkedIn &rarr;</a>
              )}
            </div>

            <div className="grid grid-cols-2 gap-4 mt-6 text-sm">
              <div><span className="text-gray-500">Email:</span> <span className="font-medium">{lead.email || 'Not available'}</span></div>
              <div><span className="text-gray-500">Phone:</span> <span className="font-medium">{lead.phone || 'Not available'}</span></div>
              <div><span className="text-gray-500">Location:</span> <span className="font-medium">{lead.location || 'Unknown'}</span></div>
              <div><span className="text-gray-500">Industry:</span> <span className="font-medium">{lead.industry || 'Unknown'}</span></div>
            </div>

            <WaterfallBlock leadId={id} initial={waterfall} />
          </div>

          {/* Personalization hooks from C1 enrichment */}
          {enrichment && (enrichment.personalization_hooks?.length > 0 || enrichment.recent_company_news?.length > 0) && (
            <div className="bg-blue-50 border border-blue-100 rounded-xl p-5">
              <p className="text-xs font-medium text-blue-700 uppercase tracking-wide mb-2">
                Personalization hooks · confidence: {enrichment.confidence}
              </p>
              {enrichment.best_topic_for_opener && (
                <p className="text-sm text-blue-900 font-medium mb-2">
                  💬 Open with: {enrichment.best_topic_for_opener}
                </p>
              )}
              {(enrichment.personalization_hooks || []).map((h, i) => (
                <p key={i} className="text-sm text-blue-900 mt-1">• {h}</p>
              ))}
              {(enrichment.recent_company_news || []).length > 0 && (
                <div className="mt-2 pt-2 border-t border-blue-200">
                  <p className="text-[10px] uppercase tracking-wide text-blue-700 mb-1">Recent news</p>
                  {enrichment.recent_company_news.map((n, i) => (
                    <p key={i} className="text-xs text-blue-800">• {n}</p>
                  ))}
                </div>
              )}
              {enrichment.best_channel_guess && (
                <p className="text-xs text-blue-700 mt-2">
                  Best channel for this lead: <span className="font-medium">{enrichment.best_channel_guess}</span>
                </p>
              )}
            </div>
          )}

          {/* Pre-meeting briefing — only when a meeting exists */}
          {upcomingMeeting && (
            <MeetingBriefingCard meetingId={upcomingMeeting.id} />
          )}

          {/* Conviction proof dossier */}
          {dossier && <ProofDossierCard d={dossier} />}

          {/* Deal coach */}
          <DealCoachCard leadId={id} />

          {/* Deal prediction */}
          {prediction && prediction.sample_size > 0 && (
            <DealPredictionCard p={prediction} />
          )}

          {/* Company Info */}
          {lead.company_info && (
            <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
              <h2 className="text-lg font-semibold text-gray-900 mb-3">Company Overview</h2>
              <p className="text-sm text-gray-600 leading-relaxed whitespace-pre-wrap">{lead.company_info}</p>
            </div>
          )}

          {/* Research Summary */}
          {lead.research_summary && (
            <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
              <h2 className="text-lg font-semibold text-gray-900 mb-3">Research Summary</h2>
              <p className="text-sm text-gray-600 leading-relaxed whitespace-pre-wrap">{lead.research_summary}</p>
            </div>
          )}

          {/* Signals */}
          {signals.length > 0 && (
            <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
              <h2 className="text-lg font-semibold text-gray-900 mb-3">Signals</h2>
              <div className="flex flex-wrap gap-2">
                {signals.map((s, i) => (
                  <span key={i} className="bg-indigo-50 text-indigo-700 px-3 py-1 rounded-full text-sm">{s}</span>
                ))}
              </div>
            </div>
          )}

          {/* Messages */}
          {messages.length > 0 && (
            <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
              <h2 className="text-lg font-semibold text-gray-900 mb-4">Messages</h2>
              <div className="space-y-4">
                {messages.map(m => (
                  <div key={m.id} className="border border-gray-100 rounded-lg p-4">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-sm font-medium text-gray-900 capitalize">{m.message_type.replace(/_/g, ' ')}</span>
                      <StatusBadge status={m.status} />
                    </div>
                    {m.subject && <p className="text-sm font-medium text-gray-700 mb-1">Subject: {m.subject}</p>}
                    <p className="text-sm text-gray-600 whitespace-pre-wrap">{m.body}</p>
                    {m.personalization_notes && (
                      <p className="text-xs text-gray-400 mt-2 italic">Note: {m.personalization_notes}</p>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Right column - Timeline - 2/5 */}
        <div className="lg:col-span-2">
          <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6 sticky top-8">
            <h2 className="text-lg font-semibold text-gray-900 mb-4">Timeline</h2>
            {activities.length > 0 ? (
              <div className="relative">
                <div className="absolute left-4 top-0 bottom-0 w-px bg-gray-200" />
                <div className="space-y-4">
                  {activities.map(a => (
                    <div key={a.id} className="relative pl-10">
                      <div className="absolute left-2.5 w-3 h-3 rounded-full bg-indigo-500 border-2 border-white" />
                      <div>
                        <p className="text-sm font-medium text-gray-900">{a.action.replace(/_/g, ' ')}</p>
                        <p className="text-xs text-gray-500">{a.agent_name} &middot; {new Date(a.created_at).toLocaleString()}</p>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <p className="text-sm text-gray-400">No activity yet.</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function ProofDossierCard({ d }) {
  const strengthTone = {
    strong: 'bg-emerald-100 text-emerald-800',
    weak: 'bg-amber-100 text-amber-800',
    none: 'bg-gray-100 text-gray-500',
  };
  return (
    <div className="bg-white rounded-xl shadow-sm border-2 border-indigo-200 p-6">
      <div className="flex items-center justify-between mb-3">
        <h2 className="text-lg font-semibold text-gray-900">🔬 Proof dossier</h2>
        <span className="text-sm font-bold px-3 py-1 rounded-full bg-indigo-600 text-white">
          Conviction {Math.round(d.conviction)}/100
        </span>
      </div>

      <p className="text-xs text-gray-500 mb-3">
        {d.qualified ? '✅ Passed the quality gate' : '⛔ Rejected'} ·{' '}
        {(d.matched_criteria || []).length} criteria proven
      </p>

      {(d.evidence || []).length > 0 && (
        <div className="space-y-2 mb-4">
          <p className="text-[10px] uppercase tracking-wide text-gray-400">Evidence</p>
          {d.evidence.map((e, i) => (
            <div key={i} className="flex items-start gap-2 text-sm">
              <span className={`text-[10px] uppercase font-bold px-1.5 py-0.5 rounded ${strengthTone[e.strength] || strengthTone.none}`}>
                {e.strength}
              </span>
              <span className="text-gray-700 flex-1">
                <span className="text-gray-400">{e.criterion_key}:</span> {e.fact}
                {e.source_url && (
                  <a href={e.source_url} target="_blank" rel="noopener noreferrer"
                     className="text-indigo-600 hover:underline ml-1">↗ source</a>
                )}
              </span>
            </div>
          ))}
        </div>
      )}

      {(d.disqualifiers || []).length > 0 && (
        <div className="mb-3">
          <p className="text-[10px] uppercase tracking-wide text-gray-400 mb-1">Red-team raised</p>
          {d.disqualifiers.map((dq, i) => (
            <p key={i} className="text-xs text-red-700">
              <span className="font-bold uppercase">{dq.severity}</span>: {dq.reason}
            </p>
          ))}
        </div>
      )}

      {(d.gate_reasons || []).length > 0 && (
        <div className="bg-gray-50 rounded-lg p-3">
          <p className="text-[10px] uppercase tracking-wide text-gray-400 mb-1">Gate decision</p>
          {d.gate_reasons.map((r, i) => (
            <p key={i} className="text-xs text-gray-600">• {r}</p>
          ))}
        </div>
      )}
    </div>
  );
}

function WaterfallBlock({ leadId, initial }) {
  const [res, setRes] = useState(initial || null);
  const [running, setRunning] = useState(false);

  async function run() {
    setRunning(true);
    try {
      const r = await api(`/agents/waterfall/lead/${leadId}`, { method: 'POST' });
      setRes(r);
    } catch { /* ignore */ }
    finally { setRunning(false); }
  }

  const conf = (c) =>
    c >= 0.8 ? 'text-emerald-600' : c >= 0.5 ? 'text-amber-600' : 'text-gray-400';

  return (
    <div className="mt-4 pt-4 border-t border-gray-100">
      <div className="flex items-center justify-between">
        <p className="text-xs font-medium text-gray-600 uppercase tracking-wide">Contact waterfall</p>
        <button onClick={run} disabled={running}
          className="text-xs bg-gray-100 text-gray-700 px-2.5 py-1 rounded-lg hover:bg-gray-200 disabled:opacity-50">
          {running ? 'Enriching…' : res ? 'Re-run' : 'Find contact'}
        </button>
      </div>
      {res && (
        <div className="mt-2 text-sm space-y-1">
          {Object.entries(res.fields || {}).map(([k, v]) => (
            <div key={k} className="flex items-center justify-between">
              <span className="text-gray-700">
                <span className="text-gray-500">{k}:</span> {v.value}
              </span>
              <span className={`text-xs ${conf(v.confidence)}`}>
                {Math.round(v.confidence * 100)}% · {v.source}
              </span>
            </div>
          ))}
          {(!res.fields || Object.keys(res.fields).length === 0) && (
            <p className="text-xs text-gray-400">No contact found from public sources.</p>
          )}
        </div>
      )}
    </div>
  );
}

function DealPredictionCard({ p }) {
  const prob = p.conversion_probability ?? 0;
  const tone =
    prob >= 50 ? 'bg-emerald-50 border-emerald-200 text-emerald-800' :
    prob >= 25 ? 'bg-yellow-50 border-yellow-200 text-yellow-800' :
    'bg-gray-50 border-gray-200 text-gray-700';
  const confTone =
    p.confidence === 'high' ? 'text-emerald-700' :
    p.confidence === 'medium' ? 'text-yellow-700' :
    'text-gray-500';

  return (
    <div className={`rounded-xl border p-6 ${tone}`}>
      <div className="flex items-center justify-between">
        <div>
          <p className="text-xs uppercase tracking-wide opacity-80">Predicted outcome</p>
          <p className="text-3xl font-bold mt-1">{prob}%</p>
          <p className="text-xs opacity-80 mt-1">
            conversion chance · confidence: <span className={`font-semibold ${confTone}`}>{p.confidence}</span>
          </p>
        </div>
        <div className="text-right">
          {p.expected_days_to_meeting != null && (
            <>
              <p className="text-xs uppercase tracking-wide opacity-80">Expected timeline</p>
              <p className="text-xl font-bold mt-1">~{p.expected_days_to_meeting}d</p>
              <p className="text-xs opacity-80">to meeting</p>
            </>
          )}
        </div>
      </div>
      <p className="text-sm mt-3 opacity-90">{p.note}</p>
      {p.similar_wins?.length > 0 && (
        <div className="mt-3">
          <p className="text-xs uppercase tracking-wide opacity-80 mb-1">Similar wins</p>
          <div className="flex flex-wrap gap-2">
            {p.similar_wins.map(w => (
              <span
                key={w.lead_id}
                className="bg-white/60 border border-white text-xs px-2 py-1 rounded-full"
                title={`${w.similarity}% similar`}
              >
                {w.company_name}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

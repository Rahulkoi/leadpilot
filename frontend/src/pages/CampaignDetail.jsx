import { useState, useEffect } from 'react';
import { useParams, Link, useNavigate } from 'react-router-dom';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
import { api } from '../api';
import StatusBadge from '../components/StatusBadge';
import { useToast } from '../context/ToastContext';

const PIPELINE_STAGES = ['found', 'researched', 'scored', 'outreach_drafted', 'approved', 'contacted', 'replied', 'meeting_booked'];

export default function CampaignDetail() {
  const { id } = useParams();
  const [campaign, setCampaign] = useState(null);
  const [leads, setLeads] = useState([]);
  const [funnel, setFunnel] = useState(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [view, setView] = useState('table'); // table or kanban
  const [showEdit, setShowEdit] = useState(false);
  const [editForm, setEditForm] = useState({ name: '', icp_description: '' });
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
  const toast = useToast();
  const navigate = useNavigate();

  useEffect(() => { loadData(); }, [id]);

  // Auto-refresh while campaign is running
  useEffect(() => {
    if (campaign && ['finding_leads', 'researching', 'drafting'].includes(campaign.status)) {
      const interval = setInterval(loadData, 5000);
      return () => clearInterval(interval);
    }
  }, [campaign?.status]);

  async function loadData() {
    try {
      const [c, l, f] = await Promise.all([
        api(`/campaigns/${id}`),
        api(`/leads?campaign_id=${id}`),
        api(`/analytics/funnel/${id}`),
      ]);
      setCampaign(c);
      setLeads(l);
      setFunnel(f);
    } catch (e) {
      toast.error('Failed to load campaign');
    } finally {
      setLoading(false);
    }
  }

  async function handleEdit(e) {
    e.preventDefault();
    try {
      await api(`/campaigns/${id}`, { method: 'PUT', body: JSON.stringify(editForm) });
      toast.success('Campaign updated!');
      setShowEdit(false);
      loadData();
    } catch (e) { toast.error(e.message); }
  }

  async function handleDelete() {
    try {
      await api(`/campaigns/${id}`, { method: 'DELETE' });
      toast.success('Campaign deleted');
      navigate('/campaigns');
    } catch (e) { toast.error(e.message); }
  }

  async function handlePause() {
    try {
      await api(`/campaigns/${id}/pause`, { method: 'POST' });
      toast.success('Campaign paused');
      loadData();
    } catch (e) { toast.error(e.message); }
  }

  async function runCampaign() {
    setRunning(true);
    try {
      await api(`/campaigns/${id}/run`, { method: 'POST' });
      toast.success('Pipeline started!');
      loadData();
    } catch (e) {
      toast.error(e.message);
    } finally {
      setRunning(false);
    }
  }

  async function runConviction() {
    setRunning(true);
    try {
      const r = await api('/conviction/run', {
        method: 'POST',
        body: JSON.stringify({ campaign_id: id, max_candidates: 8 }),
      });
      toast.success(
        `Conviction Engine: ${r.qualified_count} qualified, ${r.rejected_count} rejected (bar ${Math.round(r.threshold)}).`
      );
      loadData();
    } catch (e) {
      toast.error(e.message || 'Conviction run failed');
    } finally {
      setRunning(false);
    }
  }

  const funnelData = funnel ? [
    { name: 'Found', value: funnel.found },
    { name: 'Researched', value: funnel.researched },
    { name: 'Qualified', value: funnel.qualified },
    { name: 'Contacted', value: funnel.contacted },
    { name: 'Replied', value: funnel.replied },
    { name: 'Meeting', value: funnel.meeting_booked },
  ] : [];

  const scoreColor = (score) => {
    if (score >= 80) return 'text-green-600 bg-green-50';
    if (score >= 60) return 'text-yellow-600 bg-yellow-50';
    return 'text-gray-500 bg-gray-50';
  };

  if (loading) return <div className="skeleton w-full h-96 rounded-xl" />;

  const isRunning = ['finding_leads', 'researching', 'drafting'].includes(campaign?.status);

  // Pipeline progress steps
  const pipelineSteps = [
    { key: 'finding_leads', label: 'Finding Leads' },
    { key: 'researching', label: 'Researching' },
    { key: 'drafting', label: 'Drafting Messages' },
    { key: 'ready_for_review', label: 'Complete' },
  ];
  const currentStepIdx = pipelineSteps.findIndex(s => s.key === campaign?.status);
  const completedStatuses = ['ready_for_review', 'active', 'paused', 'completed'];
  const isComplete = completedStatuses.includes(campaign?.status);

  // Lead progress counts
  const totalLeads = leads.length;
  const researchedCount = leads.filter(l => !['found'].includes(l.status)).length;
  const scoredCount = leads.filter(l => l.icp_score != null).length;
  const draftedCount = leads.filter(l => ['outreach_drafted', 'approved', 'contacted', 'replied', 'meeting_booked'].includes(l.status)).length;

  // Kanban columns
  const kanbanCols = [
    { key: 'found', label: 'Found', statuses: ['found'] },
    { key: 'researched', label: 'Researched', statuses: ['researched', 'scored'] },
    { key: 'drafted', label: 'Drafted', statuses: ['outreach_drafted', 'approved'] },
    { key: 'contacted', label: 'Contacted', statuses: ['contacted'] },
    { key: 'replied', label: 'Replied', statuses: ['replied', 'meeting_booked'] },
  ];

  return (
    <div>
      {/* Header */}
      <div className="flex items-start justify-between mb-6">
        <div>
          <Link to="/campaigns" className="text-sm text-indigo-600 hover:underline mb-1 inline-block">&larr; Back to Campaigns</Link>
          <h1 className="text-2xl font-bold text-gray-900">{campaign?.name}</h1>
          <p className="text-sm text-gray-500 mt-1 max-w-2xl">{campaign?.icp_description}</p>
        </div>
        <div className="flex items-center gap-3">
          <StatusBadge status={campaign?.status} />
          {isRunning && (
            <div className="flex items-center gap-2 text-sm text-indigo-600">
              <svg className="w-4 h-4 animate-spin" viewBox="0 0 24 24" fill="none">
                <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" opacity="0.25" />
                <path fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" opacity="0.75" />
              </svg>
              Running...
            </div>
          )}
          {isRunning && (
            <button onClick={handlePause} className="border border-gray-300 text-gray-700 px-3 py-2 rounded-lg text-sm font-medium hover:bg-gray-100">
              Pause
            </button>
          )}
          {(campaign?.status === 'draft' || campaign?.status === 'ready_for_review' || campaign?.status === 'paused') && (
            <button onClick={runCampaign} disabled={running} className="bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50">
              {running ? 'Starting...' : campaign?.status === 'draft' ? 'Run Campaign' : 'Re-run'}
            </button>
          )}
          {!isRunning && (
            <button
              onClick={runConviction}
              disabled={running}
              title="Evidence-gated, quality-over-quantity lead gen. Only surfaces leads it can prove."
              className="bg-gradient-to-r from-violet-600 to-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:opacity-90 disabled:opacity-50"
            >
              {running ? 'Running…' : '🔬 Conviction Engine'}
            </button>
          )}
          {!isRunning && (
            <>
              <button onClick={() => { setEditForm({ name: campaign?.name || '', icp_description: campaign?.icp_description || '' }); setShowEdit(true); }} className="border border-gray-300 text-gray-700 px-3 py-2 rounded-lg text-sm font-medium hover:bg-gray-100">
                Edit
              </button>
              <button onClick={() => setShowDeleteConfirm(true)} className="border border-red-200 text-red-600 px-3 py-2 rounded-lg text-sm font-medium hover:bg-red-50">
                Delete
              </button>
            </>
          )}
        </div>
      </div>

      {/* Edit Modal */}
      {showEdit && (
        <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-2xl max-w-lg w-full p-6">
            <h2 className="text-lg font-semibold mb-4">Edit Campaign</h2>
            <form onSubmit={handleEdit}>
              <div className="mb-4">
                <label className="block text-sm font-medium text-gray-700 mb-1">Campaign Name</label>
                <input type="text" value={editForm.name} onChange={e => setEditForm({ ...editForm, name: e.target.value })}
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none" required />
              </div>
              <div className="mb-6">
                <label className="block text-sm font-medium text-gray-700 mb-1">Ideal Customer Profile (ICP)</label>
                <textarea value={editForm.icp_description} onChange={e => setEditForm({ ...editForm, icp_description: e.target.value })}
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none" rows={4} required />
              </div>
              <div className="flex justify-end gap-3">
                <button type="button" onClick={() => setShowEdit(false)} className="px-4 py-2 text-sm text-gray-600 hover:text-gray-900">Cancel</button>
                <button type="submit" className="bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700">Save Changes</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Delete Confirmation */}
      {showDeleteConfirm && (
        <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-2xl max-w-sm w-full p-6">
            <h2 className="text-lg font-semibold text-gray-900 mb-2">Delete Campaign?</h2>
            <p className="text-sm text-gray-500 mb-6">This will permanently delete the campaign and all its leads. This action cannot be undone.</p>
            <div className="flex justify-end gap-3">
              <button onClick={() => setShowDeleteConfirm(false)} className="px-4 py-2 text-sm text-gray-600 hover:text-gray-900">Cancel</button>
              <button onClick={handleDelete} className="bg-red-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-red-700">Delete</button>
            </div>
          </div>
        </div>
      )}

      {/* Pipeline Progress */}
      {(isRunning || isComplete) && totalLeads > 0 && (
        <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 mb-6">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-gray-700">Pipeline Progress</h2>
            {isRunning && (
              <span className="text-xs text-indigo-600 font-medium">
                {campaign?.status === 'finding_leads' && `${totalLeads} leads found`}
                {campaign?.status === 'researching' && `${researchedCount}/${totalLeads} researched`}
                {campaign?.status === 'drafting' && `${draftedCount}/${scoredCount} messages drafted`}
              </span>
            )}
          </div>
          <div className="flex items-center gap-2">
            {pipelineSteps.map((step, i) => {
              const isActive = step.key === campaign?.status;
              const isDone = isComplete || (currentStepIdx >= 0 && i < currentStepIdx);
              return (
                <div key={step.key} className="flex items-center flex-1">
                  <div className="flex flex-col items-center flex-1">
                    <div className={`w-8 h-8 rounded-full flex items-center justify-center text-xs font-medium transition-all ${
                      isDone ? 'bg-green-100 text-green-700' :
                      isActive ? 'bg-indigo-100 text-indigo-700 ring-2 ring-indigo-300' :
                      'bg-gray-100 text-gray-400'
                    }`}>
                      {isDone ? (
                        <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" /></svg>
                      ) : i + 1}
                    </div>
                    <span className={`text-xs mt-1 ${isActive ? 'text-indigo-600 font-medium' : isDone ? 'text-green-600' : 'text-gray-400'}`}>
                      {step.label}
                    </span>
                  </div>
                  {i < pipelineSteps.length - 1 && (
                    <div className={`h-0.5 flex-1 mx-1 ${isDone ? 'bg-green-300' : 'bg-gray-200'}`} />
                  )}
                </div>
              );
            })}
          </div>
          {isRunning && (
            <div className="mt-3 bg-gray-100 rounded-full h-2 overflow-hidden">
              <div className="bg-indigo-500 h-2 rounded-full transition-all duration-700" style={{
                width: campaign?.status === 'finding_leads' ? '15%' :
                       campaign?.status === 'researching' ? `${Math.max(30, 30 + (researchedCount / Math.max(totalLeads, 1)) * 40)}%` :
                       campaign?.status === 'drafting' ? `${Math.max(70, 70 + (draftedCount / Math.max(scoredCount, 1)) * 25)}%` : '100%'
              }} />
            </div>
          )}
        </div>
      )}

      {/* Funnel */}
      {funnelData.some(d => d.value > 0) && (
        <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6 mb-6">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Conversion Funnel</h2>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={funnelData} layout="vertical">
              <CartesianGrid strokeDasharray="3 3" horizontal={false} />
              <XAxis type="number" />
              <YAxis type="category" dataKey="name" width={80} tick={{ fontSize: 12 }} />
              <Tooltip />
              <Bar dataKey="value" fill="#6366f1" radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* View Toggle */}
      <div className="flex items-center gap-2 mb-4">
        <button onClick={() => setView('table')} className={`px-3 py-1.5 rounded-lg text-sm font-medium ${view === 'table' ? 'bg-indigo-100 text-indigo-700' : 'text-gray-500 hover:text-gray-700'}`}>Table</button>
        <button onClick={() => setView('kanban')} className={`px-3 py-1.5 rounded-lg text-sm font-medium ${view === 'kanban' ? 'bg-indigo-100 text-indigo-700' : 'text-gray-500 hover:text-gray-700'}`}>Kanban</button>
      </div>

      {/* Table View */}
      {view === 'table' && (
        <div className="bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden">
          {leads.length > 0 ? (
            <table className="w-full">
              <thead>
                <tr className="border-b border-gray-100">
                  <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-6 py-3">Name</th>
                  <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-6 py-3">Company</th>
                  <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-6 py-3">Score</th>
                  <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-6 py-3">Status</th>
                  <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-6 py-3">Email</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {leads.map(l => (
                  <tr key={l.id} className="hover:bg-gray-50 transition-colors">
                    <td className="px-6 py-4">
                      <Link to={`/leads/${l.id}`} className="text-sm font-medium text-gray-900 hover:text-indigo-600">{l.full_name}</Link>
                      <p className="text-xs text-gray-500">{l.title}</p>
                    </td>
                    <td className="px-6 py-4 text-sm text-gray-600">{l.company_name}</td>
                    <td className="px-6 py-4">
                      {l.icp_score != null && (
                        <span className={`text-sm font-semibold px-2 py-0.5 rounded ${scoreColor(l.icp_score)}`}>
                          {Math.round(l.icp_score)}
                        </span>
                      )}
                    </td>
                    <td className="px-6 py-4"><StatusBadge status={l.status} /></td>
                    <td className="px-6 py-4 text-sm text-gray-500">{l.email || <span className="text-gray-400 italic">Not found</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="p-12 text-center text-gray-400">
              {isRunning ? (
                <div className="flex flex-col items-center gap-3">
                  <svg className="w-8 h-8 animate-spin text-indigo-400" viewBox="0 0 24 24" fill="none">
                    <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" opacity="0.25" />
                    <path fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" opacity="0.75" />
                  </svg>
                  <p className="text-sm">AI is searching for leads matching your ICP...</p>
                </div>
              ) : (
                <p className="text-sm">No leads yet. Run the campaign to find leads.</p>
              )}
            </div>
          )}
        </div>
      )}

      {/* Kanban View */}
      {view === 'kanban' && (
        <div className="flex gap-4 overflow-x-auto pb-4">
          {kanbanCols.map(col => {
            const colLeads = leads.filter(l => col.statuses.includes(l.status));
            return (
              <div key={col.key} className="min-w-[240px] flex-shrink-0">
                <div className="flex items-center justify-between mb-3">
                  <h3 className="text-sm font-semibold text-gray-700">{col.label}</h3>
                  <span className="text-xs text-gray-400 bg-gray-100 px-2 py-0.5 rounded-full">{colLeads.length}</span>
                </div>
                <div className="space-y-2">
                  {colLeads.map(l => (
                    <Link key={l.id} to={`/leads/${l.id}`} className="block bg-white rounded-lg shadow-sm border border-gray-100 p-3 hover:shadow-md transition-shadow">
                      <p className="text-sm font-medium text-gray-900">{l.full_name}</p>
                      <p className="text-xs text-gray-500">{l.company_name}</p>
                      {l.icp_score != null && (
                        <span className={`text-xs font-medium mt-1 inline-block px-2 py-0.5 rounded ${scoreColor(l.icp_score)}`}>
                          Score: {Math.round(l.icp_score)}
                        </span>
                      )}
                    </Link>
                  ))}
                  {colLeads.length === 0 && (
                    <div className="bg-gray-50 rounded-lg border border-dashed border-gray-200 p-4 text-center text-xs text-gray-400">Empty</div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

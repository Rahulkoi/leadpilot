import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api';
import StatusBadge from '../components/StatusBadge';
import { SkeletonTable } from '../components/Skeleton';
import { useToast } from '../context/ToastContext';

export default function Leads() {
  const [leads, setLeads] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [selected, setSelected] = useState(new Set());
  const toast = useToast();

  useEffect(() => { loadLeads(); }, [search, statusFilter]);

  async function loadLeads() {
    try {
      let url = '/leads?limit=100';
      if (search) url += `&search=${encodeURIComponent(search)}`;
      if (statusFilter) url += `&status=${statusFilter}`;
      const data = await api(url);
      setLeads(data);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }

  function toggleSelect(id) {
    setSelected(prev => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  }

  function toggleAll() {
    if (selected.size === leads.length) setSelected(new Set());
    else setSelected(new Set(leads.map(l => l.id)));
  }

  async function handleBulkAction(action) {
    if (selected.size === 0) return;
    try {
      await api('/leads/bulk-action', {
        method: 'POST',
        body: JSON.stringify({ lead_ids: [...selected], action }),
      });
      toast.success(`${selected.size} leads updated`);
      setSelected(new Set());
      loadLeads();
    } catch (e) { toast.error(e.message); }
  }

  function handleExport() {
    const token = localStorage.getItem('token');
    const url = `http://localhost:8000/api/leads/export/csv${statusFilter ? `?status=${statusFilter}` : ''}`;
    fetch(url, { headers: { Authorization: `Bearer ${token}` } })
      .then(res => res.blob())
      .then(blob => {
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = 'leadpilot-leads.csv';
        a.click();
        toast.success('Leads exported!');
      })
      .catch(() => toast.error('Export failed'));
  }

  const scoreColor = (score) => {
    if (score >= 80) return 'text-green-600 bg-green-50';
    if (score >= 60) return 'text-yellow-600 bg-yellow-50';
    return 'text-gray-500 bg-gray-50';
  };

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Leads</h1>
        <div className="flex gap-2">
          {selected.size > 0 && (
            <>
              <span className="text-sm text-gray-500 self-center mr-2">{selected.size} selected</span>
              <button onClick={() => handleBulkAction('contacted')} className="border border-gray-300 text-gray-700 px-3 py-2 rounded-lg text-sm font-medium hover:bg-gray-100">
                Mark Contacted
              </button>
              <button onClick={() => handleBulkAction('disqualify')} className="border border-red-200 text-red-600 px-3 py-2 rounded-lg text-sm font-medium hover:bg-red-50">
                Disqualify
              </button>
            </>
          )}
          <button onClick={handleExport} className="border border-gray-300 text-gray-700 px-3 py-2 rounded-lg text-sm font-medium hover:bg-gray-100 flex items-center gap-1.5">
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" /></svg>
            Export CSV
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="flex gap-3 mb-6">
        <input
          type="text"
          value={search}
          onChange={e => setSearch(e.target.value)}
          placeholder="Search leads..."
          className="border border-gray-300 rounded-lg px-3 py-2 text-sm w-64 focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none"
        />
        <select
          value={statusFilter}
          onChange={e => setStatusFilter(e.target.value)}
          className="border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none"
        >
          <option value="">All Statuses</option>
          {['found', 'researched', 'scored', 'outreach_drafted', 'approved', 'contacted', 'replied', 'meeting_booked', 'disqualified'].map(s => (
            <option key={s} value={s}>{s.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase())}</option>
          ))}
        </select>
      </div>

      {loading ? (
        <SkeletonTable rows={8} />
      ) : leads.length > 0 ? (
        <div className="bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden">
          <table className="w-full">
            <thead>
              <tr className="border-b border-gray-100">
                <th className="px-4 py-3 w-10">
                  <input type="checkbox" checked={selected.size === leads.length && leads.length > 0} onChange={toggleAll}
                    className="rounded border-gray-300 text-indigo-600 focus:ring-indigo-500" />
                </th>
                <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-6 py-3">Name</th>
                <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-6 py-3">Company</th>
                <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-6 py-3">Score</th>
                <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-6 py-3">Status</th>
                <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-6 py-3">Location</th>
                <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-6 py-3">Source</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {leads.map(l => (
                <tr key={l.id} className={`hover:bg-gray-50 transition-colors ${selected.has(l.id) ? 'bg-indigo-50' : ''}`}>
                  <td className="px-4 py-4">
                    <input type="checkbox" checked={selected.has(l.id)} onChange={() => toggleSelect(l.id)}
                      className="rounded border-gray-300 text-indigo-600 focus:ring-indigo-500" />
                  </td>
                  <td className="px-6 py-4">
                    <Link to={`/leads/${l.id}`} className="text-sm font-medium text-gray-900 hover:text-indigo-600">{l.full_name}</Link>
                    <p className="text-xs text-gray-500">{l.title}</p>
                  </td>
                  <td className="px-6 py-4 text-sm text-gray-600">{l.company_name || '-'}</td>
                  <td className="px-6 py-4">
                    {l.icp_score != null ? (
                      <span className={`text-sm font-semibold px-2 py-0.5 rounded ${scoreColor(l.icp_score)}`}>
                        {Math.round(l.icp_score)}
                      </span>
                    ) : '-'}
                  </td>
                  <td className="px-6 py-4"><StatusBadge status={l.status} /></td>
                  <td className="px-6 py-4 text-sm text-gray-500">{l.location || '-'}</td>
                  <td className="px-6 py-4 text-sm text-gray-500">{l.source || '-'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-12 text-center">
          <svg className="w-16 h-16 mx-auto mb-4 text-gray-300" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0z" />
          </svg>
          <p className="text-gray-500">No leads yet. Run a campaign to find leads matching your ICP.</p>
        </div>
      )}
    </div>
  );
}

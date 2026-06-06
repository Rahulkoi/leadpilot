import { useState, useEffect } from 'react';
import { api } from '../api';
import { useToast } from '../context/ToastContext';
import AutopilotPanel from '../components/AutopilotPanel';
import TrustLedger from '../components/TrustLedger';
import DeliverabilityPanel from '../components/DeliverabilityPanel';
import WhatsAppPanel from '../components/WhatsAppPanel';
import InboundQualifierPanel from '../components/InboundQualifierPanel';

function CompetitorWatchlist({ value, onSave }) {
  const [items, setItems] = useState(Array.isArray(value) ? value : []);
  const [draft, setDraft] = useState('');

  useEffect(() => { setItems(Array.isArray(value) ? value : []); }, [JSON.stringify(value)]);

  function add() {
    const v = draft.trim();
    if (!v) return;
    if (items.includes(v)) { setDraft(''); return; }
    const next = [...items, v].slice(0, 10);
    setItems(next);
    setDraft('');
    onSave(next);
  }

  function remove(name) {
    const next = items.filter(i => i !== name);
    setItems(next);
    onSave(next);
  }

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6 mb-6">
      <h2 className="text-lg font-semibold text-gray-900 mb-1">Competitor watchlist</h2>
      <p className="text-xs text-gray-500 mb-4">
        Add 3–5 competitors. LeadPilot will watch them and alert you when their customers
        are likely shopping (price hikes, outages, layoffs, bad reviews).
      </p>
      <div className="flex flex-wrap gap-2 mb-3">
        {items.length === 0 && (
          <span className="text-xs text-gray-400">No competitors yet.</span>
        )}
        {items.map(name => (
          <span
            key={name}
            className="inline-flex items-center gap-2 bg-gray-100 text-gray-700 rounded-full px-3 py-1 text-xs"
          >
            {name}
            <button
              onClick={() => remove(name)}
              className="text-gray-400 hover:text-red-600"
              aria-label={`Remove ${name}`}
            >×</button>
          </span>
        ))}
      </div>
      <div className="flex gap-2">
        <input
          type="text"
          value={draft}
          placeholder="Competitor name (e.g., Apollo, Lusha)"
          onChange={e => setDraft(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter') add(); }}
          className="border border-gray-300 rounded-lg px-3 py-2 text-sm flex-1 focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none"
          disabled={items.length >= 10}
        />
        <button
          onClick={add}
          disabled={!draft.trim() || items.length >= 10}
          className="bg-indigo-600 text-white px-3 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50"
        >
          Add
        </button>
      </div>
    </div>
  );
}

export default function Settings() {
  const [gmailStatus, setGmailStatus] = useState(null);
  const [hubspotStatus, setHubspotStatus] = useState(null);
  const [settings, setSettings] = useState({});
  const [loading, setLoading] = useState(true);
  const toast = useToast();

  useEffect(() => { loadSettings(); }, []);

  async function loadSettings() {
    try {
      const [gmail, hubspot, ws] = await Promise.all([
        api('/settings/gmail/status').catch(() => ({ connected: false })),
        api('/settings/hubspot/status').catch(() => ({ connected: false })),
        api('/settings/workspace').catch(() => ({})),
      ]);
      setGmailStatus(gmail);
      setHubspotStatus(hubspot);
      setSettings(ws);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }

  async function connectGmail() {
    try {
      const data = await api('/settings/gmail/auth-url');
      window.open(data.auth_url, '_blank');
    } catch (e) {
      toast.error('Failed to get Gmail auth URL. Check Google credentials.');
    }
  }

  async function connectHubspot() {
    try {
      const data = await api('/settings/hubspot/auth-url');
      window.open(data.auth_url, '_blank');
    } catch (e) {
      toast.error('Failed to get HubSpot auth URL. Check HubSpot credentials.');
    }
  }

  async function saveSettings(key, value) {
    try {
      await api('/settings/workspace', {
        method: 'PUT',
        body: JSON.stringify({ [key]: value }),
      });
      setSettings(prev => ({ ...prev, [key]: value }));
      toast.success('Settings saved');
    } catch (e) {
      toast.error('Failed to save settings');
    }
  }

  if (loading) return <div className="skeleton w-full h-96 rounded-xl" />;

  return (
    <div className="max-w-3xl">
      <h1 className="text-2xl font-bold text-gray-900 mb-6">Settings</h1>

      {/* Integrations */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6 mb-6">
        <h2 className="text-lg font-semibold text-gray-900 mb-4">Integrations</h2>

        {/* Gmail */}
        <div className="flex items-center justify-between py-4 border-b border-gray-100">
          <div className="flex items-center gap-4">
            <div className="w-10 h-10 rounded-lg bg-red-50 flex items-center justify-center">
              <svg className="w-5 h-5 text-red-500" viewBox="0 0 24 24" fill="currentColor">
                <path d="M20 18h-2V9.25L12 13 6 9.25V18H4V6h1.2l6.8 4.25L18.8 6H20m0-2H4c-1.11 0-2 .89-2 2v12a2 2 0 002 2h16a2 2 0 002-2V6a2 2 0 00-2-2z" />
              </svg>
            </div>
            <div>
              <p className="text-sm font-medium text-gray-900">Gmail</p>
              <p className="text-xs text-gray-500">Send and receive emails via your Gmail account</p>
            </div>
          </div>
          {gmailStatus?.connected ? (
            <span className="text-sm text-green-600 font-medium flex items-center gap-1">
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" /></svg>
              Connected
            </span>
          ) : (
            <button onClick={connectGmail} className="bg-gray-100 text-gray-700 px-3 py-1.5 rounded-lg text-sm font-medium hover:bg-gray-200">Connect</button>
          )}
        </div>

        {/* HubSpot */}
        <div className="flex items-center justify-between py-4 border-b border-gray-100">
          <div className="flex items-center gap-4">
            <div className="w-10 h-10 rounded-lg bg-orange-50 flex items-center justify-center">
              <svg className="w-5 h-5 text-orange-500" viewBox="0 0 24 24" fill="currentColor">
                <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15l-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z" />
              </svg>
            </div>
            <div>
              <p className="text-sm font-medium text-gray-900">HubSpot</p>
              <p className="text-xs text-gray-500">Sync leads and activities to your CRM</p>
            </div>
          </div>
          {hubspotStatus?.connected ? (
            <span className="text-sm text-green-600 font-medium flex items-center gap-1">
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" /></svg>
              Connected
            </span>
          ) : (
            <button onClick={connectHubspot} className="bg-gray-100 text-gray-700 px-3 py-1.5 rounded-lg text-sm font-medium hover:bg-gray-200">Connect</button>
          )}
        </div>

        {/* Placeholders */}
        {['LinkedIn', 'Slack', 'Salesforce'].map(name => (
          <div key={name} className="flex items-center justify-between py-4 border-b border-gray-100 last:border-0">
            <div className="flex items-center gap-4">
              <div className="w-10 h-10 rounded-lg bg-gray-50 flex items-center justify-center">
                <span className="text-gray-400 text-xs font-bold">{name[0]}</span>
              </div>
              <div>
                <p className="text-sm font-medium text-gray-900">{name}</p>
                <p className="text-xs text-gray-500">Coming soon</p>
              </div>
            </div>
            <span className="text-xs bg-gray-100 text-gray-500 px-2 py-1 rounded-full">Coming Soon</span>
          </div>
        ))}
      </div>

      {/* Autopilot */}
      <AutopilotPanel />

      {/* WhatsApp channel */}
      <WhatsAppPanel />

      {/* Inbound qualifier */}
      <InboundQualifierPanel />

      {/* Deliverability & warmup */}
      <DeliverabilityPanel />

      {/* Trust ledger */}
      <TrustLedger />

      {/* Competitor Watchlist */}
      <CompetitorWatchlist
        value={settings.competitor_watchlist || []}
        onSave={(list) => saveSettings('competitor_watchlist', list)}
      />

      {/* Agent Settings */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6 mb-6">
        <h2 className="text-lg font-semibold text-gray-900 mb-4">Agent Settings</h2>

        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Default Outreach Tone</label>
            <select
              value={settings.tone || 'professional'}
              onChange={e => saveSettings('tone', e.target.value)}
              className="border border-gray-300 rounded-lg px-3 py-2 text-sm w-full focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none"
            >
              <option value="professional">Professional</option>
              <option value="casual">Casual</option>
              <option value="consultative">Consultative</option>
              <option value="direct">Direct</option>
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Max Leads Per Campaign</label>
            <input
              type="number"
              value={settings.max_leads || 10}
              onChange={e => saveSettings('max_leads', parseInt(e.target.value))}
              className="border border-gray-300 rounded-lg px-3 py-2 text-sm w-32 focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none"
              min={1}
              max={100}
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Default Channel</label>
            <select
              value={settings.channel || 'email'}
              onChange={e => saveSettings('channel', e.target.value)}
              className="border border-gray-300 rounded-lg px-3 py-2 text-sm w-full focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none"
            >
              <option value="email">Email</option>
              <option value="linkedin">LinkedIn</option>
            </select>
          </div>
        </div>
      </div>
    </div>
  );
}

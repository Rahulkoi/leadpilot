import { useEffect, useState } from 'react';
import { api } from '../api';
import { useToast } from '../context/ToastContext';

export default function WhatsAppPanel() {
  const [status, setStatus] = useState(null);
  const [form, setForm] = useState({
    access_token: '', phone_number_id: '', waba_id: '', app_secret: '',
    default_template: '', default_lang: 'en',
  });
  const [saving, setSaving] = useState(false);
  const [editing, setEditing] = useState(false);
  const toast = useToast();

  useEffect(() => { load(); }, []);

  async function load() {
    try {
      const s = await api('/whatsapp/status');
      setStatus(s);
      if (!s.connected) setEditing(true);
    } catch { setStatus({ connected: false }); setEditing(true); }
  }

  async function connect() {
    if (!form.access_token || !form.phone_number_id) {
      toast.error('Access token and Phone Number ID are required');
      return;
    }
    setSaving(true);
    try {
      await api('/whatsapp/connect', { method: 'POST', body: JSON.stringify(form) });
      toast.success('WhatsApp connected');
      setEditing(false);
      load();
    } catch (e) { toast.error(e.message || 'Connect failed'); }
    finally { setSaving(false); }
  }

  const upd = (k) => (e) => setForm(f => ({ ...f, [k]: e.target.value }));

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6 mb-6">
      <div className="flex items-center justify-between mb-1">
        <div className="flex items-center gap-2">
          <span className="text-green-600 text-xl">🟢</span>
          <h2 className="text-lg font-semibold text-gray-900">WhatsApp (Cloud API)</h2>
        </div>
        {status?.connected && !editing && (
          <span className="text-sm text-green-600 font-medium">Connected</span>
        )}
      </div>
      <p className="text-xs text-gray-500 mb-4">
        India runs on WhatsApp — the channel Ava has no answer to. First-touch uses an
        approved template; replies within 24h use free text. Opt-outs ("STOP") are honoured.
      </p>

      {status?.connected && !editing ? (
        <div className="text-sm text-gray-700 space-y-1">
          <p>Phone Number ID: <span className="font-mono text-xs">{status.phone_number_id}</span></p>
          {status.waba_id && <p>WABA ID: <span className="font-mono text-xs">{status.waba_id}</span></p>}
          <p>Default template: <span className="font-medium">{status.default_template || '— (set one for first-touch)'}</span></p>
          <p>Language: {status.default_lang}</p>
          <p>Webhook signature: {status.has_app_secret ? '✅ verified' : '⚠️ no app secret set'}</p>
          <button onClick={() => setEditing(true)} className="mt-2 text-xs text-indigo-600 hover:underline">Edit credentials</button>
          <div className="mt-3 p-3 bg-gray-50 rounded-lg text-xs text-gray-500">
            <p className="font-medium text-gray-700 mb-1">Webhook URL (paste into Meta App → WhatsApp → Configuration):</p>
            <code className="break-all">{window.location.origin.replace(':5173', ':8000')}/api/whatsapp/webhook</code>
            <p className="mt-1">Verify token: <code>leadpilot-verify</code> (or your WHATSAPP_VERIFY_TOKEN)</p>
          </div>
        </div>
      ) : (
        <div className="space-y-3">
          {[
            ['access_token', 'Permanent access token *', 'EAAG...'],
            ['phone_number_id', 'Phone Number ID *', '1234567890'],
            ['waba_id', 'WhatsApp Business Account ID', 'optional'],
            ['app_secret', 'App secret (for webhook signature)', 'optional but recommended'],
            ['default_template', 'Default approved template name', 'e.g. intro_outreach'],
          ].map(([k, label, ph]) => (
            <div key={k}>
              <label className="block text-xs font-medium text-gray-700 mb-1">{label}</label>
              <input
                value={form[k]} onChange={upd(k)} placeholder={ph}
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-green-500 outline-none"
              />
            </div>
          ))}
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Template language</label>
            <select value={form.default_lang} onChange={upd('default_lang')}
              className="border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-green-500 outline-none">
              <option value="en">English (en)</option>
              <option value="en_US">English US (en_US)</option>
              <option value="hi">Hindi (hi)</option>
            </select>
          </div>
          <div className="flex gap-2">
            <button onClick={connect} disabled={saving}
              className="bg-green-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-green-700 disabled:opacity-50">
              {saving ? 'Connecting…' : 'Connect WhatsApp'}
            </button>
            {status?.connected && (
              <button onClick={() => setEditing(false)} className="text-sm text-gray-500 px-2">Cancel</button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

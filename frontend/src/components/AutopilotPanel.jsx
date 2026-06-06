import { useEffect, useState } from 'react';
import { api } from '../api';
import { useToast } from '../context/ToastContext';

const TOGGLES = [
  { key: 'auto_send', label: 'Auto-send drafted messages', help: 'Sends approved-quality drafts without manual approval (gated by ICP score below).' },
  { key: 'auto_reply', label: 'Auto-reply to inbound replies', help: 'Lets Claude reply on your behalf to positive/neutral replies. Negative replies always go to you.' },
  { key: 'auto_book_meetings', label: 'Auto-book meetings on positive reply', help: 'Requires Google Calendar OAuth. Agent proposes 3 slots and confirms.' },
  { key: 'auto_snooze_rejections', label: 'Auto-snooze recommendations you ignore', help: 'After 3 ignored recs of the same type, snoozes future ones for a week.' },
  { key: 'auto_experiments', label: 'Auto-run message A/B tests', help: 'Splits sends across 2 variants, picks the winner automatically.' },
  { key: 'auto_enrichment', label: 'Auto-enrich new leads', help: 'Background research on every new lead: posts, podcasts, mutual connections.' },
  { key: 'auto_reactivation', label: 'Auto-run reactivation cadences', help: 'Schedules 30/60/90/180-day touches on cold leads with fresh angles.' },
];

export default function AutopilotPanel() {
  const [config, setConfig] = useState(null);
  const [saving, setSaving] = useState(false);
  const toast = useToast();

  useEffect(() => { load(); }, []);

  async function load() {
    try {
      const r = await api('/agents/trust-config');
      setConfig(r.config);
    } catch (e) {
      console.error(e);
    }
  }

  async function update(patch) {
    setSaving(true);
    try {
      const r = await api('/agents/trust-config', {
        method: 'PUT',
        body: JSON.stringify(patch),
      });
      setConfig(r.config);
    } catch (e) {
      toast.error('Failed to save autopilot setting');
    } finally {
      setSaving(false);
    }
  }

  if (!config) {
    return (
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6 mb-6">
        <div className="h-4 w-32 bg-gray-100 rounded animate-pulse" />
      </div>
    );
  }

  const enabled = !!config.enabled;

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6 mb-6">
      <div className="flex items-start justify-between mb-1">
        <div>
          <h2 className="text-lg font-semibold text-gray-900">Autopilot</h2>
          <p className="text-xs text-gray-500">
            Let LeadPilot take actions on your behalf. The master switch must be on for any sub-toggle to apply.
          </p>
        </div>
        <Toggle
          checked={enabled}
          disabled={saving}
          onChange={(v) => update({ enabled: v })}
          big
        />
      </div>

      <div className={`mt-5 space-y-4 ${enabled ? '' : 'opacity-50 pointer-events-none'}`}>
        {TOGGLES.map(t => (
          <div key={t.key} className="flex items-start justify-between gap-4">
            <div>
              <p className="text-sm font-medium text-gray-900">{t.label}</p>
              <p className="text-xs text-gray-500">{t.help}</p>
            </div>
            <Toggle
              checked={!!config[t.key]}
              disabled={saving}
              onChange={(v) => update({ [t.key]: v })}
            />
          </div>
        ))}

        <div className="pt-4 border-t border-gray-100 grid grid-cols-2 gap-4">
          <NumberField
            label="Min lead ICP score to auto-send"
            value={config.auto_send_min_icp_score}
            min={0}
            max={100}
            onChange={(v) => update({ auto_send_min_icp_score: v })}
          />
          <NumberField
            label="Min workspace score to auto-send"
            value={config.auto_send_min_workspace_score}
            min={0}
            max={100}
            onChange={(v) => update({ auto_send_min_workspace_score: v })}
          />
        </div>
      </div>
    </div>
  );
}

function Toggle({ checked, onChange, disabled, big }) {
  const w = big ? 'w-12 h-7' : 'w-10 h-6';
  const dot = big ? 'w-5 h-5' : 'w-4 h-4';
  const shift = big ? (checked ? 'translate-x-5' : 'translate-x-1') : (checked ? 'translate-x-4' : 'translate-x-1');
  return (
    <button
      type="button"
      onClick={() => !disabled && onChange(!checked)}
      className={`${w} rounded-full relative transition-colors ${
        checked ? 'bg-indigo-600' : 'bg-gray-200'
      } ${disabled ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer'}`}
    >
      <span
        className={`absolute top-1 ${dot} bg-white rounded-full shadow transition-transform ${shift}`}
      />
    </button>
  );
}

function NumberField({ label, value, min, max, onChange }) {
  return (
    <label className="block">
      <span className="text-xs font-medium text-gray-700">{label}</span>
      <input
        type="number"
        min={min}
        max={max}
        value={value ?? 0}
        onChange={e => onChange(parseInt(e.target.value || '0'))}
        className="mt-1 w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none"
      />
    </label>
  );
}

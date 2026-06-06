import { useState } from 'react';

const PRESETS = [
  { label: '1 week', when: '1_week' },
  { label: '1 month', when: '1_month' },
  { label: '3 months', when: '3_months' },
];

const CONDITIONS = [
  { label: 'When they raise funding', value: 'when_funding' },
  { label: 'When they post a job', value: 'when_hiring' },
  { label: 'When they expand', value: 'when_expansion' },
];

export default function SnoozeModal({ rec, onClose, onConfirm }) {
  const [when, setWhen] = useState('1_week');
  const [condition, setCondition] = useState('');

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4" onClick={onClose}>
      <div
        className="bg-white rounded-xl shadow-xl max-w-md w-full p-6"
        onClick={(e) => e.stopPropagation()}
      >
        <h3 className="text-lg font-semibold text-gray-900 mb-1">Not now — remind me…</h3>
        <p className="text-sm text-gray-500 mb-4">{rec.title}</p>

        <p className="text-xs font-medium text-gray-500 mb-2 uppercase">Time</p>
        <div className="flex gap-2 mb-4">
          {PRESETS.map(p => (
            <button
              key={p.when}
              onClick={() => setWhen(p.when)}
              className={`px-3 py-1.5 rounded-lg text-sm font-medium ${
                when === p.when ? 'bg-indigo-600 text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
              }`}
            >
              {p.label}
            </button>
          ))}
        </div>

        <p className="text-xs font-medium text-gray-500 mb-2 uppercase">Or condition (optional)</p>
        <select
          value={condition}
          onChange={(e) => setCondition(e.target.value)}
          className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm mb-4 focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none"
        >
          <option value="">— none —</option>
          {CONDITIONS.map(c => (
            <option key={c.value} value={c.value}>{c.label}</option>
          ))}
        </select>

        <div className="flex justify-end gap-2">
          <button
            onClick={onClose}
            className="bg-gray-100 text-gray-700 px-3 py-2 rounded-lg text-sm hover:bg-gray-200"
          >Cancel</button>
          <button
            onClick={() => onConfirm(when, condition || null)}
            className="bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700"
          >Snooze</button>
        </div>
      </div>
    </div>
  );
}

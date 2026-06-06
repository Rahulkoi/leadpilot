import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api';
import { useToast } from '../context/ToastContext';

const STEPS = [
  {
    key: 'industry',
    title: 'What industry do you sell into?',
    placeholder: 'e.g., SaaS, manufacturing, healthcare, fintech, EdTech',
    type: 'text',
  },
  {
    key: 'what_we_sell',
    title: 'What do you sell?',
    placeholder: 'One sentence — "We sell HR software to mid-market manufacturing companies in India."',
    type: 'textarea',
  },
  {
    key: 'target_market',
    title: 'Who is your ideal customer?',
    placeholder: 'Be specific — company size, geography, decision-maker title.',
    type: 'textarea',
  },
  {
    key: 'deal_size_inr',
    title: 'What\'s your average deal size? (₹)',
    placeholder: 'e.g., 50000',
    type: 'number',
  },
  {
    key: 'tone',
    title: 'How do you talk to prospects?',
    options: [
      { value: 'professional', label: 'Professional & formal' },
      { value: 'consultative', label: 'Consultative & curious' },
      { value: 'casual', label: 'Casual & friendly' },
      { value: 'direct', label: 'Direct & to-the-point' },
    ],
    type: 'choice',
  },
  {
    key: 'monthly_meeting_target',
    title: 'How many meetings per month is your goal? (optional)',
    placeholder: 'e.g., 10',
    type: 'number',
    optional: true,
  },
];

export default function Onboarding() {
  const navigate = useNavigate();
  const toast = useToast();
  const [step, setStep] = useState(0);
  const [answers, setAnswers] = useState({});
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState(null);

  useEffect(() => {
    api('/agents/onboarding/status')
      .then(s => { if (s.onboarded) navigate('/recommendations'); })
      .catch(() => {});
  }, []);

  const current = STEPS[step];
  const isLast = step === STEPS.length - 1;
  const value = answers[current?.key] || '';

  function set(v) {
    setAnswers(prev => ({ ...prev, [current.key]: v }));
  }

  async function submit() {
    setRunning(true);
    try {
      const out = await api('/agents/onboarding', {
        method: 'POST',
        body: JSON.stringify(answers),
      });
      setResult(out);
    } catch (e) {
      toast.error(e.message || 'Onboarding failed');
    } finally {
      setRunning(false);
    }
  }

  function next() {
    if (isLast) submit();
    else setStep(s => s + 1);
  }

  if (result) {
    return (
      <div className="min-h-screen bg-gradient-to-br from-indigo-50 to-purple-50 flex items-center justify-center p-6">
        <div className="bg-white rounded-2xl shadow-xl max-w-2xl w-full p-8">
          <p className="text-sm font-medium text-indigo-600">🎉 You're set up</p>
          <h1 className="text-2xl font-bold text-gray-900 mt-2">{result.campaign_name}</h1>
          <p className="text-sm text-gray-600 mt-2 leading-relaxed">{result.icp_description}</p>

          <div className="mt-4 flex flex-wrap gap-2">
            <span className="text-xs bg-indigo-50 text-indigo-700 px-2 py-1 rounded-full">Tone: {result.tone}</span>
            <span className="text-xs bg-emerald-50 text-emerald-700 px-2 py-1 rounded-full">Channel: {result.channel}</span>
          </div>

          {result.first_actions?.length > 0 && (
            <div className="mt-6">
              <p className="text-xs font-medium text-gray-700 uppercase tracking-wide mb-2">Your first 3 moves</p>
              <ul className="space-y-2">
                {result.first_actions.map((a, i) => (
                  <li key={i} className="flex gap-2 text-sm text-gray-700">
                    <span className="text-indigo-600 font-bold">{i + 1}.</span>
                    <span>{a}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {result.tip && (
            <div className="mt-6 bg-yellow-50 border border-yellow-100 text-yellow-900 rounded-lg p-3 text-sm">
              💡 {result.tip}
            </div>
          )}

          <button
            onClick={() => navigate(`/campaigns/${result.campaign_id}`)}
            className="w-full mt-6 bg-indigo-600 text-white py-3 rounded-lg font-medium hover:bg-indigo-700"
          >
            Open my first campaign →
          </button>
          <button
            onClick={() => navigate('/recommendations')}
            className="w-full mt-2 text-sm text-gray-500 hover:text-gray-700"
          >
            Skip — take me to For You
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-indigo-50 to-purple-50 flex items-center justify-center p-6">
      <div className="bg-white rounded-2xl shadow-xl max-w-xl w-full p-8">
        <div className="flex items-center justify-between mb-6">
          <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">
            Quick setup · {step + 1} of {STEPS.length}
          </p>
          <div className="flex gap-1">
            {STEPS.map((_, i) => (
              <span
                key={i}
                className={`w-6 h-1 rounded-full ${i <= step ? 'bg-indigo-600' : 'bg-gray-200'}`}
              />
            ))}
          </div>
        </div>

        <h1 className="text-2xl font-bold text-gray-900">{current.title}</h1>
        {current.optional && (
          <p className="text-xs text-gray-400 mt-1">Optional — you can skip.</p>
        )}

        <div className="mt-6">
          {current.type === 'text' && (
            <input
              type="text"
              autoFocus
              value={value}
              placeholder={current.placeholder}
              onChange={e => set(e.target.value)}
              onKeyDown={e => { if (e.key === 'Enter' && value.trim()) next(); }}
              className="w-full border border-gray-300 rounded-lg px-4 py-3 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none"
            />
          )}
          {current.type === 'textarea' && (
            <textarea
              autoFocus
              value={value}
              placeholder={current.placeholder}
              onChange={e => set(e.target.value)}
              rows={3}
              className="w-full border border-gray-300 rounded-lg px-4 py-3 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none"
            />
          )}
          {current.type === 'number' && (
            <input
              type="number"
              autoFocus
              value={value}
              placeholder={current.placeholder}
              onChange={e => set(e.target.value ? parseInt(e.target.value) : '')}
              className="w-full border border-gray-300 rounded-lg px-4 py-3 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none"
            />
          )}
          {current.type === 'choice' && (
            <div className="space-y-2">
              {current.options.map(o => (
                <button
                  key={o.value}
                  onClick={() => set(o.value)}
                  className={`w-full text-left border px-4 py-3 rounded-lg text-sm transition ${
                    value === o.value
                      ? 'border-indigo-500 bg-indigo-50 text-indigo-900'
                      : 'border-gray-200 hover:bg-gray-50 text-gray-700'
                  }`}
                >
                  {o.label}
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="flex items-center justify-between mt-8">
          {step > 0 ? (
            <button
              onClick={() => setStep(s => s - 1)}
              className="text-sm text-gray-500 hover:text-gray-700"
            >
              ← Back
            </button>
          ) : <span />}

          <div className="flex items-center gap-2">
            {current.optional && (
              <button onClick={() => next()} className="text-sm text-gray-500 hover:text-gray-700">
                Skip
              </button>
            )}
            <button
              onClick={next}
              disabled={running || (!current.optional && !String(value).trim())}
              className="bg-indigo-600 text-white px-6 py-2.5 rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50"
            >
              {running ? 'Setting up…' : isLast ? 'Finish' : 'Continue →'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

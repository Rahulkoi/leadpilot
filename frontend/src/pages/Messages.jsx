import { useState, useEffect } from 'react';
import { api } from '../api';
import StatusBadge from '../components/StatusBadge';
import { SkeletonTable } from '../components/Skeleton';
import { useToast } from '../context/ToastContext';
import ReplyCoach from '../components/ReplyCoach';
import DeliverabilityCheck from '../components/DeliverabilityCheck';

const TABS = [
  { key: 'draft', label: 'Drafts' },
  { key: 'approved', label: 'Approved' },
  { key: 'sent', label: 'Sent' },
  { key: 'replied', label: 'Replied' },
];

export default function Messages() {
  const [tab, setTab] = useState('draft');
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(true);
  const [expanded, setExpanded] = useState(null);
  const [suggestedTime, setSuggestedTime] = useState({});  // by message id
  const toast = useToast();

  useEffect(() => { loadMessages(); }, [tab]);

  async function loadSuggestedTime(messageId) {
    if (suggestedTime[messageId]) return;
    try {
      const data = await api(`/messages/${messageId}/suggested-time`);
      setSuggestedTime(prev => ({ ...prev, [messageId]: data }));
    } catch (e) {
      // Non-blocking — if the suggestion fails, just don't show the chip.
    }
  }

  async function loadMessages() {
    setLoading(true);
    try {
      const statusMap = {
        draft: 'draft',
        approved: 'approved',
        sent: 'sent',
        replied: 'replied',
      };
      const data = await api(`/messages?status=${statusMap[tab]}`);
      setMessages(data);
    } catch (e) {
      toast.error('Failed to load messages');
    } finally {
      setLoading(false);
    }
  }

  async function handleAction(id, action) {
    try {
      await api(`/messages/${id}/${action}`, { method: 'POST' });
      const label = action === 'send' ? 'sent' : `${action}d`;
      toast.success(`Message ${label}!`);
      loadMessages();
    } catch (e) {
      toast.error(e.message);
    }
  }

  return (
    <div>
      <h1 className="text-2xl font-bold text-gray-900 mb-6">Messages</h1>

      {/* Tabs */}
      <div className="flex gap-1 mb-6 bg-gray-100 rounded-lg p-1 w-fit">
        {TABS.map(t => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`px-4 py-2 rounded-md text-sm font-medium transition-colors ${
              tab === t.key ? 'bg-white text-gray-900 shadow-sm' : 'text-gray-500 hover:text-gray-700'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {loading ? (
        <SkeletonTable rows={5} />
      ) : messages.length > 0 ? (
        <div className="space-y-3">
          {messages.map(m => (
            <div key={m.id} className="bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden">
              <div
                className="px-6 py-4 cursor-pointer hover:bg-gray-50 transition-colors"
                onClick={() => {
                  const next = expanded === m.id ? null : m.id;
                  setExpanded(next);
                  if (next && tab === 'approved') loadSuggestedTime(m.id);
                }}
              >
                <div className="flex items-center justify-between">
                  <div className="flex-1">
                    <div className="flex items-center gap-3">
                      <span className="text-sm font-medium text-gray-900">{m.lead_name || 'Unknown Lead'}</span>
                      <span className="text-xs text-gray-400">{m.company_name}</span>
                      <StatusBadge status={m.message_type} />
                    </div>
                    {m.subject && <p className="text-sm text-gray-600 mt-1">{m.subject}</p>}
                  </div>
                  <div className="flex items-center gap-3">
                    <StatusBadge status={m.status} />
                    {m.reply_classification && <StatusBadge status={m.reply_classification} />}
                    <svg className={`w-4 h-4 text-gray-400 transition-transform ${expanded === m.id ? 'rotate-180' : ''}`} fill="none" viewBox="0 0 24 24" stroke="currentColor">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                    </svg>
                  </div>
                </div>
              </div>

              {expanded === m.id && (
                <div className="px-6 py-4 border-t border-gray-100 bg-gray-50">
                  <div className="text-sm text-gray-700 whitespace-pre-wrap mb-4">{m.body}</div>
                  {m.personalization_notes && (
                    <p className="text-xs text-gray-400 italic mb-4">Personalization: {m.personalization_notes}</p>
                  )}
                  {m.reply_text && (
                    <>
                      <div className="bg-blue-50 border border-blue-100 rounded-lg p-4 mb-4">
                        <p className="text-xs font-medium text-blue-700 mb-1">Reply:</p>
                        <p className="text-sm text-blue-800">{m.reply_text}</p>
                      </div>
                      <ReplyCoach
                        inboundReply={m.reply_text}
                        leadContext={{
                          lead_name: m.lead_name,
                          company_name: m.company_name,
                        }}
                      />
                    </>
                  )}
                  {tab === 'draft' && (
                    <>
                      <DeliverabilityCheck subject={m.subject} body={m.body} />
                      <div className="flex gap-2 mt-3">
                        <button onClick={() => handleAction(m.id, 'approve')} className="bg-green-600 text-white px-3 py-1.5 rounded-lg text-sm font-medium hover:bg-green-700">
                          Approve
                        </button>
                        <button onClick={() => handleAction(m.id, 'reject')} className="bg-red-100 text-red-700 px-3 py-1.5 rounded-lg text-sm font-medium hover:bg-red-200">
                          Reject
                        </button>
                      </div>
                    </>
                  )}
                  {tab === 'approved' && (
                    <div>
                      {suggestedTime[m.id] && (
                        <div className="bg-indigo-50 border border-indigo-100 rounded-lg p-3 mb-3 text-xs text-indigo-900">
                          <p className="font-medium mb-0.5">
                            ⏰ Optimal time: {suggestedTime[m.id].ist_day} {suggestedTime[m.id].ist_window} IST
                          </p>
                          <p className="text-indigo-700">{suggestedTime[m.id].explanation}</p>
                          <p className="text-indigo-700 mt-1">
                            Next slot: {new Date(suggestedTime[m.id].suggested_at_utc).toLocaleString()}
                          </p>
                        </div>
                      )}
                      <div className="flex gap-2">
                        <button onClick={() => handleAction(m.id, 'send')} className="bg-indigo-600 text-white px-3 py-1.5 rounded-lg text-sm font-medium hover:bg-indigo-700">
                          Send now
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      ) : (
        <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-12 text-center">
          <svg className="w-16 h-16 mx-auto mb-4 text-gray-300" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
          </svg>
          <p className="text-gray-500">No {tab} messages yet.</p>
        </div>
      )}
    </div>
  );
}

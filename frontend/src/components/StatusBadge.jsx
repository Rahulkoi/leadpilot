const statusColors = {
  // Campaign statuses
  draft: 'bg-gray-100 text-gray-600',
  finding_leads: 'bg-blue-100 text-blue-700',
  researching: 'bg-indigo-100 text-indigo-700',
  drafting: 'bg-purple-100 text-purple-700',
  ready_for_review: 'bg-yellow-100 text-yellow-700',
  active: 'bg-green-100 text-green-700',
  paused: 'bg-orange-100 text-orange-700',
  completed: 'bg-gray-100 text-gray-600',
  // Lead statuses
  found: 'bg-blue-100 text-blue-700',
  researched: 'bg-indigo-100 text-indigo-700',
  scored: 'bg-purple-100 text-purple-700',
  outreach_drafted: 'bg-yellow-100 text-yellow-700',
  approved: 'bg-green-100 text-green-700',
  contacted: 'bg-teal-100 text-teal-700',
  replied: 'bg-emerald-100 text-emerald-700',
  meeting_booked: 'bg-green-100 text-green-800',
  disqualified: 'bg-red-100 text-red-700',
  // Message statuses
  sent: 'bg-blue-100 text-blue-700',
  delivered: 'bg-teal-100 text-teal-700',
  opened: 'bg-indigo-100 text-indigo-700',
  bounced: 'bg-red-100 text-red-700',
  rejected: 'bg-red-100 text-red-600',
  // Reply classifications
  interested: 'bg-green-100 text-green-700',
  objection: 'bg-orange-100 text-orange-700',
  not_now: 'bg-yellow-100 text-yellow-700',
  unsubscribe: 'bg-red-100 text-red-700',
  out_of_office: 'bg-gray-100 text-gray-600',
  wrong_person: 'bg-pink-100 text-pink-700',
  question: 'bg-blue-100 text-blue-700',
};

export default function StatusBadge({ status }) {
  const color = statusColors[status] || 'bg-gray-100 text-gray-600';
  const label = (status || '').replace(/_/g, ' ');

  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium capitalize ${color}`}>
      {label}
    </span>
  );
}

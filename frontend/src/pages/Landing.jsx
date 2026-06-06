import { Link } from 'react-router-dom';

const features = [
  { title: 'AI Lead Discovery', desc: 'Claude searches the web to find real leads matching your exact ICP criteria.', icon: 'M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z' },
  { title: 'Deep Research & Scoring', desc: 'Every lead is researched and scored 0-100 against your ideal customer profile.', icon: 'M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2' },
  { title: 'Personalized Outreach', desc: 'AI writes unique messages referencing real company news and personal details.', icon: 'M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z' },
  { title: 'Smart Reply Handling', desc: 'Replies are classified and routed automatically. Interested? Book a meeting.', icon: 'M3 10h10a8 8 0 018 8v2M3 10l6 6m-6-6l6-6' },
  { title: 'CRM Auto-Sync', desc: 'Leads and activities sync to HubSpot automatically. No manual data entry.', icon: 'M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15' },
  { title: 'Campaign Analytics', desc: 'Track your funnel from lead discovery to booked meetings with rich dashboards.', icon: 'M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z' },
];

const pricing = [
  { name: 'Free', price: '$0', period: '/mo', features: ['1 campaign', '50 leads/month', 'Email only', 'Basic analytics'], cta: 'Get Started Free', highlight: false },
  { name: 'Starter', price: '$49', period: '/mo', features: ['5 campaigns', '500 leads/month', 'Email + LinkedIn', 'Full analytics', 'Gmail integration'], cta: 'Start Free Trial', highlight: true },
  { name: 'Pro', price: '$149', period: '/mo', features: ['Unlimited campaigns', '2,000 leads/month', 'All channels', 'CRM sync', 'Priority support', 'Team features'], cta: 'Start Free Trial', highlight: false },
];

export default function Landing() {
  return (
    <div className="min-h-screen bg-white">
      {/* Nav */}
      <nav className="flex items-center justify-between px-8 py-4 max-w-7xl mx-auto">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 bg-gradient-to-br from-indigo-500 to-purple-600 rounded-lg flex items-center justify-center">
            <svg className="w-5 h-5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" />
            </svg>
          </div>
          <span className="text-xl font-bold text-gray-900">LeadPilot</span>
        </div>
        <div className="flex items-center gap-4">
          <Link to="/login" className="text-sm font-medium text-gray-600 hover:text-gray-900">Sign In</Link>
          <Link to="/register" className="bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700 transition-colors">Start Free</Link>
        </div>
      </nav>

      {/* Hero */}
      <section className="relative overflow-hidden">
        <div className="absolute inset-0 bg-gradient-to-br from-[#1a1a2e] via-[#16213e] to-[#0f3460]" />
        <div className="absolute inset-0" style={{ background: 'radial-gradient(ellipse at 30% 20%, rgba(99,102,241,0.15) 0%, transparent 60%)' }} />
        <div className="relative max-w-7xl mx-auto px-8 py-24 md:py-32">
          <div className="max-w-3xl">
            <h1 className="text-4xl md:text-6xl font-extrabold text-white leading-tight">
              Your AI Sales Team That <span className="bg-gradient-to-r from-indigo-400 to-purple-400 bg-clip-text text-transparent">Never Sleeps</span>
            </h1>
            <p className="text-lg md:text-xl text-gray-300 mt-6 max-w-2xl leading-relaxed">
              LeadPilot finds your ideal customers, researches them deeply, writes personalized outreach, and books meetings — all on autopilot.
            </p>
            <div className="flex gap-4 mt-8">
              <Link to="/register" className="bg-indigo-500 text-white px-6 py-3 rounded-lg text-sm font-semibold hover:bg-indigo-600 transition-colors shadow-lg shadow-indigo-500/25">
                Start Free &rarr;
              </Link>
              <a href="#how-it-works" className="border border-white/20 text-white px-6 py-3 rounded-lg text-sm font-medium hover:bg-white/10 transition-colors">
                See How It Works
              </a>
            </div>
          </div>
        </div>
      </section>

      {/* How it works */}
      <section id="how-it-works" className="py-20 bg-gray-50">
        <div className="max-w-7xl mx-auto px-8">
          <h2 className="text-3xl font-bold text-center text-gray-900 mb-12">How It Works</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
            {[
              { step: '1', title: 'Describe Your Ideal Customer', desc: 'Write your ICP in plain English. "Founders of SaaS companies with 10-50 employees who recently raised Series A."' },
              { step: '2', title: 'AI Finds & Researches Leads', desc: 'Claude searches the web for matching companies, researches decision-makers, and scores each lead against your criteria.' },
              { step: '3', title: 'Review, Approve, Close Deals', desc: 'Review AI-drafted messages, approve the ones you like, and watch as your pipeline fills with qualified meetings.' },
            ].map(item => (
              <div key={item.step} className="bg-white rounded-xl p-8 shadow-sm border border-gray-100 text-center">
                <div className="w-12 h-12 bg-indigo-100 text-indigo-700 rounded-full flex items-center justify-center text-xl font-bold mx-auto mb-4">
                  {item.step}
                </div>
                <h3 className="text-lg font-semibold text-gray-900 mb-2">{item.title}</h3>
                <p className="text-sm text-gray-600 leading-relaxed">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Features */}
      <section className="py-20">
        <div className="max-w-7xl mx-auto px-8">
          <h2 className="text-3xl font-bold text-center text-gray-900 mb-4">Everything You Need</h2>
          <p className="text-center text-gray-500 mb-12 max-w-xl mx-auto">A complete AI-powered outbound sales system that replaces hours of manual prospecting.</p>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {features.map(f => (
              <div key={f.title} className="bg-white rounded-xl p-6 border border-gray-100 hover:shadow-md transition-shadow">
                <div className="w-10 h-10 bg-indigo-50 rounded-lg flex items-center justify-center mb-4">
                  <svg className="w-5 h-5 text-indigo-600" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d={f.icon} />
                  </svg>
                </div>
                <h3 className="text-base font-semibold text-gray-900 mb-2">{f.title}</h3>
                <p className="text-sm text-gray-600 leading-relaxed">{f.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Pricing */}
      <section className="py-20 bg-gray-50">
        <div className="max-w-7xl mx-auto px-8">
          <h2 className="text-3xl font-bold text-center text-gray-900 mb-12">Simple Pricing</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6 max-w-4xl mx-auto">
            {pricing.map(p => (
              <div key={p.name} className={`bg-white rounded-xl p-6 border ${p.highlight ? 'border-indigo-500 shadow-lg ring-2 ring-indigo-500/20' : 'border-gray-100 shadow-sm'}`}>
                {p.highlight && <span className="text-xs font-semibold text-indigo-600 bg-indigo-50 px-2 py-1 rounded-full">Most Popular</span>}
                <h3 className="text-lg font-semibold text-gray-900 mt-2">{p.name}</h3>
                <div className="mt-3 mb-6">
                  <span className="text-3xl font-bold text-gray-900">{p.price}</span>
                  <span className="text-gray-500 text-sm">{p.period}</span>
                </div>
                <ul className="space-y-3 mb-6">
                  {p.features.map(f => (
                    <li key={f} className="flex items-center gap-2 text-sm text-gray-600">
                      <svg className="w-4 h-4 text-green-500 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                      </svg>
                      {f}
                    </li>
                  ))}
                </ul>
                <Link to="/register" className={`block text-center py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  p.highlight ? 'bg-indigo-600 text-white hover:bg-indigo-700' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
                }`}>
                  {p.cta}
                </Link>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="bg-[#1a1a2e] text-gray-400 py-12">
        <div className="max-w-7xl mx-auto px-8 text-center">
          <div className="flex items-center justify-center gap-2 mb-4">
            <div className="w-6 h-6 bg-gradient-to-br from-indigo-400 to-purple-500 rounded flex items-center justify-center">
              <svg className="w-4 h-4 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" />
              </svg>
            </div>
            <span className="font-semibold text-white">LeadPilot</span>
          </div>
          <p className="text-sm">AI-powered outbound sales, on autopilot.</p>
          <p className="text-xs mt-4 text-gray-500">Built with care and AI</p>
        </div>
      </footer>
    </div>
  );
}

import { useEffect, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { api } from '../api';
import { useToast } from '../context/ToastContext';

export default function OAuthCallback() {
  const { provider } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const toast = useToast();
  const [status, setStatus] = useState('connecting');

  useEffect(() => {
    const code = params.get('code');
    const state = params.get('state');
    const errorParam = params.get('error');

    if (errorParam) {
      setStatus('error');
      toast.error(`Authorization failed: ${errorParam}`);
      return;
    }

    if (!code || !state) {
      setStatus('error');
      toast.error('Missing authorization code');
      return;
    }

    const path = `/settings/${provider}/callback?code=${encodeURIComponent(code)}&state=${encodeURIComponent(state)}`;

    api(path)
      .then(() => {
        setStatus('done');
        toast.success(`${provider} connected`);
        setTimeout(() => navigate('/settings', { replace: true }), 1200);
      })
      .catch((e) => {
        setStatus('error');
        toast.error(e.message || `${provider} connection failed`);
      });
  }, [provider, params, navigate, toast]);

  const providerLabel = provider ? provider.charAt(0).toUpperCase() + provider.slice(1) : '';

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-50">
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-8 max-w-md text-center">
        {status === 'connecting' && (
          <>
            <div className="skeleton w-12 h-12 rounded-full mx-auto mb-4" />
            <p className="text-gray-700">Connecting {providerLabel}…</p>
          </>
        )}
        {status === 'done' && (
          <>
            <div className="w-12 h-12 rounded-full bg-green-100 flex items-center justify-center mx-auto mb-4">
              <svg className="w-6 h-6 text-green-600" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
              </svg>
            </div>
            <p className="text-gray-900 font-medium">{providerLabel} connected!</p>
            <p className="text-sm text-gray-500 mt-1">Redirecting back to settings…</p>
          </>
        )}
        {status === 'error' && (
          <>
            <div className="w-12 h-12 rounded-full bg-red-100 flex items-center justify-center mx-auto mb-4">
              <svg className="w-6 h-6 text-red-600" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            </div>
            <p className="text-gray-900 font-medium">Connection failed</p>
            <button
              onClick={() => navigate('/settings', { replace: true })}
              className="mt-4 bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700"
            >
              Back to Settings
            </button>
          </>
        )}
      </div>
    </div>
  );
}

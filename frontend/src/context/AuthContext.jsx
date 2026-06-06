import { createContext, useContext, useState, useEffect } from 'react';
import { setTokens, clearTokens, setOnAuthError, api } from '../api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [workspace, setWorkspace] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    // Check for stored session
    const stored = sessionStorage.getItem('leadpilot_auth');
    if (stored) {
      try {
        const data = JSON.parse(stored);
        setTokens(data.access_token, data.refresh_token);
        setUser(data.user);
        setWorkspace(data.workspace);
      } catch (e) {
        sessionStorage.removeItem('leadpilot_auth');
      }
    }
    setLoading(false);

    // On an unrecoverable auth error, clear the dead session and bounce to login.
    setOnAuthError(() => {
      logout(true);
    });
  }, []);

  const login = async (email, password) => {
    const data = await api('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
    setTokens(data.tokens.access_token, data.tokens.refresh_token);
    setUser(data.user);
    setWorkspace(data.workspace);
    sessionStorage.setItem('leadpilot_auth', JSON.stringify({
      access_token: data.tokens.access_token,
      refresh_token: data.tokens.refresh_token,
      user: data.user,
      workspace: data.workspace,
    }));
    return data;
  };

  const register = async (email, password, full_name) => {
    const data = await api('/auth/register', {
      method: 'POST',
      body: JSON.stringify({ email, password, full_name }),
    });
    setTokens(data.tokens.access_token, data.tokens.refresh_token);
    setUser(data.user);
    setWorkspace(data.workspace);
    sessionStorage.setItem('leadpilot_auth', JSON.stringify({
      access_token: data.tokens.access_token,
      refresh_token: data.tokens.refresh_token,
      user: data.user,
      workspace: data.workspace,
    }));
    return data;
  };

  const logout = (redirect = false) => {
    clearTokens();
    setUser(null);
    setWorkspace(null);
    sessionStorage.removeItem('leadpilot_auth');
    if (redirect && typeof window !== 'undefined' && window.location.pathname !== '/login') {
      window.location.assign('/login');
    }
  };

  return (
    <AuthContext.Provider value={{ user, workspace, loading, login, register, logout, isAuthenticated: !!user }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}

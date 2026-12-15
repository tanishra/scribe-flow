import { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import axios from 'axios';

export interface IntegrationStatus {
  provider: string;
  connected: boolean;
  masked_hint?: string | null;
  last_updated?: string | null;
}

interface User {
  id: number;
  email?: string;
  full_name?: string;
  gender?: string;
  profession?: string;
  source?: string;
  bio?: string;
  profile_image?: string;
  onboarding_completed: boolean;
  is_admin: boolean;
  credits_left: number;
  is_premium: boolean;
  integrations?: Record<string, IntegrationStatus>;
}

interface AuthContextType {
  user: User | null;
  isLoading: boolean;
  serverIssue: boolean;
  login: () => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | null>(null);

// Centralized API URL logic for the entire app
export const getApiUrl = () => {
    const envUrl = import.meta.env.VITE_API_URL;
    if (envUrl) return envUrl;
    // If no environment variable, use relative paths in production, and localhost in dev
    return import.meta.env.DEV ? 'http://localhost:8000' : '';
};

const API_URL = getApiUrl();

// The browser sends the httpOnly access and refresh cookies; JavaScript never
// sees or stores a token. Remove any token left by older releases.
try {
  localStorage.removeItem('token');
} catch {
  // Storage can be blocked by the browser; cookie auth still works.
}
axios.defaults.withCredentials = true;

const AUTH_EXPIRED_EVENT = 'auth:expired';
const NO_REFRESH_URLS = [
  '/auth/refresh',
  '/auth/logout',
  '/auth/send-otp',
  '/auth/verify-otp',
  '/auth/google-login',
];

let refreshPromise: Promise<void> | null = null;

const refreshSession = (): Promise<void> => {
  if (!refreshPromise) {
    refreshPromise = axios
      .post(`${API_URL}/api/v1/auth/refresh`)
      .then(() => undefined)
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
};

axios.interceptors.response.use(
  (response) => response,
  async (error) => {
    const config = error.config as (typeof error.config & { _retried?: boolean }) | undefined;
    const status = error.response?.status;
    const url = String(config?.url || '');
    const canRefresh = status === 401
      && config
      && !config._retried
      && !NO_REFRESH_URLS.some((path) => url.includes(path));

    if (canRefresh) {
      config._retried = true;
      try {
        await refreshSession();
        return axios(config);
      } catch {
        window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
      }
    }
    return Promise.reject(error);
  }
);

export const AuthProvider = ({ children }: { children: ReactNode }) => {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [serverIssue, setServerIssue] = useState(false);

  const refreshUser = async () => {
    try {
      const res = await axios.get(`${API_URL}/api/v1/auth/me`, { timeout: 8000 });
      setUser(res.data);
      setServerIssue(false);
    } catch (e: any) {
      const status = e?.response?.status;
      if (status && status < 500) {
        // The server answered with an auth decision (401/403): signed out.
        setUser(null);
        setServerIssue(false);
      } else {
        // No response, a timeout, or a 5xx: the service is unreachable.
        setServerIssue(true);
      }
    }
  };

  useEffect(() => {
    refreshUser().finally(() => setIsLoading(false));

    const handleExpired = () => { setUser(null); setServerIssue(false); };
    window.addEventListener(AUTH_EXPIRED_EVENT, handleExpired);
    return () => window.removeEventListener(AUTH_EXPIRED_EVENT, handleExpired);
  }, []);

  const login = async () => {
    await refreshUser();
  };

  const logout = async () => {
    try {
      await axios.post(`${API_URL}/api/v1/auth/logout`);
    } catch {
      // The cookie may already be gone; local state still clears.
    } finally {
      setUser(null);
      setServerIssue(false);
    }
  };

  return (
    <AuthContext.Provider value={{ user, isLoading, serverIssue, login, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};

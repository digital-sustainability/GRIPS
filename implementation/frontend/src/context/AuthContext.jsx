import { useState, useEffect, useRef, useCallback } from 'react';
import config from '../config';
import { AuthContext } from './authContextObject';

// Access token lifetime minus a 30-second safety buffer (15 min = 900s)
const ACCESS_TOKEN_TTL_MS = (900 - 30) * 1000;

function saveTokens(access_token, refresh_token) {
  localStorage.setItem('access_token', access_token);
  localStorage.setItem('access_token_expiry', Date.now() + ACCESS_TOKEN_TTL_MS);
  if (refresh_token) {
    localStorage.setItem('refresh_token', refresh_token);
  }
}

function clearTokens() {
  localStorage.removeItem('access_token');
  localStorage.removeItem('access_token_expiry');
  localStorage.removeItem('refresh_token');
  localStorage.removeItem('user');
  sessionStorage.removeItem('lastAnalysisId');
}

function isAccessTokenExpired() {
  const expiry = localStorage.getItem('access_token_expiry');
  if (!expiry) return true;
  return Date.now() > Number(expiry);
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  // Prevents multiple simultaneous refresh calls
  const refreshPromiseRef = useRef(null);

  // Restore session on mount
  useEffect(() => {
    const accessToken = localStorage.getItem('access_token');
    const userData = localStorage.getItem('user');
    if (accessToken && userData) {
      try {
        setUser(JSON.parse(userData));
      } catch {
        // Corrupted storage — treat as logged out instead of crashing on mount
        clearTokens();
      }
    }
  }, []);

  const login = ({ user: userData, access_token, refresh_token }) => {
    setUser(userData);
    saveTokens(access_token, refresh_token);
    localStorage.setItem('user', JSON.stringify(userData));
  };

  const updateUser = (updates) => {
    const updated = { ...user, ...updates };
    setUser(updated);
    localStorage.setItem('user', JSON.stringify(updated));
  };

  const logout = useCallback(() => {
    setUser(null);
    clearTokens();
  }, []);

  const isAuthenticated = () => {
    return user !== null || localStorage.getItem('access_token') !== null;
  };

  const getAccessToken = () => localStorage.getItem('access_token');

  /**
   * Attempts to get a fresh access token using the stored refresh token.
   * Returns the new access token, or null if refresh fails (session expired).
   */
  const refreshAccessToken = useCallback(async () => {
    // Deduplicate concurrent refresh calls
    if (refreshPromiseRef.current) {
      return refreshPromiseRef.current;
    }

    const refreshToken = localStorage.getItem('refresh_token');
    if (!refreshToken) {
      logout();
      return null;
    }

    refreshPromiseRef.current = (async () => {
      try {
        const response = await fetch(`${config.apiUrl}/api/auth/refresh`, {
          method: 'POST',
          headers: { Authorization: `Bearer ${refreshToken}` },
        });

        if (!response.ok) {
          // Refresh token expired or invalid — force logout
          logout();
          return null;
        }

        const data = await response.json();
        const newAccessToken = data.data.access_token;
        saveTokens(newAccessToken, null); // refresh token stays the same
        return newAccessToken;
      } catch {
        logout();
        return null;
      } finally {
        refreshPromiseRef.current = null;
      }
    })();

    return refreshPromiseRef.current;
  }, [logout]);

  /**
   * Returns a non-expired access token, refreshing proactively if needed.
   * Used by consumers that cannot send headers (e.g. SSE `?token=` query param).
   */
  const getValidAccessToken = useCallback(async () => {
    if (isAccessTokenExpired()) {
      return refreshAccessToken();
    }
    return getAccessToken();
  }, [refreshAccessToken]);

  /**
   * Drop-in replacement for fetch() that:
   *  1. Proactively refreshes the access token if it's about to expire
   *  2. Retries once with a fresh token on a 401 response
   *  3. Logs out if the refresh token is also invalid
   */
  const authFetch = useCallback(async (url, options = {}) => {
    // Proactive refresh before the request
    if (isAccessTokenExpired()) {
      const newToken = await refreshAccessToken();
      if (!newToken) return new Response(null, { status: 401 });
    }

    const makeRequest = (token) =>
      fetch(url, {
        ...options,
        headers: {
          ...options.headers,
          Authorization: `Bearer ${token}`,
        },
      });

    let response = await makeRequest(getAccessToken());

    // Reactive refresh on 401
    if (response.status === 401) {
      const newToken = await refreshAccessToken();
      if (!newToken) return response;
      response = await makeRequest(newToken);
    }

    return response;
  }, [refreshAccessToken]);

  return (
    <AuthContext.Provider value={{ user, login, logout, updateUser, isAuthenticated, getAccessToken, getValidAccessToken, refreshAccessToken, authFetch }}>
      {children}
    </AuthContext.Provider>
  );
}


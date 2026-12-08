import { useState, useEffect } from 'react';
import { Navigate } from 'react-router-dom';
import { Box, CircularProgress } from '@mui/material';
import { useAuth } from '../context/useAuth';

function ProtectedRoute({ children }) {
  const { isAuthenticated, refreshAccessToken } = useAuth();
  const [checking, setChecking] = useState(true);
  const [authed, setAuthed] = useState(false);

  useEffect(() => {
    async function check() {
      if (isAuthenticated()) {
        // We have a token in storage — try a proactive refresh if needed.
        // refreshAccessToken handles the expiry check internally via authFetch.
        const refreshToken = localStorage.getItem('refresh_token');
        const expiry = localStorage.getItem('access_token_expiry');
        const expired = !expiry || Date.now() > Number(expiry);

        if (expired && refreshToken) {
          const newToken = await refreshAccessToken();
          setAuthed(newToken !== null);
        } else {
          setAuthed(true);
        }
      } else {
        setAuthed(false);
      }
      setChecking(false);
    }
    void check();
  }, [isAuthenticated, refreshAccessToken]);

  if (checking) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" minHeight="100vh">
        <CircularProgress />
      </Box>
    );
  }

  if (!authed) return <Navigate to="/login" replace />;
  return children;
}

export default ProtectedRoute;

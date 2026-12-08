import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Box, Stack, Typography, Paper } from '@mui/material';
import ArrowBackIcon from '@mui/icons-material/ArrowBack';
import { useAuth } from '../context/useAuth';
import AppButton from '../components/AppButton';
import LoginForm from '../components/LoginForm';
import TwoFactorCodeForm from '../components/TwoFactorCodeForm';
import config from '../config';

function LoginPage() {
  const navigate = useNavigate();
  const { login, user } = useAuth();
  const [error, setError] = useState('');
  const [challengeToken, setChallengeToken] = useState(null);

  useEffect(() => {
    if (user) navigate('/dashboard', { replace: true });
  }, [user, navigate]);

  const handleLogin = async (credentials) => {
    setError('');
    try {
      const response = await fetch(`${config.apiUrl}/api/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(credentials),
      });
      const data = await response.json();
      if (!response.ok) {
        setError(data.message || 'Login failed. Please try again.');
        return;
      }
      if (data.status === '2fa_required') {
        setChallengeToken(data.data.challenge_token);
        return;
      }
      login(data.data);
      navigate('/dashboard');
    } catch (err) {
      console.error('Login error:', err);
      setError('Unable to connect to the server. Please try again later.');
    }
  };

  const handleVerify2FA = async (code) => {
    setError('');
    try {
      const response = await fetch(`${config.apiUrl}/api/auth/verify-2fa`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ challenge_token: challengeToken, totp_code: code }),
      });
      const data = await response.json();
      if (!response.ok) {
        setError(data.message || 'Invalid code. Please try again.');
        return;
      }
      login(data.data);
      navigate('/dashboard');
    } catch (err) {
      console.error('2FA verify error:', err);
      setError('Unable to connect to the server. Please try again later.');
    }
  };

  return (
    <Box
      sx={{
        minHeight: '100vh',
        bgcolor: 'background.default',
        display: 'flex',
        flexDirection: 'column',
      }}
    >
      {/* Minimal top bar with just a back link */}
      <Box sx={{ px: { xs: 2, md: 3 }, py: 2 }}>
        <AppButton
          variant="text"
          size="small"
          startIcon={<ArrowBackIcon fontSize="small" />}
          onClick={() => navigate('/')}
        >
          Back
        </AppButton>
      </Box>

      {/* Centered card */}
      <Box
        sx={{
          flex: 1,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          px: 2,
          pb: 8,
        }}
      >
        <Stack spacing={3} alignItems="center" sx={{ width: '100%', maxWidth: 380 }}>
          <Stack direction="row" alignItems="center" spacing={1.25}>
            <Box sx={{ width: 28, height: 28, bgcolor: 'primary.main', color: 'primary.contrastText', borderRadius: '4px', display: 'grid', placeItems: 'center', fontSize: 14, fontWeight: 700, letterSpacing: '-0.04em' }}>
              G
            </Box>
            <Typography variant="body1" sx={{ fontWeight: 600, letterSpacing: '-0.01em' }}>GRIPS</Typography>
          </Stack>

          <Paper variant="outlined" sx={{ p: 3, width: '100%' }}>
            {challengeToken ? (
              <TwoFactorCodeForm
                onSubmit={handleVerify2FA}
                onBack={() => { setChallengeToken(null); setError(''); }}
                error={error}
              />
            ) : (
              <LoginForm onSubmit={handleLogin} error={error} />
            )}
          </Paper>

          <Typography variant="caption" sx={{ color: 'text.disabled', textAlign: 'center' }}>
            Need an account? Contact your administrator.
          </Typography>
        </Stack>
      </Box>
    </Box>
  );
}

export default LoginPage;

import { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Typography,
  TextField,
  Stack,
  Alert,
  Divider,
  Box,
  CircularProgress,
  Paper,
} from '@mui/material';
import { useAuth } from '../context/useAuth';
import AppButton from '../components/AppButton';
import config from '../config';
import { tokens } from '../theme';

function SetupTwoFactorPage() {
  const navigate = useNavigate();
  const { user, updateUser, authFetch } = useAuth();
  const [setupData, setSetupData] = useState(null);
  const [code, setCode] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [initializing, setInitializing] = useState(true);
  const setupCalled = useRef(false);

  useEffect(() => {
    if (user?.is_2fa_enabled) navigate('/dashboard', { replace: true });
  }, [user, navigate]);

  useEffect(() => {
    const initSetup = async () => {
      try {
        const response = await authFetch(`${config.apiUrl}/api/auth/2fa/setup`, { method: 'POST' });
        const data = await response.json();
        if (!response.ok) {
          setError(data.message || 'Failed to initialize 2FA setup.');
          return;
        }
        setSetupData(data.data);
      } catch {
        setError('Unable to connect to the server.');
      } finally {
        setInitializing(false);
      }
    };

    if (user && !user.is_2fa_enabled && !setupCalled.current) {
      setupCalled.current = true;
      void initSetup();
    }
  }, [user, authFetch]);

  const handleConfirm = async () => {
    setError('');
    setLoading(true);
    try {
      const response = await authFetch(`${config.apiUrl}/api/auth/2fa/confirm`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ totp_code: code }),
      });
      const data = await response.json();
      if (!response.ok) {
        setError(data.message || 'Invalid code. Please try again.');
        return;
      }
      updateUser({ is_2fa_enabled: true });
      navigate('/dashboard', { replace: true });
    } catch {
      setError('Unable to connect to the server.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <Box sx={{ minHeight: '100vh', bgcolor: 'background.default', display: 'flex', flexDirection: 'column' }}>
      {/* Brand strip */}
      <Box sx={{ px: { xs: 2, md: 3 }, py: 2, borderBottom: 1, borderColor: 'divider', bgcolor: 'background.paper' }}>
        <Stack direction="row" alignItems="center" spacing={1.25}>
          <Box sx={{ width: 22, height: 22, bgcolor: 'primary.main', color: 'primary.contrastText', borderRadius: '4px', display: 'grid', placeItems: 'center', fontSize: 12, fontWeight: 700, letterSpacing: '-0.04em' }}>
            G
          </Box>
          <Typography variant="body1" sx={{ fontWeight: 600 }}>GRIPS</Typography>
        </Stack>
      </Box>

      <Box sx={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', px: 2, py: { xs: 4, md: 6 } }}>
        <Paper variant="outlined" sx={{ width: '100%', maxWidth: 460 }}>
          {/* Card header */}
          <Box sx={{ px: 3, py: 2.5, borderBottom: 1, borderColor: 'divider' }}>
            <Typography variant="overline" sx={{ fontWeight: 600, color: 'text.secondary', mb: 0.75 }}>
              Two-factor authentication
            </Typography>
            <Typography variant="h5" sx={{ fontWeight: 600, letterSpacing: '-0.015em' }}>
              Secure your account
            </Typography>
            <Typography variant="body2" sx={{ color: 'text.secondary', mt: 0.5, lineHeight: 1.5 }}>
              2FA is required. Scan the QR code with an authenticator app
              (e.g. Google Authenticator, 1Password) and enter the
              6-digit code to finish setup.
            </Typography>
          </Box>

          {/* Body */}
          <Box sx={{ p: 3 }}>
            <Stack spacing={2.25}>
              {error && <Alert severity="error">{error}</Alert>}

              {initializing ? (
                <Box display="flex" justifyContent="center" sx={{ py: 6 }}>
                  <CircularProgress size={28} />
                </Box>
              ) : setupData && (
                <>
                  {/* QR + manual key */}
                  <Stack spacing={1.25} alignItems="center">
                    <Box
                      sx={{
                        p: 1.5,
                        border: 1,
                        borderColor: 'divider',
                        borderRadius: 1,
                        bgcolor: 'background.paper',
                        display: 'inline-flex',
                      }}
                    >
                      <Box
                        component="img"
                        src={setupData.qr_code}
                        alt="2FA QR Code"
                        sx={{ width: 180, height: 180, display: 'block' }}
                      />
                    </Box>

                    <Box sx={{ textAlign: 'center', width: '100%' }}>
                      <Typography variant="overline" sx={{ fontWeight: 600, color: 'text.disabled', mb: 0.5 }}>
                        Manual key
                      </Typography>
                      <Box sx={{
                        fontFamily: tokens.fontMono,
                        fontSize: '0.75rem',
                        color: 'text.secondary',
                        bgcolor: 'action.hover',
                        border: 1,
                        borderColor: 'divider',
                        borderRadius: 1,
                        px: 1.25,
                        py: 0.75,
                        wordBreak: 'break-all',
                        textAlign: 'center',
                      }}>
                        {setupData.secret}
                      </Box>
                    </Box>
                  </Stack>

                  <Divider />

                  <TextField
                    label="Authentication code"
                    fullWidth
                    autoFocus
                    size="small"
                    slotProps={{ htmlInput: { maxLength: 6, inputMode: 'numeric', pattern: '[0-9]*', style: { letterSpacing: '0.4em', fontFamily: tokens.fontMono, textAlign: 'center', fontSize: 16 } } }}
                    value={code}
                    onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
                  />

                  <AppButton
                    variant="contained"
                    color="primary"
                    size="large"
                    fullWidth
                    onClick={handleConfirm}
                    disabled={loading || code.length !== 6}
                  >
                    {loading ? 'Verifying…' : 'Enable 2FA & continue'}
                  </AppButton>
                </>
              )}
            </Stack>
          </Box>
        </Paper>
      </Box>
    </Box>
  );
}

export default SetupTwoFactorPage;

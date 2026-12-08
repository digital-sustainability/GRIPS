import { useState } from 'react';
import { TextField, Stack, Typography, Alert, Box } from '@mui/material';
import AppButton from './AppButton';
import { tokens } from '../theme';

function TwoFactorCodeForm({ onSubmit, onBack, error }) {
  const [code, setCode] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!onSubmit) return;
    setLoading(true);
    try { await onSubmit(code); }
    finally { setLoading(false); }
  };

  return (
    <form onSubmit={handleSubmit}>
      <Stack spacing={2.25}>
        <Box>
          <Typography variant="overline" sx={{ fontWeight: 600, color: 'text.secondary', mb: 0.75 }}>
            Two-factor authentication
          </Typography>
          <Typography variant="h4" sx={{ fontWeight: 600, letterSpacing: '-0.02em', mb: 0.5 }}>
            Enter your code
          </Typography>
          <Typography variant="body2" color="text.secondary">
            Open your authenticator app and enter the 6-digit code.
          </Typography>
        </Box>

        {error && <Alert severity="error">{error}</Alert>}

        <TextField
          label="Authentication code"
          fullWidth
          required
          autoFocus
          size="small"
          slotProps={{ htmlInput: { maxLength: 6, inputMode: 'numeric', pattern: '[0-9]*', style: { letterSpacing: '0.4em', fontFamily: tokens.fontMono, textAlign: 'center', fontSize: 16 } } }}
          value={code}
          onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
        />

        <AppButton
          type="submit"
          variant="contained"
          color="primary"
          size="large"
          fullWidth
          disabled={loading || code.length !== 6}
        >
          {loading ? 'Verifying…' : 'Verify'}
        </AppButton>

        <AppButton variant="text" fullWidth onClick={onBack}>
          Back to sign in
        </AppButton>
      </Stack>
    </form>
  );
}

export default TwoFactorCodeForm;

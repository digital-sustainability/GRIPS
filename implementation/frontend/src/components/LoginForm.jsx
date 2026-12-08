import { useState } from 'react';
import { TextField, Stack, Typography, Alert, Box } from '@mui/material';
import AppButton from './AppButton';

function LoginForm({ onSubmit, error }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!onSubmit) return;

    setLoading(true);
    try {
      await onSubmit({ username, password });
    } finally {
      setLoading(false);
    }
  };

  return (
    <form onSubmit={handleSubmit}>
      <Stack spacing={2.25}>
        <Box>
          <Typography variant="h4" sx={{ fontWeight: 600, letterSpacing: '-0.02em', mb: 0.5 }}>
            Sign in
          </Typography>
          <Typography variant="body2" color="text.secondary">
            Enter your credentials to access GRIPS.
          </Typography>
        </Box>

        {error && <Alert severity="error">{error}</Alert>}

        <TextField
          label="Username"
          fullWidth
          required
          autoComplete="username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
        />

        <TextField
          label="Password"
          type="password"
          fullWidth
          required
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />

        <AppButton
          type="submit"
          variant="contained"
          color="primary"
          size="large"
          fullWidth
          disabled={loading}
          sx={{ mt: 0.5 }}
        >
          {loading ? 'Signing in…' : 'Sign in'}
        </AppButton>
      </Stack>
    </form>
  );
}

export default LoginForm;

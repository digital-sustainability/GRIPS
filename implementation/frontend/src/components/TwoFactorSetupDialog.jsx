import { useState } from 'react';
import {
  Dialog,
  DialogContent,
  DialogActions,
  Typography,
  Stack,
  Alert,
  Box,
} from '@mui/material';
import CheckCircleOutlineIcon from '@mui/icons-material/CheckCircleOutline';
import AppButton from './AppButton';

function TwoFactorSetupDialog({ open, onClose }) {
  const [dismissed, setDismissed] = useState(false);

  const handleClose = () => {
    setDismissed(false);
    onClose();
  };

  return (
    <Dialog open={open} onClose={handleClose} maxWidth="xs" fullWidth>
      <DialogContent sx={{ pt: 3, pb: 2 }}>
        <Stack spacing={1.5} alignItems="center" sx={{ textAlign: 'center' }}>
          <Box
            sx={{
              width: 48,
              height: 48,
              borderRadius: '50%',
              bgcolor: 'success.light',
              color: 'success.main',
              display: 'grid',
              placeItems: 'center',
            }}
          >
            <CheckCircleOutlineIcon sx={{ fontSize: 26, color: 'success.main' }} />
          </Box>

          <Box>
            <Typography sx={{ fontSize: 16, fontWeight: 600 }}>
              Two-factor authentication is active
            </Typography>
            <Typography sx={{ fontSize: 12.5, color: 'text.secondary', mt: 0.5 }}>
              Your account is protected with a TOTP authenticator app.
            </Typography>
          </Box>

          {dismissed && (
            <Alert severity="info" sx={{ width: '100%' }}>
              2FA can't be disabled. Contact an admin if you need assistance.
            </Alert>
          )}
        </Stack>
      </DialogContent>
      <DialogActions sx={{ px: 3, pb: 2.5 }}>
        <AppButton variant="outlined" size="small" onClick={() => setDismissed(true)} disabled={dismissed}>
          Disable
        </AppButton>
        <AppButton variant="contained" color="primary" size="small" onClick={handleClose} sx={{ ml: 'auto' }}>
          Close
        </AppButton>
      </DialogActions>
    </Dialog>
  );
}

export default TwoFactorSetupDialog;

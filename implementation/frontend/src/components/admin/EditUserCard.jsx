import {
  Paper,
  Box,
  Typography,
  Stack,
  TextField,
  FormControlLabel,
  Switch,
  Alert,
  IconButton,
} from '@mui/material';
import CloseIcon from '@mui/icons-material/Close';
import AppButton from '../AppButton';

function EditUserCard({
  user,
  form,
  loading,
  error,
  success,
  onFormChange,
  onSubmit,
  onClose,
}) {
  if (!user) return null;

  return (
    <Paper variant="outlined" sx={{ borderColor: 'primary.main' }}>
      <Stack
        direction="row"
        justifyContent="space-between"
        alignItems="center"
        sx={{ px: 2.5, py: 1.5, borderBottom: 1, borderColor: 'divider' }}
      >
        <Box>
          <Typography variant="body2" sx={{ fontWeight: 600 }}>
            Edit user
            <Box component="span" sx={{ ml: 1, color: 'text.secondary', fontWeight: 400, fontFamily: 'JetBrains Mono, ui-monospace, monospace', fontSize: '0.75rem' }}>
              {user.username}
            </Box>
          </Typography>
          <Typography variant="caption" sx={{ color: 'text.secondary', mt: 0.25 }}>
            ID #{user.id} · {user.email}
          </Typography>
        </Box>
        <IconButton size="small" onClick={onClose} title="Close">
          <CloseIcon fontSize="small" />
        </IconButton>
      </Stack>

      <Box sx={{ p: 2.5 }}>
        <form onSubmit={onSubmit}>
          <Stack spacing={1.5}>
            {error && <Alert severity="error">{error}</Alert>}
            {success && <Alert severity="success">{success}</Alert>}

            <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5}>
              <TextField
                label="Username" name="username"
                value={form.username} onChange={onFormChange}
                required fullWidth size="small"
              />
              <TextField
                label="Email" name="email" type="email"
                value={form.email} onChange={onFormChange}
                required fullWidth size="small"
              />
            </Stack>

            <TextField
              label="New password" name="password" type="password"
              value={form.password} onChange={onFormChange}
              fullWidth size="small"
              helperText="Leave blank to keep the existing password."
            />

            <Stack direction="row" spacing={3}>
              <FormControlLabel
                control={<Switch name="is_admin" checked={form.is_admin} onChange={onFormChange} size="small" />}
                label={<Typography variant="body2">Admin</Typography>}
              />
              <FormControlLabel
                control={<Switch name="is_active" checked={form.is_active} onChange={onFormChange} size="small" />}
                label={<Typography variant="body2">Active</Typography>}
              />
            </Stack>

            <Stack direction="row" spacing={1} sx={{ pt: 0.5 }}>
              <AppButton
                type="submit"
                variant="contained"
                color="primary"
                size="small"
                disabled={loading}
              >
                {loading ? 'Saving…' : 'Save changes'}
              </AppButton>
              <AppButton variant="outlined" size="small" onClick={onClose}>
                Cancel
              </AppButton>
            </Stack>
          </Stack>
        </form>
      </Box>
    </Paper>
  );
}

export default EditUserCard;

import {
  Paper,
  Box,
  Typography,
  Stack,
  TextField,
  FormControlLabel,
  Switch,
  Alert,
  Collapse,
  IconButton,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import KeyboardArrowDownIcon from '@mui/icons-material/KeyboardArrowDown';
import AppButton from '../AppButton';

function CreateUserCard({
  form,
  loading,
  error,
  success,
  onFormChange,
  onSubmit,
  expanded,
  onToggle,
}) {
  return (
    <Paper variant="outlined">
      <Stack
        direction="row"
        alignItems="center"
        justifyContent="space-between"
        onClick={onToggle}
        sx={{
          px: 2.5,
          py: 1.5,
          borderBottom: expanded ? 1 : 0,
          borderColor: 'divider',
          cursor: 'pointer',
          userSelect: 'none',
          '&:hover': { bgcolor: 'action.hover' },
        }}
      >
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <AddIcon fontSize="small" sx={{ color: 'primary.main' }} />
          <Typography variant="body2" sx={{ fontWeight: 600 }}>Create user</Typography>
        </Box>
        <IconButton size="small" sx={{ pointerEvents: 'none' }}>
          <KeyboardArrowDownIcon
            fontSize="small"
            sx={{ transition: 'transform 0.18s', transform: expanded ? 'rotate(180deg)' : 'rotate(0deg)' }}
          />
        </IconButton>
      </Stack>

      <Collapse in={expanded} timeout="auto" unmountOnExit>
        <Box sx={{ p: 2.5 }}>
          <form onSubmit={onSubmit}>
            <Stack spacing={1.5}>
              {error && <Alert severity="error">{error}</Alert>}
              {success && <Alert severity="success">{success}</Alert>}

              <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5}>
                <TextField
                  label="Username"
                  name="username"
                  value={form.username}
                  onChange={onFormChange}
                  required
                  fullWidth
                  size="small"
                />
                <TextField
                  label="Email"
                  name="email"
                  type="email"
                  value={form.email}
                  onChange={onFormChange}
                  required
                  fullWidth
                  size="small"
                />
              </Stack>

              <TextField
                label="Password"
                name="password"
                type="password"
                value={form.password}
                onChange={onFormChange}
                required
                fullWidth
                size="small"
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

              <Box sx={{ pt: 0.5 }}>
                <AppButton
                  type="submit"
                  variant="contained"
                  color="primary"
                  size="small"
                  disabled={loading}
                >
                  {loading ? 'Creating…' : 'Create user'}
                </AppButton>
              </Box>
            </Stack>
          </form>
        </Box>
      </Collapse>
    </Paper>
  );
}

export default CreateUserCard;

import { Box, Paper, Typography, Stack } from '@mui/material';

/**
 * WelcomeCard — top-of-dashboard greeting strip. Quieter than before:
 * smaller heading, body sits inline rather than as a card header.
 */
function WelcomeCard({ username }) {
  return (
    <Paper
      variant="outlined"
      sx={{
        px: 2.5,
        py: 2,
        display: 'flex',
        alignItems: { xs: 'flex-start', md: 'center' },
        flexDirection: { xs: 'column', md: 'row' },
        gap: { xs: 1, md: 2 },
      }}
    >
      <Box sx={{ flex: 1 }}>
        <Typography variant="body1" sx={{ fontWeight: 600, letterSpacing: '-0.01em' }}>
          Welcome back, {username || 'there'}.
        </Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mt: 0.25 }}>
          Generate and review sustainable procurement criteria from your reference documents.
        </Typography>
      </Box>
      <Stack direction="row" spacing={2} sx={{ fontSize: '0.75rem', color: 'text.secondary' }}>
        <Stat label="Workspace" value="GRIPS" />
      </Stack>
    </Paper>
  );
}

function Stat({ label, value }) {
  return (
    <Box>
      <Typography sx={{ fontSize: '0.6875rem', color: 'text.disabled', textTransform: 'uppercase', letterSpacing: '0.06em', fontWeight: 600 }}>
        {label}
      </Typography>
      <Typography variant="body2" sx={{ fontWeight: 500, color: 'text.primary' }}>{value}</Typography>
    </Box>
  );
}

export default WelcomeCard;

import { Paper, Typography, Stack, Box, Chip } from '@mui/material';

/**
 * UserInfoCard — compact key/value strip with the user's account details.
 * Same data, denser layout, no shouty UPPERCASE heading.
 */
function UserInfoCard({ user, totalCostUsd }) {
  const rows = [
    { k: 'Username', v: user?.username || '—' },
    { k: 'Email',    v: user?.email || '—' },
    {
      k: 'Role',
      v: user?.is_admin
        ? <Chip label="Administrator" color="primary" size="small" />
        : <Chip label="User" size="small" />,
    },
    {
      k: 'Account',
      v: user?.is_active
        ? <Chip label="Active" color="success" size="small" />
        : <Chip label="Inactive" color="error" size="small" />,
    },
    {
      k: 'Total spend',
      v: typeof totalCostUsd !== 'number'
        ? '—'
        : `$${totalCostUsd.toFixed(4)}`,
    },
  ];

  return (
    <Paper variant="outlined">
      <Box sx={{ px: 2.5, py: 1.5, borderBottom: 1, borderColor: 'divider' }}>
        <Typography variant="body2" sx={{ fontWeight: 600 }}>Account</Typography>
      </Box>
      <Box sx={{ px: 2.5, py: 1.5 }}>
        <Stack divider={<Box sx={{ height: '1px', bgcolor: 'divider' }} />}>
          {rows.map((row, i) => (
            <Stack
              key={row.k}
              direction="row"
              alignItems="center"
              justifyContent="space-between"
              spacing={2}
              sx={{ py: 1, ...(i === 0 && { pt: 0.5 }), ...(i === rows.length - 1 && { pb: 0.5 }) }}
            >
              <Typography variant="body2" sx={{ color: 'text.secondary' }}>{row.k}</Typography>
              <Typography variant="body1" component="div" sx={{ color: 'text.primary' }}>{row.v}</Typography>
            </Stack>
          ))}
        </Stack>
      </Box>
    </Paper>
  );
}

export default UserInfoCard;

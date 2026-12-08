import {
  Paper,
  Box,
  Typography,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Chip,
  Alert,
  CircularProgress,
  IconButton,
  Tooltip,
} from '@mui/material';
import RefreshIcon from '@mui/icons-material/Refresh';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline';

function UserListCard({
  users,
  usersLoading,
  usersError,
  deleteError,
  editingUserId,
  onRefresh,
  onEdit,
  onDelete,
}) {
  return (
    <Paper variant="outlined">
      <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ px: 2.5, py: 1.5, borderBottom: 1, borderColor: 'divider' }}>
        <Box>
          <Typography variant="body2" sx={{ fontWeight: 600 }}>Users</Typography>
          <Typography variant="body2" sx={{ color: 'text.secondary', mt: 0.25 }}>
            {users.length} {users.length === 1 ? 'account' : 'accounts'}
          </Typography>
        </Box>
        <Tooltip title="Refresh">
          <span>
            <IconButton size="small" onClick={onRefresh} disabled={usersLoading}>
              <RefreshIcon fontSize="small" />
            </IconButton>
          </span>
        </Tooltip>
      </Stack>

      {(usersError || deleteError) && (
        <Box sx={{ px: 2.5, pt: 2 }}>
          {usersError && <Alert severity="error" sx={{ mb: 1 }}>{usersError}</Alert>}
          {deleteError && <Alert severity="error">{deleteError}</Alert>}
        </Box>
      )}

      {usersLoading ? (
        <Box display="flex" justifyContent="center" py={4}>
          <CircularProgress size={20} />
        </Box>
      ) : (
        <TableContainer sx={{ border: 'none' }}>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell sx={{ width: 56 }}>ID</TableCell>
                <TableCell>Username</TableCell>
                <TableCell>Email</TableCell>
                <TableCell sx={{ width: 100 }}>Role</TableCell>
                <TableCell sx={{ width: 100 }}>Status</TableCell>
                <TableCell align="right" sx={{ width: 110 }}>Actions</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {users.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={6} align="center" sx={{ py: 4, borderBottom: 0 }}>
                    <Typography variant="body2" color="text.secondary">No users yet.</Typography>
                  </TableCell>
                </TableRow>
              ) : (
                users.map((user) => (
                  <TableRow key={user.id} hover selected={editingUserId === user.id}>
                    <TableCell sx={{ fontFamily: 'JetBrains Mono, ui-monospace, monospace', color: 'text.secondary', fontSize: '0.6875rem' }}>
                      #{user.id}
                    </TableCell>
                    <TableCell sx={{ fontWeight: 500 }}>{user.username}</TableCell>
                    <TableCell sx={{ color: 'text.secondary' }}>{user.email}</TableCell>
                    <TableCell>
                      {user.is_admin
                        ? <Chip label="Admin" color="primary" size="small" />
                        : <Chip label="User" size="small" />}
                    </TableCell>
                    <TableCell>
                      {user.is_active
                        ? <Chip label="Active"   color="success" size="small" />
                        : <Chip label="Inactive" color="error"   size="small" />}
                    </TableCell>
                    <TableCell align="right">
                      <Stack direction="row" spacing={0.25} justifyContent="flex-end">
                        <Tooltip title="Edit">
                          <IconButton size="small" onClick={() => onEdit(user)}>
                            <EditOutlinedIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                        <Tooltip title="Delete">
                          <IconButton size="small" onClick={() => onDelete(user)} sx={{ '&:hover': { color: 'error.main' } }}>
                            <DeleteOutlineIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                      </Stack>
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </TableContainer>
      )}
    </Paper>
  );
}

export default UserListCard;

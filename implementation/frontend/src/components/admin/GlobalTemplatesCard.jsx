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
  Alert,
  CircularProgress,
  IconButton,
  Tooltip,
} from '@mui/material';
import RefreshIcon from '@mui/icons-material/Refresh';
import AddIcon from '@mui/icons-material/Add';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline';
import AppButton from '../AppButton';

function GlobalTemplatesCard({
  templates,
  loading,
  error,
  onRefresh,
  onAddNewTemplate,
  onDelete,
}) {
  return (
    <Paper variant="outlined">
      <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ px: 2.5, py: 1.5, borderBottom: 1, borderColor: 'divider' }}>
        <Box>
          <Typography variant="body2" sx={{ fontWeight: 600 }}>Global prompt templates</Typography>
          <Typography variant="caption" sx={{ color: 'text.secondary', mt: 0.25 }}>
            {templates.length} {templates.length === 1 ? 'template' : 'templates'}
          </Typography>
        </Box>
        <Stack direction="row" spacing={0.5} alignItems="center">
          <Tooltip title="Refresh">
            <span>
              <IconButton size="small" onClick={onRefresh} disabled={loading}>
                <RefreshIcon fontSize="small" />
              </IconButton>
            </span>
          </Tooltip>
          <AppButton
            variant="contained"
            color="primary"
            size="small"
            startIcon={<AddIcon fontSize="small" />}
            onClick={onAddNewTemplate}
            disabled={loading}
          >
            New
          </AppButton>
        </Stack>
      </Stack>

      {error && (
        <Box sx={{ px: 2.5, pt: 2 }}>
          <Alert severity="error">{error}</Alert>
        </Box>
      )}

      {loading ? (
        <Box display="flex" justifyContent="center" py={4}>
          <CircularProgress size={20} />
        </Box>
      ) : (
        <TableContainer sx={{ border: 'none' }}>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell sx={{ width: 56 }}>ID</TableCell>
                <TableCell sx={{ width: 200 }}>Name</TableCell>
                <TableCell>Preview</TableCell>
                <TableCell align="right" sx={{ width: 60 }} />
              </TableRow>
            </TableHead>
            <TableBody>
              {templates.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={4} align="center" sx={{ py: 4, borderBottom: 0 }}>
                    <Typography variant="body2" color="text.secondary">No global templates yet.</Typography>
                  </TableCell>
                </TableRow>
              ) : (
                templates.map((template) => (
                  <TableRow key={template.id} hover>
                    <TableCell sx={{ fontFamily: 'JetBrains Mono, ui-monospace, monospace', color: 'text.secondary', fontSize: '0.6875rem' }}>
                      #{template.id}
                    </TableCell>
                    <TableCell sx={{ fontWeight: 500 }}>{template.name}</TableCell>
                    <TableCell>
                      <Typography variant="body2" color="text.secondary" noWrap sx={{ maxWidth: 500 }}>
                        {template.text?.substring(0, 140)}{template.text?.length > 140 ? '…' : ''}
                      </Typography>
                    </TableCell>
                    <TableCell align="right">
                      <Tooltip title="Delete template">
                        <IconButton
                          size="small"
                          onClick={() => onDelete(template)}
                          sx={{ '&:hover': { color: 'error.main' } }}
                        >
                          <DeleteOutlineIcon fontSize="small" />
                        </IconButton>
                      </Tooltip>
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

export default GlobalTemplatesCard;

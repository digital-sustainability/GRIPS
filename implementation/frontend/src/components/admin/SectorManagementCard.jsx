import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Alert,
  Box,
  CircularProgress,
  Collapse,
  Dialog,
  DialogActions,
  DialogContent,
  DialogContentText,
  DialogTitle,
  Paper,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  Typography,
  IconButton,
  Tooltip,
} from '@mui/material';
import RefreshIcon from '@mui/icons-material/Refresh';
import AddIcon from '@mui/icons-material/Add';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline';
import VisibilityOutlinedIcon from '@mui/icons-material/VisibilityOutlined';
import AppButton from '../AppButton';
import SectorDocumentsDialog from './SectorDocumentsDialog';
import SectorService from '../../services/sectorService';
import { useAuth } from '../../context/useAuth';

function SectorManagementCard() {
  const { authFetch } = useAuth();
  const sectorService = useMemo(() => new SectorService(authFetch), [authFetch]);
  const [sectors, setSectors] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const [addOpen, setAddOpen] = useState(false);
  const [newName, setNewName] = useState('');
  const [addLoading, setAddLoading] = useState(false);
  const [addError, setAddError] = useState(null);

  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleteLoading, setDeleteLoading] = useState(false);
  const [deleteError, setDeleteError] = useState(null);

  const [docsTarget, setDocsTarget] = useState(null);

  const fetchSectors = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await sectorService.fetchSectors();
      setSectors(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [sectorService]);

  useEffect(() => { void fetchSectors(); }, [fetchSectors]);

  const handleAdd = async () => {
    const name = newName.trim();
    if (!name) return;
    setAddLoading(true);
    setAddError(null);
    try {
      const sector = await sectorService.createSector(name);
      setSectors((prev) => [...prev, sector].sort((a, b) => a.name.localeCompare(b.name)));
      setNewName('');
      setAddOpen(false);
    } catch (err) {
      setAddError(err.message);
    } finally {
      setAddLoading(false);
    }
  };

  const handleDeleteConfirm = async () => {
    if (!deleteTarget) return;
    setDeleteLoading(true);
    setDeleteError(null);
    try {
      await sectorService.deleteSector(deleteTarget.id);
      setSectors((prev) => prev.filter((s) => s.id !== deleteTarget.id));
      setDeleteTarget(null);
    } catch (err) {
      setDeleteError(err.message);
    } finally {
      setDeleteLoading(false);
    }
  };

  const handleDocumentsChanged = useCallback(() => fetchSectors(), [fetchSectors]);

  return (
    <Paper variant="outlined">
      <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ px: 2.5, py: 1.5, borderBottom: 1, borderColor: 'divider' }}>
        <Box>
          <Typography variant="body2" sx={{ fontWeight: 600 }}>Sectors & ground-truth documents</Typography>
          <Typography variant="body2" sx={{ color: 'text.secondary', mt: 0.25 }}>
            {sectors.length} {sectors.length === 1 ? 'sector' : 'sectors'}
          </Typography>
        </Box>
        <Stack direction="row" spacing={0.5} alignItems="center">
          <Tooltip title="Refresh">
            <span>
              <IconButton size="small" onClick={fetchSectors} disabled={loading}>
                <RefreshIcon fontSize="small" />
              </IconButton>
            </span>
          </Tooltip>
          <AppButton
            variant="contained"
            color="primary"
            size="small"
            startIcon={<AddIcon fontSize="small" />}
            onClick={() => { setAddOpen((v) => !v); setAddError(null); }}
            disabled={loading}
          >
            Add
          </AppButton>
        </Stack>
      </Stack>

      <Collapse in={addOpen}>
        <Box sx={{ p: 2, bgcolor: 'action.hover', borderBottom: 1, borderColor: 'divider' }}>
          <Typography variant="body2" sx={{ fontWeight: 600, mb: 1 }}>New sector</Typography>
          {addError && <Alert severity="error" sx={{ mb: 1.25 }}>{addError}</Alert>}
          <Stack direction="row" spacing={1} alignItems="center">
            <TextField
              size="small"
              label="Display name"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleAdd()}
              disabled={addLoading}
              sx={{ flex: 1 }}
            />
            <AppButton
              variant="contained"
              color="primary"
              size="small"
              onClick={handleAdd}
              disabled={addLoading || !newName.trim()}
            >
              {addLoading ? <CircularProgress size={14} color="inherit" /> : 'Create'}
            </AppButton>
            <AppButton
              variant="outlined"
              size="small"
              onClick={() => { setAddOpen(false); setNewName(''); setAddError(null); }}
              disabled={addLoading}
            >
              Cancel
            </AppButton>
          </Stack>
        </Box>
      </Collapse>

      {error && <Box sx={{ px: 2.5, pt: 2 }}><Alert severity="error">{error}</Alert></Box>}

      {loading ? (
        <Box display="flex" justifyContent="center" py={4}>
          <CircularProgress size={20} />
        </Box>
      ) : (
        <TableContainer sx={{ border: 'none' }}>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell sx={{ width: 180 }}>ID</TableCell>
                <TableCell>Name</TableCell>
                <TableCell align="right" sx={{ width: 100 }}>Documents</TableCell>
                <TableCell align="right" sx={{ width: 90 }} />
              </TableRow>
            </TableHead>
            <TableBody>
              {sectors.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={4} align="center" sx={{ py: 4, borderBottom: 0 }}>
                    <Typography variant="body2" color="text.secondary">No sectors yet.</Typography>
                  </TableCell>
                </TableRow>
              ) : (
                sectors.map((sector) => (
                  <TableRow key={sector.id} hover>
                    <TableCell sx={{ fontFamily: 'JetBrains Mono, ui-monospace, monospace', color: 'text.secondary', fontSize: '0.6875rem' }}>
                      {sector.id}
                    </TableCell>
                    <TableCell sx={{ fontWeight: 500 }}>{sector.name}</TableCell>
                    <TableCell align="right" sx={{ fontVariantNumeric: 'tabular-nums' }}>{sector.documentCount ?? 0}</TableCell>
                    <TableCell align="right">
                      <Stack direction="row" spacing={0.25} justifyContent="flex-end">
                        <Tooltip title="View documents">
                          <IconButton size="small" onClick={() => setDocsTarget(sector)}>
                            <VisibilityOutlinedIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                        <Tooltip title="Delete sector">
                          <IconButton
                            size="small"
                            onClick={() => { setDeleteTarget(sector); setDeleteError(null); }}
                            sx={{ '&:hover': { color: 'error.main' } }}
                          >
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

      <Dialog open={!!deleteTarget} onClose={() => !deleteLoading && setDeleteTarget(null)}>
        <DialogTitle>Delete sector</DialogTitle>
        <DialogContent dividers>
          {deleteError && <Alert severity="error" sx={{ mb: 2 }}>{deleteError}</Alert>}
          <DialogContentText>
            Delete <strong>{deleteTarget?.name}</strong>?
            {deleteTarget?.documentCount > 0 && (
              <> This permanently removes <strong>{deleteTarget.documentCount}</strong> ground-truth document(s) and all associated chunks from the vector database.</>
            )}
          </DialogContentText>
        </DialogContent>
        <DialogActions sx={{ px: 3, py: 1.5 }}>
          <AppButton variant="outlined" size="small" onClick={() => setDeleteTarget(null)} disabled={deleteLoading}>
            Cancel
          </AppButton>
          <AppButton
            variant="contained"
            color="error"
            size="small"
            onClick={handleDeleteConfirm}
            disabled={deleteLoading}
          >
            {deleteLoading ? <CircularProgress size={14} color="inherit" /> : 'Delete'}
          </AppButton>
        </DialogActions>
      </Dialog>

      <SectorDocumentsDialog
        sector={docsTarget}
        open={!!docsTarget}
        onClose={() => setDocsTarget(null)}
        onDocumentsChanged={handleDocumentsChanged}
      />
    </Paper>
  );
}

export default SectorManagementCard;

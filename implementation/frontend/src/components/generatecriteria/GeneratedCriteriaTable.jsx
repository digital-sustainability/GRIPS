import { useState, useEffect, useMemo } from 'react';
import {
  Card,
  Typography,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Paper,
  Stack,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  TextField,
  CircularProgress,
  Box,
  IconButton,
  Tooltip,
  Chip,
  Snackbar,
  Alert,
} from '@mui/material';
import TableViewIcon from '@mui/icons-material/TableView';
import DataObjectIcon from '@mui/icons-material/DataObject';
import SellOutlinedIcon from '@mui/icons-material/SellOutlined';
import LabelOutlinedIcon from '@mui/icons-material/LabelOutlined';
import OpenInFullIcon from '@mui/icons-material/OpenInFull';
import CloseFullscreenIcon from '@mui/icons-material/CloseFullscreen';
import CheckIcon from '@mui/icons-material/Check';
import CloseIcon from '@mui/icons-material/Close';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';

import config from '../../config';
import GeneratedCriteriaService from '../../services/generatedCriteriaService';
import { useAuth } from '../../context/useAuth';
import AppButton from '../AppButton';
import ChunkPreviewModal from '../ChunkPreviewModal';
import AllChunksPreviewModal from './AllChunksPreviewModal';
import { tokens } from '../../theme';

const CHUNK_REF_RE = /Chunk\s+([a-f0-9]{8,})/gi;

const chunkPillSx = {
  display: 'inline-block',
  background: tokens.accentBg,
  border: '1px solid transparent',
  borderRadius: '4px',
  padding: '1px 6px',
  margin: '0 2px',
  fontSize: '0.7rem',
  color: tokens.accent,
  cursor: 'pointer',
  fontWeight: 500,
  fontFamily: 'JetBrains Mono, ui-monospace, monospace',
  transition: 'background 0.12s, border-color 0.12s',
};

function renderWithChunkLinks(text, onChunkClick) {
  if (!text) return text;
  const parts = [];
  let last = 0;
  let match;
  CHUNK_REF_RE.lastIndex = 0;
  while ((match = CHUNK_REF_RE.exec(text)) !== null) {
    if (match.index > last) parts.push(text.slice(last, match.index));
    const chunkId = match[1];
    parts.push(
      <span
        key={match.index}
        style={chunkPillSx}
        title="Click to preview source"
        onClick={() => onChunkClick(chunkId)}
        onMouseEnter={(e) => { e.currentTarget.style.borderColor = tokens.accent; }}
        onMouseLeave={(e) => { e.currentTarget.style.borderColor = 'transparent'; }}
      >{chunkId.slice(0, 8)}</span>
    );
    last = CHUNK_REF_RE.lastIndex;
  }
  if (last < text.length) parts.push(text.slice(last));
  return parts.length > 1 ? parts : text;
}

// Build the Label Studio local-files path for a PDF chunk.
// Chunk `source` looks like `data/sector_documents/gruenraeume/<hash>_File.pdf`;
// we map it to `documents/SwissSPC/<sector>/<file>` and append the page fragment.
function buildLabelStudioPdfPath(source, pageNumber) {
  if (!source) return null;
  const marker = 'sector_documents/';
  const idx = source.indexOf(marker);
  const rel = idx >= 0 ? source.slice(idx + marker.length) : source.split('/').pop();
  const page = pageNumber !== null && pageNumber !== undefined ? `#page=${pageNumber}` : '';
  return `/data/local-files/?d=documents/SwissSPC/${rel}${page}`;
}

// Render a list of URLs as clickable Label Studio HTML link blocks.
function urlsToHtml(urls) {
  if (!urls.length) return '<span></span>';
  return urls
    .map(
      (u) =>
        `<a href='${u}' target='_blank' rel='noopener' ` +
        `style='display:block;padding:0.6em 1em;margin-bottom:0.5em;` +
        `background:#fff;border:1px solid #ddd;border-radius:6px;` +
        `text-decoration:none;color:#2b6cb0;'>🔗${u.split('/').at(-1)}</a>`
    )
    .join('');
}

const COLUMNS = [
  { key: 'handlungsfeldId',         label: 'HF',       width: 48,  mono: true },
  { key: 'handlungsfeld',           label: 'Handlungsfeld',        width: 140 },
  { key: 'kriteriumId',             label: 'KrID',     width: 56,  mono: true },
  { key: 'kategorieKriterium',      label: 'Kategorie',            width: 160 },
  { key: 'ausschreibungskriterium', label: 'Ausschreibungskriterium', width: 260 },
  { key: 'ambitionsniveauBasis',    label: 'Basis',                width: 180 },
  { key: 'ambitionsniveauGutePraxis', label: 'Gute Praxis',        width: 180 },
  { key: 'ambitionsniveauVorbild',  label: 'Vorbild',              width: 180 },
  { key: 'quelle',                  label: 'Quelle',               width: 140 },
];

function GeneratedCriteriaTable({ expanded, onToggleExpand, refreshKey = 0, analysisId = null, analysisStatus = null }) {
  const { authFetch } = useAuth();
  const generatedCriteriaService = useMemo(() => new GeneratedCriteriaService(authFetch), [authFetch]);
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [editingId, setEditingId] = useState(null);
  const [editData, setEditData] = useState(null);
  const [previewChunkId, setPreviewChunkId] = useState(null);
  const [allChunksRow, setAllChunksRow] = useState(null);
  const [lsLoading, setLsLoading] = useState(false);

  useEffect(() => {
    const load = async () => {
      try {
        setLoading(true);
        setError(null);
        const fetched = await generatedCriteriaService.fetchCriteria(analysisId);
        setRows(fetched);
      } catch (err) {
        console.error('Failed to load generated criteria', err);
        setError(err.message || 'Failed to load criteria');
      } finally {
        setLoading(false);
      }
    };
    void load();
  }, [generatedCriteriaService, refreshKey, analysisId]);

  const handleAccept = async (id) => {
    try {
      const updated = await generatedCriteriaService.updateRow(id, { status: 'accepted' });
      setRows((prev) => prev.map((row) => row.id === id ? updated : row));
    } catch (err) {
      console.error('Failed to accept row', err);
      setActionError(err.message || 'Failed to accept row.');
    }
  };

  const handleDecline = async (id) => {
    try {
      await generatedCriteriaService.updateRow(id, { status: 'declined' });
      setRows((prev) => prev.filter((row) => row.id !== id));
    } catch (err) {
      console.error('Failed to decline row', err);
      setActionError(err.message || 'Failed to decline row.');
    }
  };

  const handleEditOpen  = (row) => { setEditingId(row.id); setEditData({ ...row }); };
  const handleEditClose = () => { setEditingId(null); setEditData(null); };

  const handleEditSave = async () => {
    if (!editingId || !editData) return;
    try {
      const updated = await generatedCriteriaService.updateRow(editingId, {
        handlungsfeldId: editData.handlungsfeldId,
        handlungsfeld: editData.handlungsfeld,
        kriteriumId: editData.kriteriumId,
        kategorieKriterium: editData.kategorieKriterium,
        ausschreibungskriterium: editData.ausschreibungskriterium,
        ambitionsniveauBasis: editData.ambitionsniveauBasis,
        ambitionsniveauGutePraxis: editData.ambitionsniveauGutePraxis,
        ambitionsniveauVorbild: editData.ambitionsniveauVorbild,
        quelle: editData.quelle,
      });
      setRows((prev) => prev.map((row) => row.id === editingId ? updated : row));
      handleEditClose();
    } catch (err) {
      console.error('Failed to save row edits', err);
      setActionError(err.message || 'Failed to save row edits.');
    }
  };

  const fetchCleanRows = async () => {
    try {
      const res = await authFetch(`${config.apiUrl}/api/clean-output`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(rows),
      });
      if (!res.ok) {
        console.warn(`Could not strip chunk refs (clean-output returned ${res.status}), falling back to raw rows`);
        return rows;
      }
      return await res.json();
    } catch (err) {
      console.warn('Could not strip chunk refs, falling back to raw rows:', err);
      return rows;
    }
  };

  const handleDownloadCSV = async () => {
    const cleanedRows = await fetchCleanRows();
    const escape = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const header = COLUMNS.map((c) => escape(c.label)).join(',');
    const body = cleanedRows.map((row) => COLUMNS.map((c) => escape(row[c.key])).join(',')).join('\n');
    const blob = new Blob([`\uFEFF${header}\n${body}`], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'generated-criteria.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDownloadJSON = async () => {
    const cleanedRows = await fetchCleanRows();
    const data = cleanedRows.map((row) => Object.fromEntries(COLUMNS.map((c) => [c.key, row[c.key] ?? null])));
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'generated-criteria.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDownloadLabelStudio = async () => {
    setLsLoading(true);
    try {
      const cleanedRows = await fetchCleanRows();

      // Fetch metadata once per unique chunk id (shared across rows).
      const allIds = [...new Set(cleanedRows.flatMap((row) => row.chunkIds || []))];
      const metaCache = new Map();
      await Promise.all(allIds.map(async (id) => {
        try {
          const res = await authFetch(`${config.apiUrl}/api/chunks/${id}`);
          if (res.ok) metaCache.set(id, await res.json());
          else console.warn(`Chunk metadata fetch for ${id} returned ${res.status}`);
        } catch (err) {
          console.warn(`Could not fetch chunk metadata for ${id}:`, err);
        }
      }));

      const items = cleanedRows.map((row, i) => {
        const pdfs = [];
        const urls = [];
        for (const id of row.chunkIds || []) {
          const meta = metaCache.get(id);
          if (!meta) continue;
          if (meta.source_type === 'web') {
            if (meta.url) urls.push(meta.url);
          } else {
            const path = buildLabelStudioPdfPath(meta.source, meta.page_number);
            if (path) pdfs.push(path);
          }
        }
        return {
          id: i + 1,
          data: {
            Handlungsfeld: row.handlungsfeld ?? '',
            Ausschreibungskriterium: row.ausschreibungskriterium ?? '',
            pdfs: [...new Set(pdfs)],
            urls: [...new Set(urls)],
            urls_html: urlsToHtml([...new Set(urls)]),
          },
        };
      });

      const blob = new Blob([JSON.stringify(items, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'labelstudio-criteria.json';
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error('Failed to build Label Studio export', err);
      setActionError(err.message || 'Failed to build Label Studio export.');
    } finally {
      setLsLoading(false);
    }
  };

  // Export a list of distinct Handlungsfelder in Label Studio task format.
  const handleDownloadLabelStudio2 = async () => {
    const cleanedRows = await fetchCleanRows();
    const seen = new Set();
    const items = [];
    for (const row of cleanedRows) {
      const hf = (row.handlungsfeld ?? '').trim();
      if (!hf || seen.has(hf)) continue;
      seen.add(hf);
      items.push({ data: { Handlungsfeld: hf } });
    }
    const blob = new Blob([JSON.stringify(items, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'labelstudio-handlungsfelder.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  const acceptedCount = rows.filter((r) => r.status === 'accepted').length;
  const pendingCount  = rows.filter((r) => r.status !== 'accepted' && r.status !== 'declined').length;

  const headerSubtitle = (() => {
    if (loading) return 'Loading…';
    if (error) return null;
    if (rows.length === 0) return null;
    return `${rows.length} row${rows.length === 1 ? '' : 's'} · ${acceptedCount} accepted · ${pendingCount} pending`;
  })();

  return (
    <Card variant="outlined" sx={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
      {/* Header */}
      <Stack
        direction="row"
        alignItems="center"
        justifyContent="space-between"
        sx={{ px: 2, py: 1.25, borderBottom: 1, borderColor: 'divider', flexShrink: 0 }}
      >
        <Box>
          <Typography variant="body2" sx={{ fontWeight: 600 }}>Generated criteria</Typography>
          {headerSubtitle && (
            <Typography variant="body2" sx={{ color: 'text.secondary', mt: 0.25 }}>{headerSubtitle}</Typography>
          )}
        </Box>
        <Stack direction="row" alignItems="center" spacing={0.5}>
          <Tooltip title="Download CSV">
            <span>
              <IconButton size="small" onClick={handleDownloadCSV} disabled={rows.length === 0}>
                <TableViewIcon fontSize="small" />
              </IconButton>
            </span>
          </Tooltip>
          <Tooltip title="Download JSON">
            <span>
              <IconButton size="small" onClick={handleDownloadJSON} disabled={rows.length === 0}>
                <DataObjectIcon fontSize="small" />
              </IconButton>
            </span>
          </Tooltip>
          <Tooltip title="Download for Label Studio">
            <span>
              <IconButton
                size="small"
                onClick={handleDownloadLabelStudio}
                disabled={rows.length === 0 || lsLoading}
              >
                {lsLoading ? <CircularProgress size={16} /> : <SellOutlinedIcon fontSize="small" />}
              </IconButton>
            </span>
          </Tooltip>
          <Tooltip title="Download for Label Studio 2 (Handlungsfelder)">
            <span>
              <IconButton
                size="small"
                onClick={handleDownloadLabelStudio2}
                disabled={rows.length === 0}
              >
                <LabelOutlinedIcon fontSize="small" />
              </IconButton>
            </span>
          </Tooltip>
          <Tooltip title={expanded ? 'Collapse' : 'Expand to full width'}>
            <IconButton size="small" onClick={onToggleExpand}>
              {expanded ? <CloseFullscreenIcon fontSize="small" /> : <OpenInFullIcon fontSize="small" />}
            </IconButton>
          </Tooltip>
        </Stack>
      </Stack>

      {/* Body */}
      <TableContainer
        component={Paper}
        elevation={0}
        sx={{
          flex: 1,
          minHeight: 0,
          border: 'none',
          borderRadius: 0,
          overflow: 'auto',
        }}
      >
        <Table
          size="small"
          stickyHeader
          sx={{
            '& .MuiTableCell-root': {
              verticalAlign: 'top',
              borderBottom: 1,
              borderColor: 'divider',
              fontSize: '0.875rem',
            },
            '& .MuiTableCell-stickyHeader': { backgroundColor: 'background.paper' },
          }}
        >
          <TableHead>
            <TableRow>
              {COLUMNS.map((c) => (
                <TableCell key={c.key} sx={{ width: c.width, minWidth: c.width }}>{c.label}</TableCell>
              ))}
              <TableCell sx={{ width: 110, minWidth: 110 }}>Chunks</TableCell>
              <TableCell align="right" sx={{ width: 200, minWidth: 200 }}>Aktion</TableCell>
            </TableRow>
          </TableHead>

          <TableBody>
            {loading && (
              <TableRow>
                <TableCell colSpan={11} align="center" sx={{ py: 4, borderBottom: 0 }}>
                  <Stack direction="row" spacing={1} justifyContent="center" alignItems="center">
                    <CircularProgress size={14} />
                    <Typography variant="body2" color="text.secondary">Loading generated criteria…</Typography>
                  </Stack>
                </TableCell>
              </TableRow>
            )}

            {!loading && error && (
              <TableRow>
                <TableCell colSpan={11} align="center" sx={{ py: 4, borderBottom: 0 }}>
                  <Typography variant="body2" color="error">{error}</Typography>
                </TableCell>
              </TableRow>
            )}

            {!loading && !error && rows.map((row) => {
              const isAccepted = row.status === 'accepted';
              return (
                <TableRow key={row.id} hover>
                  {COLUMNS.map((c) => {
                    const value = row[c.key];
                    const isChunkable = ['ausschreibungskriterium', 'ambitionsniveauBasis', 'ambitionsniveauGutePraxis', 'ambitionsniveauVorbild'].includes(c.key);
                    return (
                      <TableCell
                        key={c.key}
                        sx={{
                          fontFamily: c.mono ? 'JetBrains Mono, ui-monospace, monospace' : undefined,
                          color: c.mono ? 'text.secondary' : 'text.primary',
                          fontSize: c.mono ? '0.75rem' : '0.875rem',
                          py: 1,
                        }}
                      >
                        {isChunkable ? renderWithChunkLinks(value, setPreviewChunkId) : value}
                      </TableCell>
                    );
                  })}
                  <TableCell sx={{ py: 1 }}>
                    {row.chunkIds && row.chunkIds.length > 0 && (
                      <Stack spacing={0.5} alignItems="flex-start">
                        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.25 }}>
                          {row.chunkIds.slice(0, 4).map((id) => (
                            <span
                              key={id}
                              style={chunkPillSx}
                              onClick={() => setPreviewChunkId(id)}
                              title="Preview source chunk"
                              onMouseEnter={(e) => { e.currentTarget.style.borderColor = tokens.accent; }}
                              onMouseLeave={(e) => { e.currentTarget.style.borderColor = 'transparent'; }}
                            >{String(id).slice(0, 8)}</span>
                          ))}
                          {row.chunkIds.length > 4 && (
                            <Chip
                              label={`+${row.chunkIds.length - 4}`}
                              size="small"
                              onClick={() => setAllChunksRow(row)}
                              sx={{ cursor: 'pointer' }}
                            />
                          )}
                        </Box>
                        <AppButton
                          size="small"
                          variant="outlined"
                          sx={{ fontSize: '0.7rem', maxWidth: 110, py: 0.25 }}
                          onClick={() => setAllChunksRow(row)}
                        >
                          View Raw
                        </AppButton>
                      </Stack>
                    )}
                  </TableCell>
                  <TableCell align="right" sx={{ py: 1, whiteSpace: 'nowrap' }}>
                    <Stack direction="row" spacing={0.5} justifyContent="flex-end">
                      <Tooltip title={isAccepted ? 'Accepted' : 'Accept'}>
                        <IconButton
                          size="small"
                          onClick={() => handleAccept(row.id)}
                          sx={{
                            color: isAccepted ? 'success.main' : 'text.secondary',
                            bgcolor: isAccepted ? 'success.50' : 'transparent',
                            '&:hover': { bgcolor: tokens.successBg, color: 'success.main' },
                          }}
                        >
                          <CheckIcon fontSize="small" />
                        </IconButton>
                      </Tooltip>
                      <Tooltip title="Decline">
                        <IconButton
                          size="small"
                          onClick={() => handleDecline(row.id)}
                          sx={{ '&:hover': { bgcolor: tokens.errorBg, color: 'error.main' } }}
                        >
                          <CloseIcon fontSize="small" />
                        </IconButton>
                      </Tooltip>
                      <Tooltip title="Edit">
                        <IconButton size="small" onClick={() => handleEditOpen(row)}>
                          <EditOutlinedIcon fontSize="small" />
                        </IconButton>
                      </Tooltip>
                    </Stack>
                  </TableCell>
                </TableRow>
              );
            })}

            {!loading && !error && rows.length === 0 && (
              <TableRow>
                <TableCell colSpan={11} align="center" sx={{ py: 5, borderBottom: 0 }}>
                  {analysisStatus === 'running' ? (
                    <Stack direction="row" spacing={1} alignItems="center" justifyContent="center">
                      <CircularProgress size={14} />
                      <Typography variant="body2" color="text.secondary">
                        Pipeline running — this can take up to 15 minutes…
                      </Typography>
                    </Stack>
                  ) : analysisStatus === 'failed' ? (
                    <Typography variant="body2" color="error">
                      Pipeline failed. Check backend logs for details.
                    </Typography>
                  ) : (
                    <Stack spacing={0.5} alignItems="center">
                      <Typography variant="body2" color="text.secondary">
                        No criteria yet.
                      </Typography>
                      <Typography variant="caption" color="text.disabled">
                        Generated rows will appear here once the pipeline finishes.
                      </Typography>
                    </Stack>
                  )}
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </TableContainer>

      <ChunkPreviewModal
        open={Boolean(previewChunkId)}
        onClose={() => setPreviewChunkId(null)}
        chunkId={previewChunkId}
        authFetch={authFetch}
      />

      <AllChunksPreviewModal
        open={Boolean(allChunksRow)}
        onClose={() => setAllChunksRow(null)}
        chunkIds={allChunksRow?.chunkIds || []}
        authFetch={authFetch}
      />

      <Dialog open={Boolean(editingId)} onClose={handleEditClose} maxWidth="lg" fullWidth scroll="paper">
        <DialogTitle sx={{ borderBottom: 1, borderColor: 'divider' }}>
          <Typography variant="body1" sx={{ fontWeight: 600 }}>Edit row</Typography>
          {editData && (
            <Typography variant="body2" sx={{ color: 'text.secondary', mt: 0.25, fontFamily: 'JetBrains Mono, ui-monospace, monospace' }}>
              HF {editData.handlungsfeldId} · KrID {editData.kriteriumId}
            </Typography>
          )}
        </DialogTitle>
        <DialogContent dividers sx={{ maxHeight: '70vh' }}>
          {editData && (
            <Stack spacing={1.5} sx={{ mt: 1 }}>
              <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5}>
                <TextField label="Handlungsfeld-ID" value={editData.handlungsfeldId}
                  onChange={(e) => setEditData({ ...editData, handlungsfeldId: e.target.value })}
                  sx={{ width: 160 }} size="small" />
                <TextField label="Handlungsfeld" value={editData.handlungsfeld}
                  onChange={(e) => setEditData({ ...editData, handlungsfeld: e.target.value })}
                  fullWidth size="small" />
              </Stack>
              <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5}>
                <TextField label="Kriterium-ID" value={editData.kriteriumId}
                  onChange={(e) => setEditData({ ...editData, kriteriumId: e.target.value })}
                  sx={{ width: 160 }} size="small" />
                <TextField label="Kategorie Kriterium" value={editData.kategorieKriterium}
                  onChange={(e) => setEditData({ ...editData, kategorieKriterium: e.target.value })}
                  fullWidth size="small" />
              </Stack>
              <TextField label="Ausschreibungskriterium" value={editData.ausschreibungskriterium}
                onChange={(e) => setEditData({ ...editData, ausschreibungskriterium: e.target.value })}
                fullWidth multiline minRows={2} size="small" />
              <TextField label="Ambitionsniveau: Basis" value={editData.ambitionsniveauBasis}
                onChange={(e) => setEditData({ ...editData, ambitionsniveauBasis: e.target.value })}
                multiline fullWidth size="small" />
              <TextField label="Ambitionsniveau: Gute Praxis" value={editData.ambitionsniveauGutePraxis}
                onChange={(e) => setEditData({ ...editData, ambitionsniveauGutePraxis: e.target.value })}
                fullWidth multiline size="small" />
              <TextField label="Ambitionsniveau: Vorbild" value={editData.ambitionsniveauVorbild}
                onChange={(e) => setEditData({ ...editData, ambitionsniveauVorbild: e.target.value })}
                fullWidth multiline size="small" />
              <TextField label="Quelle" value={editData.quelle}
                onChange={(e) => setEditData({ ...editData, quelle: e.target.value })}
                fullWidth size="small" />
            </Stack>
          )}
        </DialogContent>
        <DialogActions sx={{ px: 3, py: 1.5 }}>
          <AppButton variant="outlined" size="small" onClick={handleEditClose}>Cancel</AppButton>
          <AppButton variant="contained" color="primary" size="small" onClick={handleEditSave}>Save</AppButton>
        </DialogActions>
      </Dialog>

      <Snackbar
        open={Boolean(actionError)}
        autoHideDuration={5000}
        onClose={() => setActionError(null)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
      >
        <Alert onClose={() => setActionError(null)} severity="error" variant="filled" sx={{ width: '100%' }}>
          {actionError}
        </Alert>
      </Snackbar>
    </Card>
  );
}

export default GeneratedCriteriaTable;

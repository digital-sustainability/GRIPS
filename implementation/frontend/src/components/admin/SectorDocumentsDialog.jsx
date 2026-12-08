import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Alert,
  Box,
  CircularProgress,
  Dialog,
  DialogContent,
  DialogTitle,
  Divider,
  IconButton,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Typography,
} from '@mui/material';
import CloseIcon from '@mui/icons-material/Close';
import UploadFileIcon from '@mui/icons-material/UploadFile';
import AppButton from '../AppButton';
import SectorService from '../../services/sectorService';
import { useAuth } from '../../context/useAuth';

const MAX_FILE_SIZE_MB = 50;

function formatBytes(bytes) {
  if (!bytes) return '—';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function SectorDocumentsDialog({ sector, open, onClose, onDocumentsChanged }) {
  const { authFetch } = useAuth();
  const sectorService = useMemo(() => new SectorService(authFetch), [authFetch]);
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState(null);
  const [dragOver, setDragOver] = useState(false);
  const fileInputRef = useRef(null);

  const loadDocuments = useCallback(async () => {
    if (!sector) return;
    setLoading(true);
    setError(null);
    try {
      const docs = await sectorService.fetchSectorDocuments(sector.id);
      setDocuments(docs);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [sectorService, sector]);

  useEffect(() => {
    if (open && sector) void loadDocuments();
  }, [open, sector, loadDocuments]);

  const handleFiles = async (files) => {
    const pdfs = Array.from(files).filter((f) => f.name.toLowerCase().endsWith('.pdf'));
    if (pdfs.length === 0) {
      setError('Only PDF files are accepted.');
      return;
    }
    const oversized = pdfs.filter((f) => f.size > MAX_FILE_SIZE_MB * 1024 * 1024);
    if (oversized.length > 0) {
      setError(`File(s) exceed ${MAX_FILE_SIZE_MB} MB limit: ${oversized.map((f) => f.name).join(', ')}`);
      return;
    }

    setUploading(true);
    setError(null);
    try {
      await sectorService.uploadSectorDocuments(sector.id, pdfs);
      if (fileInputRef.current) fileInputRef.current.value = '';
      await loadDocuments();
      onDocumentsChanged?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragOver(false);
    void handleFiles(e.dataTransfer.files);
  };

  const handleDelete = async (doc) => {
    setError(null);
    try {
      await sectorService.deleteSectorDocument(sector.id, doc.id);
      setDocuments((prev) => prev.filter((d) => d.id !== doc.id));
      onDocumentsChanged?.();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <Dialog open={open} onClose={onClose} maxWidth="md" fullWidth>
      <DialogTitle>
        <Stack direction="row" justifyContent="space-between" alignItems="center">
          <Box>
            <Typography variant="h6">Ground Truth Documents</Typography>
            <Typography variant="body2" color="text.secondary">{sector?.name}</Typography>
          </Box>
          <IconButton onClick={onClose} size="small">
            <CloseIcon />
          </IconButton>
        </Stack>
      </DialogTitle>

      <DialogContent>
        {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}

        {/* Drop zone */}
        <Box
          onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={() => setDragOver(false)}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          sx={{
            border: '2px dashed',
            borderColor: dragOver ? 'primary.main' : 'divider',
            borderRadius: 2,
            p: 3,
            mb: 3,
            textAlign: 'center',
            cursor: uploading ? 'not-allowed' : 'pointer',
            bgcolor: dragOver ? 'action.hover' : 'background.paper',
            transition: 'all 0.15s',
          }}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf"
            multiple
            style={{ display: 'none' }}
            onChange={(e) => handleFiles(e.target.files)}
            disabled={uploading}
          />
          {uploading ? (
            <Stack direction="row" justifyContent="center" alignItems="center" spacing={1}>
              <CircularProgress size={20} />
              <Typography variant="body2">Uploading…</Typography>
            </Stack>
          ) : (
            <Stack alignItems="center" spacing={1}>
              <UploadFileIcon color="action" />
              <Typography variant="body2" color="text.secondary">
                Drag & drop PDF files here, or click to select
              </Typography>
              <Typography variant="caption" color="text.disabled">
                Max {MAX_FILE_SIZE_MB} MB per file
              </Typography>
            </Stack>
          )}
        </Box>

        <Divider sx={{ mb: 2 }} />

        {/* Document list */}
        {loading ? (
          <Box display="flex" justifyContent="center" py={3}>
            <CircularProgress />
          </Box>
        ) : (
          <TableContainer>
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell><strong>Filename</strong></TableCell>
                  <TableCell><strong>Size</strong></TableCell>
                  <TableCell><strong>Uploaded</strong></TableCell>
                  <TableCell><strong>Actions</strong></TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {documents.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={4} align="center">
                      <Typography variant="body2" color="text.secondary">
                        No documents uploaded yet.
                      </Typography>
                    </TableCell>
                  </TableRow>
                ) : (
                  documents.map((doc) => (
                    <TableRow key={doc.id} hover>
                      <TableCell>{doc.file_name}</TableCell>
                      <TableCell>{formatBytes(doc.size_bytes)}</TableCell>
                      <TableCell>
                        {doc.uploaded_at ? new Date(doc.uploaded_at).toLocaleDateString() : '—'}
                      </TableCell>
                      <TableCell>
                        <AppButton
                          size="small"
                          variant="outlined"
                          color="error"
                          onClick={() => handleDelete(doc)}
                        >
                          Delete
                        </AppButton>
                      </TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          </TableContainer>
        )}
      </DialogContent>
    </Dialog>
  );
}

export default SectorDocumentsDialog;

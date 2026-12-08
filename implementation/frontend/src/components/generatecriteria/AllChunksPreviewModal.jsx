import { useState, useEffect, useRef } from 'react';
import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Typography,
  Stack,
  TextField,
  CircularProgress,
  Chip,
  Divider,
  InputAdornment,
} from '@mui/material';
import SearchIcon from '@mui/icons-material/Search';
import AppButton from '../AppButton';
import config from '../../config';

function escapeRegex(str) {
  return str.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function highlightText(text, searchTerm) {
  if (!searchTerm) return <span>{text}</span>;
  const escaped = escapeRegex(searchTerm);
  const parts = text.split(new RegExp(`(${escaped})`, 'gi'));
  return (
    <span>
      {parts.map((part, i) =>
        part.toLowerCase() === searchTerm.toLowerCase() ? (
          <mark key={i} style={{ background: '#fff176', padding: '0 1px', borderRadius: 2 }}>
            {part}
          </mark>
        ) : (
          part
        )
      )}
    </span>
  );
}

function AllChunksPreviewModal({ open, onClose, chunkIds, authFetch }) {
  const [chunks, setChunks] = useState([]);
  const [loading, setLoading] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const contentRef = useRef(null);

  useEffect(() => {
    if (!open || !chunkIds?.length) return;

    const fetchAll = async () => {
      setLoading(true);
      setSearchTerm('');
      const results = await Promise.allSettled(
        chunkIds.map((id) =>
          authFetch(`${config.apiUrl}/api/chunks/${id}`)
            .then((res) => res.json())
            .then((json) => {
              const data = json.data || json;
              const text = data.content || data.cleaned_text || '(no text available)';
              const source = data.source || data.filename || null;
              return { id, text, source, error: null };
            })
        )
      );
      setChunks(
        results.map((result, i) =>
          result.status === 'fulfilled'
            ? result.value
            : { id: chunkIds[i], text: null, source: null, error: 'Failed to load chunk.' }
        )
      );
      setLoading(false);
    };

    void fetchAll();
  }, [open, chunkIds, authFetch]);

  useEffect(() => {
    if (!searchTerm || !contentRef.current) return;
    requestAnimationFrame(() => {
      const container = contentRef.current;
      if (!container) return;
      const firstMark = container.querySelector('mark');
      if (firstMark) {
        const containerRect = container.getBoundingClientRect();
        const markRect = firstMark.getBoundingClientRect();
        const offset = markRect.top - containerRect.top + container.scrollTop - container.clientHeight / 2;
        container.scrollTo({ top: offset, behavior: 'smooth' });
      }
    });
  }, [searchTerm, chunks]);

  return (
    <Dialog open={open} onClose={onClose} maxWidth="md" fullWidth scroll="paper"
      TransitionProps={{ onExited: () => { setChunks([]); setSearchTerm(''); } }}
    >
      <DialogTitle>
        <Stack direction="row" alignItems="center" spacing={1}>
          <Typography variant="h6">Chunk Texts</Typography>
          <Chip label={`${chunkIds?.length ?? 0} chunks`} size="small" color="primary" variant="outlined" />
        </Stack>
      </DialogTitle>
      <TextField
        fullWidth
        size="small"
        placeholder="Search in chunk texts..."
        value={searchTerm}
        onChange={(e) => setSearchTerm(e.target.value)}
        sx={{ px: 3, py: 1.5, borderBottom: 1, borderColor: 'divider' }}
        InputProps={{
          startAdornment: (
            <InputAdornment position="start">
              <SearchIcon fontSize="small" />
            </InputAdornment>
          ),
        }}
      />
      <DialogContent sx={{ maxHeight: '70vh', overflowY: 'auto', scrollbarWidth: 'none', '&::-webkit-scrollbar': { display: 'none' } }} ref={contentRef}>
        {loading && (
          <Stack alignItems="center" sx={{ py: 4 }}>
            <CircularProgress size={28} />
          </Stack>
        )}

        {!loading && (
          <Stack spacing={2}>
            {chunks.map((chunk, i) => (
              <Stack key={chunk.id} spacing={0.5}>
                {i > 0 && <Divider />}
                <Stack direction="row" spacing={1} alignItems="center" sx={{ pt: i > 0 ? 1 : 0 }}>
                  <Chip label={chunk.id} size="small" sx={{ fontFamily: 'monospace', fontSize: '0.7rem' }} />
                  {chunk.source && (
                    <Typography variant="caption" color="text.secondary" noWrap sx={{ maxWidth: 300 }}>
                      {chunk.source}
                    </Typography>
                  )}
                </Stack>
                {chunk.error ? (
                  <Typography variant="body2" color="error">{chunk.error}</Typography>
                ) : (
                  <Typography
                    variant="body2"
                    sx={{ whiteSpace: 'pre-wrap', lineHeight: 1.6, color: 'text.primary' }}
                  >
                    {highlightText(chunk.text, searchTerm)}
                  </Typography>
                )}
              </Stack>
            ))}
          </Stack>
        )}
      </DialogContent>
      <DialogActions>
        <AppButton variant="contained" onClick={onClose}>Close</AppButton>
      </DialogActions>
    </Dialog>
  );
}

export default AllChunksPreviewModal;

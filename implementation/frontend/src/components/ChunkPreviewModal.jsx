import { useState, useEffect, useRef, useCallback } from 'react';
import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Typography,
  Stack,
  CircularProgress,
  Chip,
  Link,
  TextField,
  InputAdornment,
  Tabs,
  Tab,
} from '@mui/material';
import PictureAsPdfIcon from '@mui/icons-material/PictureAsPdf';
import OpenInNewIcon from '@mui/icons-material/OpenInNew';
import SearchIcon from '@mui/icons-material/Search';
import { Document, Page, pdfjs } from 'react-pdf';
import 'react-pdf/dist/Page/AnnotationLayer.css';
import 'react-pdf/dist/Page/TextLayer.css';
import AppButton from './AppButton';
import config from '../config';

pdfjs.GlobalWorkerOptions.workerSrc = new URL(
  'pdfjs-dist/build/pdf.worker.min.mjs',
  import.meta.url,
).toString();

function escapeRegex(str) {
  return str.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function highlightText(text, searchTerm) {
  if (!searchTerm || !text) return <span>{text}</span>;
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

function ChunkPreviewModal({ open, onClose, chunkId, authFetch }) {
  const [meta, setMeta] = useState(null);
  const [activeTab, setActiveTab] = useState(0);
  const [metaLoading, setMetaLoading] = useState(false);
  const [metaError, setMetaError] = useState(null);
  const [pdfUrl, setPdfUrl] = useState(null);
  const [imageUrl, setImageUrl] = useState(null);
  const [pageWidth, setPageWidth] = useState(null);
  const [searchTerm, setSearchTerm] = useState('');
  const containerRef = useRef(null);
  const textBodyRef = useRef(null);

  // Web preview state
  const [webPreviewBlobUrl, setWebPreviewBlobUrl] = useState(null);
  const [webPreviewLoading, setWebPreviewLoading] = useState(false);
  const [webPreviewError, setWebPreviewError] = useState(null);
  const [webHighlighted, setWebHighlighted] = useState(true);

  useEffect(() => {
    if (!open || !chunkId) return;

    setMeta(null);
    setMetaError(null);
    setActiveTab(0);
    setSearchTerm('');
    if (pdfUrl) URL.revokeObjectURL(pdfUrl);
    if (imageUrl) URL.revokeObjectURL(imageUrl);
    if (webPreviewBlobUrl) URL.revokeObjectURL(webPreviewBlobUrl);
    setPdfUrl(null);
    setImageUrl(null);
    setWebPreviewBlobUrl(null);
    setWebPreviewLoading(false);
    setWebPreviewError(null);
    setWebHighlighted(true);

    let cancelled = false;

    const load = async () => {
      setMetaLoading(true);
      try {
        const metaResp = await authFetch(`${config.apiUrl}/api/chunks/${chunkId}`);
        if (!metaResp.ok) {
          if (!cancelled) setMetaError(`Metadata fetch failed: HTTP ${metaResp.status}`);
          return;
        }
        const data = await metaResp.json();
        if (!cancelled) setMeta(data);

        if (data.source_type === 'web') return;

        const assetEndpoint = data.is_image_table
          ? `${config.apiUrl}/api/chunks/${chunkId}/image`
          : `${config.apiUrl}/api/chunks/${chunkId}/pdf`;

        const assetResp = await authFetch(assetEndpoint);
        if (assetResp.ok) {
          const blob = await assetResp.blob();
          const url = URL.createObjectURL(blob);
          if (!cancelled) {
            data.is_image_table ? setImageUrl(url) : setPdfUrl(url);
          } else {
            URL.revokeObjectURL(url);
          }
        } else {
          const errText = await assetResp.text().catch(() => '');
          console.warn(`Asset fetch failed (${assetResp.status}):`, errText);
          if (!cancelled) setMetaError(`Could not load ${data.is_image_table ? 'table image' : 'PDF'} (HTTP ${assetResp.status})`);
        }
      } catch (err) {
        if (!cancelled) setMetaError(err.message || 'Failed to load chunk');
      } finally {
        if (!cancelled) setMetaLoading(false);
      }
    };

    void load();
    return () => { cancelled = true; };
  }, [open, chunkId, authFetch]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => () => { if (pdfUrl) URL.revokeObjectURL(pdfUrl); }, [pdfUrl]);
  useEffect(() => () => { if (imageUrl) URL.revokeObjectURL(imageUrl); }, [imageUrl]);
  useEffect(() => () => { if (webPreviewBlobUrl) URL.revokeObjectURL(webPreviewBlobUrl); }, [webPreviewBlobUrl]);

  useEffect(() => {
    if (!searchTerm || !textBodyRef.current) return;
    requestAnimationFrame(() => {
      const container = textBodyRef.current;
      if (!container) return;
      const firstMark = container.querySelector('mark');
      if (firstMark) {
        const containerRect = container.getBoundingClientRect();
        const markRect = firstMark.getBoundingClientRect();
        const offset = markRect.top - containerRect.top + container.scrollTop - container.clientHeight / 2;
        container.scrollTo({ top: offset, behavior: 'smooth' });
      }
    });
  }, [searchTerm]);

  const fetchWebPreview = useCallback(async () => {
    if (webPreviewBlobUrl || webPreviewLoading || !chunkId) return;
    setWebPreviewLoading(true);
    setWebPreviewError(null);
    try {
      const previewResp = await authFetch(`${config.apiUrl}/api/chunks/${chunkId}/web-preview`);
      if (previewResp.ok) {
        const highlighted = previewResp.headers.get('X-Chunk-Highlighted') !== 'false';
        const blob = await previewResp.blob();
        const blobUrl = URL.createObjectURL(blob);
        setWebHighlighted(highlighted);
        setWebPreviewBlobUrl(blobUrl);
      } else {
        setWebPreviewError(`Could not load page preview (HTTP ${previewResp.status})`);
      }
    } catch (err) {
      setWebPreviewError(err.message || 'Could not load page preview');
    } finally {
      setWebPreviewLoading(false);
    }
  }, [chunkId, authFetch, webPreviewBlobUrl, webPreviewLoading]);

  const measureContainer = useCallback((node) => {
    if (node) {
      containerRef.current = node;
      setPageWidth(node.clientWidth - 2);
    }
  }, []);

  const bbox = meta?.metadata?.bbox;
  const pageNumber = meta?.page_number ?? 1;
  const isImageTable = meta?.is_image_table;

  const onPageRenderSuccess = useCallback(() => {
    if (!bbox) return;
    const canvas = containerRef.current?.querySelector('canvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const w = canvas.width;
    const h = canvas.height;
    const x = bbox.x0 * w;
    const y = (1 - bbox.y1) * h;
    const bw = (bbox.x1 - bbox.x0) * w;
    const bh = (bbox.y1 - bbox.y0) * h;
    ctx.save();
    ctx.fillStyle = 'rgba(255, 235, 59, 0.35)';
    ctx.fillRect(x, y, bw, bh);
    ctx.strokeStyle = 'rgba(245, 124, 0, 0.85)';
    ctx.lineWidth = 4;
    ctx.strokeRect(x, y, bw, bh);
    ctx.restore();
  }, [bbox]);

  const sourceFilename = meta?.source ? meta.source.split('/').pop() : null;

  const tabSx = { textTransform: 'none', minHeight: 36, py: 0 };

  const searchBox = (
    <TextField
      size="small"
      fullWidth
      placeholder="Search in text…"
      value={searchTerm}
      onChange={(e) => setSearchTerm(e.target.value)}
      InputProps={{
        startAdornment: (
          <InputAdornment position="start">
            <SearchIcon fontSize="small" />
          </InputAdornment>
        ),
        sx: { background: 'white', fontSize: '0.8rem' },
      }}
    />
  );

  const textBlock = (content, mono = false) => (
    <Typography
      ref={textBodyRef}
      variant="body2"
      component="div"
      sx={{
        background: '#f5f5f5',
        borderRadius: 1,
        border: '1px solid #e0e0e0',
        p: 1.5,
        fontFamily: mono ? 'monospace' : undefined,
        fontSize: '0.875rem',
        whiteSpace: 'pre-wrap',
        maxHeight: 400,
        overflowY: 'auto',
        scrollbarWidth: 'none',
        '&::-webkit-scrollbar': { display: 'none' },
      }}
    >
      {highlightText(content ?? '', searchTerm)}
    </Typography>
  );

  return (
    <Dialog open={open} onClose={onClose} maxWidth="md" fullWidth scroll="paper">
      <DialogTitle>
        <Stack direction="row" alignItems="center" spacing={1} flexWrap="wrap">
          <Typography variant="h6" color="secondary.main">Chunk Preview</Typography>
          {chunkId && (
            <Chip label={chunkId} size="small" sx={{ fontFamily: 'monospace', fontSize: '0.7rem' }} />
          )}
          {meta?.source_type === 'web' && (
            <Chip label="Web" size="small" color="primary" variant="outlined" sx={{ fontSize: '0.7rem' }} />
          )}
        </Stack>
      </DialogTitle>

      <DialogContent
        dividers
        sx={{
          height: '72vh',
          overflowY: 'auto',
          scrollbarWidth: 'none',
          '&::-webkit-scrollbar': { display: 'none' },
          p: 2,
        }}
      >
        {metaLoading && (
          <Stack alignItems="center" justifyContent="center" sx={{ py: 6 }}>
            <CircularProgress size={32} />
            <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>Loading chunk…</Typography>
          </Stack>
        )}

        {metaError && (
          <Typography variant="body2" color="error" sx={{ py: 2 }}>{metaError}</Typography>
        )}

        {/* Web chunk */}
        {meta && !metaLoading && meta.source_type === 'web' && (
          <Stack spacing={2}>
            <Stack spacing={0.5}>
              {meta.title && (
                <Typography variant="subtitle1" fontWeight={600}>{meta.title}</Typography>
              )}
              {meta.url && (
                <Link
                  href={meta.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  variant="body2"
                  sx={{ display: 'flex', alignItems: 'center', gap: 0.5, wordBreak: 'break-all' }}
                >
                  {meta.url}
                  <OpenInNewIcon sx={{ fontSize: '0.9rem', flexShrink: 0 }} />
                </Link>
              )}
            </Stack>

            <Tabs
              value={activeTab}
              onChange={(_, v) => { setActiveTab(v); if (v === 1) void fetchWebPreview(); }}
              sx={{ borderBottom: 1, borderColor: 'divider' }}
            >
              <Tab label="Text" sx={tabSx} />
              <Tab label="Page Preview" sx={tabSx} />
            </Tabs>

            {activeTab === 0 && (
              <Stack spacing={1}>
                {searchBox}
                {textBlock(meta?.content)}
              </Stack>
            )}

            {activeTab === 1 && (
              <Stack spacing={1.5}>
                {webPreviewLoading && (
                  <Stack alignItems="center" sx={{ py: 4 }}>
                    <CircularProgress size={24} />
                    <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                      Loading page preview…
                    </Typography>
                  </Stack>
                )}
                {!webPreviewLoading && (webPreviewError || !webPreviewBlobUrl) && (
                  <Stack spacing={1.5}>
                    <Typography variant="body2" color="text.secondary" sx={{ fontStyle: 'italic' }}>
                      {webPreviewError
                        ? `${webPreviewError} — showing extracted text instead.`
                        : 'Page preview unavailable — showing extracted text instead.'}
                    </Typography>
                    <Stack spacing={1}>
                      {searchBox}
                      {textBlock(meta?.content)}
                    </Stack>
                  </Stack>
                )}
                {!webPreviewLoading && webPreviewBlobUrl && (
                  <Stack spacing={1}>
                    {!webHighlighted && (
                      <Typography variant="caption" sx={{ color: 'warning.dark' }}>
                        The chunk text could not be located on this page — highlight not shown.
                      </Typography>
                    )}
                    <iframe
                      src={webPreviewBlobUrl}
                      sandbox="allow-scripts"
                      style={{ width: '100%', height: '60vh', border: '1px solid #e0e0e0', borderRadius: 4, display: 'block' }}
                      title="Web page preview"
                    />
                  </Stack>
                )}
              </Stack>
            )}
          </Stack>
        )}

        {/* PDF / image chunk */}
        {meta && !metaLoading && meta.source_type !== 'web' && (
          <Stack spacing={2}>
            <Stack direction="row" spacing={1} alignItems="center" justifyContent="space-between">
              <Stack direction="row" spacing={1} flexWrap="wrap" alignItems="center">
                {sourceFilename && (
                  <Chip label={sourceFilename} size="small" variant="outlined" sx={{ fontSize: '0.7rem', maxWidth: 300 }} />
                )}
                {meta.page_number && (
                  <Chip label={`Page ${meta.page_number}`} size="small" variant="outlined" sx={{ fontSize: '0.7rem' }} />
                )}
                {meta.element_type && (
                  <Chip label={meta.element_type} size="small" variant="outlined" sx={{ fontSize: '0.7rem' }} />
                )}
                {meta.section_heading && (
                  <Typography variant="caption" color="text.secondary" sx={{ fontStyle: 'italic' }}>
                    {meta.section_heading}
                  </Typography>
                )}
              </Stack>
              {pdfUrl && (
                <AppButton
                  size="small"
                  color="primary"
                  variant="contained"
                  startIcon={<PictureAsPdfIcon fontSize="small" />}
                  sx={{ width: 'auto', flexShrink: 0, px: 1.5 }}
                  onClick={() => {
                    const a = document.createElement('a');
                    a.href = pdfUrl;
                    a.download = sourceFilename ?? `chunk-${chunkId}.pdf`;
                    a.click();
                  }}
                >
                  Download PDF
                </AppButton>
              )}
            </Stack>

            <Tabs
              value={activeTab}
              onChange={(_, v) => setActiveTab(v)}
              sx={{ borderBottom: 1, borderColor: 'divider' }}
            >
              <Tab label="Source" sx={tabSx} />
              <Tab label="Raw Text" sx={tabSx} />
            </Tabs>

            {activeTab === 0 && (
              <Stack spacing={1}>
                {!bbox && (
                  <Typography variant="caption" color="text.secondary">
                    No bounding box available — showing full page.
                  </Typography>
                )}
                {pdfUrl && (
                  <div ref={measureContainer} style={{ position: 'relative', border: '1px solid #e0e0e0', borderRadius: 4, overflow: 'hidden' }}>
                    {pageWidth && (
                      <Document
                        file={pdfUrl}
                        loading={<Stack alignItems="center" sx={{ py: 4 }}><CircularProgress size={24} /></Stack>}
                        error={<Typography variant="body2" color="error" sx={{ p: 2 }}>Failed to load PDF.</Typography>}
                      >
                        <Page
                          pageNumber={pageNumber}
                          width={pageWidth}
                          onRenderSuccess={onPageRenderSuccess}
                          renderAnnotationLayer
                          renderTextLayer
                        />
                      </Document>
                    )}
                  </div>
                )}
                {isImageTable && imageUrl && (
                  <img
                    src={imageUrl}
                    alt="Table screenshot"
                    style={{ maxWidth: '100%', border: '1px solid #e0e0e0', borderRadius: 4 }}
                  />
                )}
              </Stack>
            )}

            {activeTab === 1 && (
              <Stack spacing={1}>
                {searchBox}
                {textBlock(meta.cleaned_text, true)}
              </Stack>
            )}
          </Stack>
        )}
      </DialogContent>

      <DialogActions>
        <AppButton onClick={onClose} variant="contained">Close</AppButton>
      </DialogActions>
    </Dialog>
  );
}

export default ChunkPreviewModal;

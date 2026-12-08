import { useState, useId } from 'react';
import {
  Card,
  CardContent,
  Collapse,
  Typography,
  Box,
  Stack,
  TextField,
  IconButton,
  Divider,
} from '@mui/material';
import CloudUploadOutlinedIcon from '@mui/icons-material/CloudUploadOutlined';
import AddIcon from '@mui/icons-material/Add';
import CloseIcon from '@mui/icons-material/Close';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import AppButton from '../AppButton';

const MAX_FILE_SIZE = 50 * 1024 * 1024; // 50 MB

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function FileUploader({ urls = [''], onUrlsChange, files = [], onFilesChange, disabled, defaultExpanded = false, flat = false }) {
  const [dragActive, setDragActive] = useState(false);
  const [expanded, setExpanded] = useState(defaultExpanded);
  const fileInputId = useId();

  const addFiles = (incoming) => {
    const valid = Array.from(incoming).filter(
      (f) => f.type === 'application/pdf' && f.size <= MAX_FILE_SIZE
    );
    if (valid.length > 0) onFilesChange?.([...files, ...valid]);
  };

  const handleDrag = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === 'dragenter' || e.type === 'dragover') setDragActive(true);
    else if (e.type === 'dragleave') setDragActive(false);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    addFiles(e.dataTransfer.files);
  };

  const handleFileSelect = (e) => {
    addFiles(e.target.files);
    e.target.value = '';
  };

  const handleRemoveFile = (index) => onFilesChange?.(files.filter((_, i) => i !== index));

  const handleUrlChange = (index, value) => {
    const updated = urls.map((u, i) => (i === index ? value : u));
    onUrlsChange?.(updated);
  };

  const handleAddUrl = () => onUrlsChange?.([...urls, '']);

  const handleRemoveUrl = (index) => {
    const updated = urls.filter((_, i) => i !== index);
    onUrlsChange?.(updated.length > 0 ? updated : ['']);
  };

  const urlCount = urls.filter((u) => u && u.trim()).length;
  const subtitle = !expanded
    ? `${files.length} file${files.length === 1 ? '' : 's'} · ${urlCount} URL${urlCount === 1 ? '' : 's'}`
    : null;

  const innerContent = (
    <>
      {/* Drop zone */}
      <Box
        onDragEnter={disabled ? undefined : handleDrag}
        onDragLeave={disabled ? undefined : handleDrag}
        onDragOver={disabled ? undefined : handleDrag}
        onDrop={disabled ? undefined : handleDrop}
        onClick={disabled ? undefined : () => document.getElementById(fileInputId).click()}
        sx={{
          border: '1px dashed',
          borderColor: dragActive ? 'primary.main' : 'divider',
          borderRadius: 1,
          p: 3,
          textAlign: 'center',
          bgcolor: dragActive ? 'action.selected' : 'transparent',
          cursor: disabled ? 'default' : 'pointer',
          opacity: disabled ? 0.5 : 1,
          transition: 'all 0.15s',
          '&:hover': disabled ? {} : { borderColor: 'primary.main', bgcolor: 'action.hover' },
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          minHeight: 110,
        }}
      >
        <CloudUploadOutlinedIcon sx={{ fontSize: 28, color: 'text.secondary', mb: 0.75 }} />
        <Typography variant="body2" sx={{ color: 'text.primary', fontWeight: 500 }}>
          Drop a PDF here or click to browse
        </Typography>
        <Typography variant="caption" sx={{ color: 'text.secondary', mt: 0.25 }}>
          PDF only · max 50 MB per file
        </Typography>
        <input
          id={fileInputId}
          type="file"
          accept=".pdf"
          multiple
          style={{ display: 'none' }}
          onChange={handleFileSelect}
        />
      </Box>

      {files.length > 0 && (
        <Stack spacing={0.5} sx={{ mt: 1.5 }}>
          {files.map((file, index) => (
            <Stack
              key={index}
              direction="row"
              alignItems="center"
              spacing={1}
              sx={{ px: 1, py: 0.75, border: 1, borderColor: 'divider', borderRadius: 1, fontSize: '0.875rem' }}
            >
              <Box sx={{ flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontSize: '0.875rem' }}>
                {file.name}
              </Box>
              <Box sx={{ fontSize: '0.75rem', color: 'text.secondary', fontFamily: 'JetBrains Mono, ui-monospace, monospace' }}>
                {formatBytes(file.size)}
              </Box>
              <IconButton size="small" onClick={() => handleRemoveFile(index)} disabled={disabled}>
                <CloseIcon fontSize="small" />
              </IconButton>
            </Stack>
          ))}
        </Stack>
      )}

      <Divider sx={{ my: 2 }} />

      <Typography variant="body1" sx={{ fontWeight: 600, mb: 0.5 }}>Reference URLs</Typography>
      <Typography variant="body2" color="text.secondary" sx={{ display: 'block', mb: 1 }}>
        Optional. Add online sources to include.
      </Typography>

      <Stack spacing={0.75}>
        {urls.map((url, index) => (
          <Stack key={index} direction="row" spacing={0.5} alignItems="center">
            <TextField
              fullWidth
              size="small"
              placeholder="https://example.com/document"
              value={url}
              onChange={(e) => handleUrlChange(index, e.target.value)}
              disabled={disabled}
            />
            <IconButton
              size="small"
              onClick={() => handleRemoveUrl(index)}
              disabled={disabled || (urls.length === 1 && url === '')}
              sx={{ color: 'text.secondary', '&:hover': { color: 'error.main' } }}
            >
              <CloseIcon fontSize="small" />
            </IconButton>
          </Stack>
        ))}
        <AppButton
          variant="text"
          size="small"
          startIcon={<AddIcon fontSize="small" />}
          onClick={handleAddUrl}
          disabled={disabled}
          sx={{ alignSelf: 'flex-start' }}
        >
          Add URL
        </AppButton>
      </Stack>
    </>
  );

  if (flat) {
    return innerContent;
  }

  return (
    <Card variant="outlined">
      <Box
        onClick={() => setExpanded((prev) => !prev)}
        sx={{
          px: 2,
          py: 1.25,
          borderBottom: expanded ? 1 : 0,
          borderColor: 'divider',
          cursor: 'pointer',
          userSelect: 'none',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
        }}
      >
        <Box>
          <Typography variant="body2" sx={{ fontWeight: 600 }}>Reference inputs</Typography>
          {subtitle && (
            <Typography variant="body2" sx={{ color: 'text.secondary', mt: 0.25 }}>{subtitle}</Typography>
          )}
        </Box>
        <IconButton size="small" sx={{ pointerEvents: 'none' }}>
          <ExpandMoreIcon
            fontSize="small"
            sx={{ transition: 'transform 0.18s', transform: expanded ? 'rotate(180deg)' : 'rotate(0deg)' }}
          />
        </IconButton>
      </Box>
      <Collapse in={expanded}>
        <CardContent sx={{ p: 2, '&:last-child': { pb: 2 } }} onClick={(e) => e.stopPropagation()}>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
            Add PDFs or URLs to provide as reference for the analysis.
          </Typography>
          {innerContent}
        </CardContent>
      </Collapse>
    </Card>
  );
}

export default FileUploader;

import { useState } from 'react';
import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  TextField,
  Box,
  Typography,
} from '@mui/material';
import AppButton from '../AppButton';

function EditTemplateDialog({ open, template, loading, onClose, onSave, sector, sectors = [] }) {
  const [text, setText] = useState('');

  const seedDraft = () => {
    setText(template?.text ?? '');
  };

  const handleSave = () => onSave(text);

  const sectorName = sectors.find((s) => s.id === sector)?.name ?? '{{SECTOR}}';
  const previewText = text.replaceAll('{{SECTOR}}', sectorName);

  return (
    <Dialog
      open={open}
      onClose={onClose}
      maxWidth="lg"
      fullWidth
      TransitionProps={{ onEnter: seedDraft }}
    >
      <DialogTitle>Edit Prompt Template: {template?.name}</DialogTitle>
      <DialogContent>
        <Box sx={{ display: 'flex', gap: 2, mt: 1 }}>
          <Box sx={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 1 }}>
            <Typography variant="caption" color="text.secondary">Edit</Typography>
            <TextField
              multiline
              rows={16}
              value={text}
              onChange={(e) => setText(e.target.value)}
              fullWidth
              variant="outlined"
              placeholder="Enter your prompt template text here..."
            />
          </Box>
          <Box sx={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 1 }}>
            <Typography variant="caption" color="text.secondary">Preview (sector: {sectorName})</Typography>
            <Box
              sx={{
                p: 2,
                bgcolor: 'grey.50',
                borderRadius: 1,
                border: '1px solid',
                borderColor: 'grey.300',
                height: '100%',
                overflow: 'auto',
                whiteSpace: 'pre-wrap',
                fontFamily: 'monospace',
                fontSize: '1rem',
              }}
            >
              {previewText || <Typography variant="body2" color="text.secondary">No text yet.</Typography>}
            </Box>
          </Box>
        </Box>
      </DialogContent>
      <DialogActions>
        <AppButton variant="text" onClick={onClose} disabled={loading}>Cancel</AppButton>
        <AppButton onClick={handleSave} variant="contained" color="primary" disabled={loading}>
          {loading ? 'Saving...' : 'Save'}
        </AppButton>
      </DialogActions>
    </Dialog>
  );
}

export default EditTemplateDialog;

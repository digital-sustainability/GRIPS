import { useCallback, useState } from 'react';
import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  TextField,
  Stack,
  Alert,
  Checkbox,
  FormControlLabel,
} from '@mui/material';
import AppButton from '../AppButton';

function CreateTemplateDialog({ open, loading, isAdmin, defaultCreateForAll = false, onClose, onConfirm }) {
  const [name, setName] = useState('');
  const [text, setText] = useState('');
  const [createForAll, setCreateForAll] = useState(false);
  const [error, setError] = useState('');

  const resetDraft = useCallback(() => {
    setName('');
    setText('');
    setCreateForAll(defaultCreateForAll);
    setError('');
  }, [defaultCreateForAll]);

  const handleConfirm = () => {
    if (!name.trim() || !text.trim()) {
      setError('Both name and text fields are required');
      return;
    }
    setError('');
    onConfirm({ name, text, createForAll });
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      maxWidth="md"
      fullWidth
      TransitionProps={{ onEnter: resetDraft }}
    >
      <DialogTitle>Create a new Prompt Template</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}

          <TextField
            label="Template Name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            fullWidth
            variant="outlined"
            placeholder="Enter a name for your template..."
            autoFocus
          />

          {isAdmin && (
            <FormControlLabel
              control={
                <Checkbox
                  checked={createForAll}
                  onChange={(e) => setCreateForAll(e.target.checked)}
                />
              }
              label="Create for all users"
            />
          )}

          <TextField
            label="Prompt Text"
            multiline
            rows={12}
            value={text}
            onChange={(e) => setText(e.target.value)}
            fullWidth
            variant="outlined"
            placeholder="Enter your prompt template text here..."
          />
        </Stack>
      </DialogContent>
      <DialogActions>
        <AppButton variant="text" onClick={onClose} disabled={loading}>Cancel</AppButton>
        <AppButton onClick={handleConfirm} variant="contained" color="primary" disabled={loading}>
          {loading ? 'Creating...' : 'Create'}
        </AppButton>
      </DialogActions>
    </Dialog>
  );
}

export default CreateTemplateDialog;

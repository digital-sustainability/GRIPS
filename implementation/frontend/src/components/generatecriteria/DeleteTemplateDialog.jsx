import { useState } from 'react';
import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Stack,
  Typography,
  Checkbox,
  FormControlLabel,
} from '@mui/material';
import AppButton from '../AppButton';

function DeleteTemplateDialog({ open, template, loading, isAdmin, onClose, onConfirm }) {
  const [deleteForAll, setDeleteForAll] = useState(false);

  return (
    <Dialog key={template?.id} open={open} onClose={onClose} maxWidth="sm" fullWidth>
      <DialogTitle>Delete Prompt Template</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          <Typography>
            Are you sure you want to delete "{template?.name}"? This action cannot be undone.
          </Typography>

          {isAdmin && template?.is_default && (
            <FormControlLabel
              control={
                <Checkbox
                  checked={deleteForAll}
                  onChange={(e) => setDeleteForAll(e.target.checked)}
                />
              }
              label="Delete for all users (admin only)"
            />
          )}
        </Stack>
      </DialogContent>
      <DialogActions>
        <AppButton variant="text" onClick={onClose} disabled={loading}>Cancel</AppButton>
        <AppButton onClick={() => onConfirm(deleteForAll)} variant="contained" color="error" disabled={loading}>
          {loading ? 'Deleting...' : 'Delete'}
        </AppButton>
      </DialogActions>
    </Dialog>
  );
}

export default DeleteTemplateDialog;

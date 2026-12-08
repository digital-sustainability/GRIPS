import { Box, Stack, Typography, Chip } from '@mui/material';
import AppButton from '../AppButton';
import { tokens } from '../../theme';
import { useNavigate } from 'react-router-dom';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import ContentCopyOutlinedIcon from '@mui/icons-material/ContentCopyOutlined';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline';
import AssessmentOutlinedIcon from '@mui/icons-material/AssessmentOutlined';

function statusChip(status) {
  switch (status) {
    case 'completed': return <Chip label="Completed" color="success" size="small" />;
    case 'running':   return <Chip label="Running"   color="info"    size="small" />;
    case 'failed':    return <Chip label="Failed"    color="error"   size="small" />;
    case 'cancelled': return <Chip label="Cancelled" color="warning" size="small" />;
    default:          return <Chip label={status || 'unknown'}      size="small" />;
  }
}

/**
 * RecentAnalysisItem — single analysis row in the dashboard's "Recent
 * analyses" list. Renders inside a borderless container — the outer card
 * owns the divider/border styling.
 */
function RecentAnalysisItem({ analysis, onDelete, onEdit, onDuplicate, deletingId, duplicatingId }) {
  const navigate = useNavigate();
  const busy = deletingId === analysis.id || duplicatingId === analysis.id;
  const created = analysis.created_at ? new Date(analysis.created_at) : null;

  return (
    <Stack
      direction="row"
      alignItems="center"
      justifyContent="space-between"
      spacing={2}
      sx={{
        px: 2,
        py: 1.25,
        borderBottom: 1,
        borderColor: 'divider',
        '&:last-child': { borderBottom: 0 },
        '&:hover': { bgcolor: 'action.hover' },
        transition: 'background-color 80ms',
      }}
    >
      <Box sx={{ minWidth: 0, flex: 1 }}>
        <Typography variant="body1" sx={{ fontWeight: 500, color: 'text.primary', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
          {analysis.name || 'Untitled analysis'}
        </Typography>
        <Typography variant="caption" sx={{ color: 'text.secondary', mt: 0.25 }}>
          {created ? created.toLocaleString() : 'No date'}
          {analysis.id != null && (
            <>
              <Box component="span" sx={{ mx: 0.75, color: 'text.disabled' }}>·</Box>
              <Box component="span" sx={{ fontFamily: 'JetBrains Mono, ui-monospace, monospace' }}>
                #{analysis.id}
              </Box>
            </>
          )}
        </Typography>
      </Box>

      <Box sx={{ display: { xs: 'none', sm: 'block' } }}>{statusChip(analysis.status)}</Box>

      <Stack direction="row" spacing={0.5} sx={{ flexShrink: 0 }}>
        <AppButton
          variant="text"
          size="small"
          startIcon={<AssessmentOutlinedIcon fontSize="small" />}
          onClick={() => navigate(`/evaluation?analysisId=${analysis.id}`)}
          disabled={busy}
          sx={{ transition: 'background-color 140ms, color 140ms, transform 140ms', '&:hover': { transform: 'translateY(-1px)' } }}
        >
          Evaluate
        </AppButton>
        <AppButton
          variant="text"
          size="small"
          startIcon={<EditOutlinedIcon fontSize="small" />}
          onClick={() => onEdit(analysis.id)}
          disabled={busy}
          sx={{ transition: 'background-color 140ms, color 140ms, transform 140ms', '&:hover': { transform: 'translateY(-1px)' } }}
        >
          Edit
        </AppButton>
        <AppButton
          variant="text"
          size="small"
          startIcon={<ContentCopyOutlinedIcon fontSize="small" />}
          onClick={() => onDuplicate(analysis.id)}
          disabled={busy}
          sx={{ transition: 'background-color 140ms, color 140ms, transform 140ms', '&:hover': { transform: 'translateY(-1px)' } }}
        >
          {duplicatingId === analysis.id ? 'Duplicating…' : 'Duplicate'}
        </AppButton>
        <AppButton
          variant="text"
          size="small"
          startIcon={<DeleteOutlineIcon fontSize="small" />}
          onClick={() => onDelete(analysis.id)}
          disabled={busy}
          sx={{
            transition: 'background-color 140ms, color 140ms, transform 140ms',
            '&:hover': { bgcolor: tokens.errorBg, color: 'error.main', transform: 'translateY(-1px)' },
          }}
        >
          {deletingId === analysis.id ? 'Deleting…' : 'Delete'}
        </AppButton>
      </Stack>
    </Stack>
  );
}

export default RecentAnalysisItem;

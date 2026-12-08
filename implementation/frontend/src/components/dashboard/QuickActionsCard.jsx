import { Paper, Box, Typography, Stack, Alert, CircularProgress } from '@mui/material';
import AppButton from '../AppButton';
import RecentAnalysisItem from './RecentAnalysisItem';
import AutoAwesomeOutlinedIcon from '@mui/icons-material/AutoAwesomeOutlined';

/**
 * QuickActionsCard — primary CTA + list of recent analyses. Same props as
 * before; visual structure now mirrors the rest of the dashboard.
 */
function QuickActionsCard({
  onGenerateCriteria,
  loadingAnalyses,
  analysisError,
  analyses,
  onDeleteAnalysis,
  onEditAnalysis,
  onDuplicateAnalysis,
  deletingId,
  duplicatingId,
}) {
  const hasItems = !loadingAnalyses && !analysisError && analyses.length > 0;

  return (
    <Paper variant="outlined">
      {/* Header */}
      <Stack
        direction="row"
        alignItems="center"
        justifyContent="space-between"
        sx={{ px: 2.5, py: 1.75, borderBottom: 1, borderColor: 'divider' }}
      >
        <Box>
          <Typography variant="body2" sx={{ fontWeight: 600 }}>Recent analyses</Typography>
          <Typography variant="caption" sx={{ color: 'text.secondary', mt: 0.25 }}>
            {hasItems ? `${analyses.length} ${analyses.length === 1 ? 'analysis' : 'analyses'}` : 'No analyses yet'}
          </Typography>
        </Box>
        <AppButton
          variant="contained"
          color="primary"
          size="small"
          startIcon={<AutoAwesomeOutlinedIcon fontSize="small" />}
          onClick={onGenerateCriteria}
        >
          Generate criteria
        </AppButton>
      </Stack>

      {/* Body */}
      <Box>
        {loadingAnalyses && (
          <Stack direction="row" spacing={1} alignItems="center" justifyContent="center" sx={{ py: 4 }}>
            <CircularProgress size={16} />
            <Typography variant="body2" color="text.secondary">Loading analyses…</Typography>
          </Stack>
        )}

        {!loadingAnalyses && analysisError && (
          <Box sx={{ p: 2.5 }}>
            <Alert severity="error">{analysisError}</Alert>
          </Box>
        )}

        {!loadingAnalyses && !analysisError && analyses.length === 0 && (
          <Stack alignItems="center" sx={{ py: 5, px: 3, textAlign: 'center' }} spacing={1}>
            <Typography variant="body2" sx={{ color: 'text.secondary' }}>
              No analyses yet.
            </Typography>
            <Typography variant="caption" sx={{ color: 'text.disabled' }}>
              Start one and it will show up here.
            </Typography>
            <Box sx={{ pt: 1 }}>
              <AppButton
                variant="outlined"
                color="primary"
                size="small"
                startIcon={<AutoAwesomeOutlinedIcon fontSize="small" />}
                onClick={onGenerateCriteria}
              >
                Generate criteria
              </AppButton>
            </Box>
          </Stack>
        )}

        {hasItems && (
          <Box sx={{ maxHeight: 460, overflowY: 'auto' }}>
            {analyses.map((analysis) => (
              <RecentAnalysisItem
                key={analysis.id}
                analysis={analysis}
                onDelete={onDeleteAnalysis}
                onEdit={onEditAnalysis}
                onDuplicate={onDuplicateAnalysis}
                deletingId={deletingId}
                duplicatingId={duplicatingId}
              />
            ))}
          </Box>
        )}
      </Box>
    </Paper>
  );
}

export default QuickActionsCard;

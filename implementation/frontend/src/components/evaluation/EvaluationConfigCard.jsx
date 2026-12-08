import {
  Card,
  Typography,
  Stack,
  Paper,
  CircularProgress,
  Alert,
  Box,
  Chip,
} from '@mui/material';
import AppButton from '../AppButton';
import SearchableModelSelect from '../SearchableModelSelect';
import PlayArrowIcon from '@mui/icons-material/PlayArrow';
import CheckIcon from '@mui/icons-material/Check';

function EvaluationConfigCard({
  analyses,
  analysesLoading,
  selectedAnalysisId,
  onSelectAnalysis,
  models,
  modelsLoading,
  selectedModel,
  onSelectModel,
  onRun,
  running,
  error,
}) {
  return (
    <Card variant="outlined" sx={{ maxWidth: 560 }}>
      <Box sx={{ px: 2.5, py: 1.75, borderBottom: 1, borderColor: 'divider' }}>
        <Typography variant="body2" sx={{ fontWeight: 600 }}>Evaluation setup</Typography>
        <Typography variant="caption" sx={{ color: 'text.secondary', mt: 0.25 }}>
          Pick a past analysis to score against the reference criteria.
        </Typography>
      </Box>

      <Box sx={{ p: 2.5 }}>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          An LLM judges each generated criterion across four dimensions —
          fachliche Korrektheit & Relevanz, Vollständigkeit,
          Differenzierung der Ambitionsniveaus, and sprachliche/formale
          Qualität. Scores 1–5, higher is better.
        </Typography>

        {analysesLoading ? (
          <Stack alignItems="center" sx={{ py: 4 }}>
            <CircularProgress size={20} />
          </Stack>
        ) : analyses.length === 0 ? (
          <Typography variant="body2" color="text.secondary" sx={{ py: 3, textAlign: 'center' }}>
            No analyses found. Generate one first to evaluate it.
          </Typography>
        ) : (
          <Stack
            spacing={0.75}
            sx={{
              mb: 2.5,
              maxHeight: 320,
              overflowY: 'auto',
              pr: 0.5,
              ...(running && { pointerEvents: 'none', opacity: 0.5 }),
            }}
          >
            {analyses.map((analysis) => {
              const isSelected = selectedAnalysisId === analysis.id;
              return (
                <Paper
                  key={analysis.id}
                  variant="outlined"
                  onClick={() => onSelectAnalysis(analysis.id)}
                  sx={{
                    p: 1.5,
                    cursor: 'pointer',
                    borderColor: isSelected ? 'primary.main' : 'divider',
                    bgcolor: isSelected ? 'action.selected' : 'background.paper',
                    transition: 'all 0.1s',
                    '&:hover': { bgcolor: isSelected ? 'action.selected' : 'action.hover' },
                  }}
                >
                  <Stack direction="row" alignItems="center" justifyContent="space-between" spacing={1}>
                    <Box sx={{ minWidth: 0, flex: 1 }}>
                      <Typography variant="body2" sx={{ fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {analysis.name || 'Untitled analysis'}
                      </Typography>
                      <Typography variant="caption" sx={{ color: 'text.secondary', mt: 0.25 }}>
                        {analysis.status} · {analysis.created_at ? new Date(analysis.created_at).toLocaleString() : 'N/A'}
                      </Typography>
                    </Box>
                    {analysis.has_evaluation && (
                      <Chip
                        icon={<CheckIcon sx={{ fontSize: '11px !important' }} />}
                        label="Evaluated"
                        size="small"
                        color="success"
                        sx={{ flexShrink: 0 }}
                      />
                    )}
                  </Stack>
                </Paper>
              );
            })}
          </Stack>
        )}

        <Stack sx={{ mb: 2 }}>
          <SearchableModelSelect
            label="Model (optional)"
            value={selectedModel}
            onChange={onSelectModel}
            options={models}
            loading={modelsLoading}
            disabled={running}
          />
        </Stack>

        {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}

        <AppButton
          variant="contained"
          color="primary"
          fullWidth
          disabled={!selectedAnalysisId || running}
          onClick={onRun}
          startIcon={running ? <CircularProgress size={14} color="inherit" /> : <PlayArrowIcon fontSize="small" />}
        >
          {running ? 'Running evaluation…' : 'Run evaluation'}
        </AppButton>
      </Box>
    </Card>
  );
}

export default EvaluationConfigCard;

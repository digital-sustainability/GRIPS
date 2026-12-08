import { useState, useEffect, useRef, useCallback, useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Box, Grid, Typography, CircularProgress, Stack, IconButton, Collapse } from '@mui/material';
import DownloadIcon from '@mui/icons-material/Download';
import DataObjectIcon from '@mui/icons-material/DataObject';
import ReplayIcon from '@mui/icons-material/Replay';
import KeyboardArrowDownIcon from '@mui/icons-material/KeyboardArrowDown';
import KeyboardArrowUpIcon from '@mui/icons-material/KeyboardArrowUp';
import Layout from '../components/Layout';
import PageHeader from '../components/PageHeader';
import AppButton from '../components/AppButton';
import EvaluationConfigCard from '../components/evaluation/EvaluationConfigCard';
import EvaluationResultTable from '../components/evaluation/EvaluationResultTable';
import EvaluationCharts from '../components/evaluation/EvaluationCharts';
import { useServices } from '../hooks/useServices';
import SearchableModelSelect from '../components/SearchableModelSelect';
import { useOpenRouterModels } from '../hooks/generatecriteria/useOpenRouterModels';
import { exportEvaluationPdf } from '../utils/exportPdf';
import { tokens } from '../theme';

const EMPTY_METRICS = { chunkStats: null, lengthStats: null, ttrStats: null, jaccardStats: null };
const DIMENSION_KEYS = [
  'fachliche_korrektheit_relevanz',
  'vollstaendigkeit_beschreibung',
  'nachweisbarkeit_ueberpruefbarkeit',
  'sprachliche_formale_qualitaet',
  'faktenbasiertheit',
];
const DIMENSION_SHORT = {
  fachliche_korrektheit_relevanz:    'Fachlichkeit',
  vollstaendigkeit_beschreibung:     'Vollständigkeit',
  nachweisbarkeit_ueberpruefbarkeit: 'Nachweisbarkeit',
  sprachliche_formale_qualitaet:     'Sprache & Form',
  faktenbasiertheit:                 'Faktenbasis',
};

const SCORE_FG = {
  1: '#8B2315',
  2: '#8B4510',
  3: '#7A5A10',
  4: '#3D6B35',
  5: '#2D5540',
};

function scoreColor(score) {
  if (score == null) return tokens.textSecondary;
  const idx = Math.min(5, Math.max(1, Math.round(score)));
  return SCORE_FG[idx] ?? tokens.textSecondary;
}

// Small stat tile used in the top strip when results are loaded.
function StatTile({ label, value, suffix, color }) {
  return (
    <Box sx={{ border: 1, borderColor: 'divider', borderRadius: 1, bgcolor: 'background.paper', px: 1.5, py: 1.25 }}>
      <Typography sx={{ fontSize: '0.6875rem', fontWeight: 600, color: 'text.secondary', letterSpacing: '0.06em', textTransform: 'uppercase' }}>
        {label}
      </Typography>
      <Box sx={{ display: 'flex', alignItems: 'baseline', gap: 0.5, mt: 0.5 }}>
        <Typography sx={{ fontSize: 20, fontWeight: 600, letterSpacing: '-0.02em', lineHeight: 1.1, color: color || 'text.primary', fontVariantNumeric: 'tabular-nums' }}>
          {value}
        </Typography>
        {suffix && (
          <Typography variant="caption" sx={{ color: 'text.disabled' }}>{suffix}</Typography>
        )}
      </Box>
    </Box>
  );
}

const DIVERSITY_CAP = 180;

function TableSimilarityCard({ data, expandAll = false }) {
  const [open, setOpen] = useState(false);
  const [prevExpandAll, setPrevExpandAll] = useState(expandAll);
  if (prevExpandAll !== expandAll) {
    setPrevExpandAll(expandAll);
    setOpen(expandAll);
  }

  if (!data) {
    return (
      <Box sx={{ border: 1, borderColor: 'divider', borderRadius: 1, bgcolor: 'background.paper', px: 2, py: 1.5 }}>
        <Typography sx={{ fontSize: '0.6875rem', fontWeight: 600, color: 'text.secondary', letterSpacing: '0.06em', textTransform: 'uppercase' }}>
          Diversity
        </Typography>
        <Typography variant="body2" sx={{ color: 'text.disabled', mt: 0.5 }}>
          No diversity scoring available. Rerun the evaluation.
        </Typography>
      </Box>
    );
  }
  const score = data.diversitaetsscore;
  const color = scoreColor(score);
  const begruendung = data.begruendung ?? '';
  const needsCap = begruendung.length > DIVERSITY_CAP;
  return (
    <Box sx={{ border: 1, borderColor: 'divider', borderRadius: 1, bgcolor: 'background.paper', px: 2, py: 1.5 }}>
      <Box sx={{ display: 'flex', alignItems: 'baseline', gap: 1.5 }}>
        <Typography sx={{ fontSize: '0.6875rem', fontWeight: 600, color: 'text.secondary', letterSpacing: '0.06em', textTransform: 'uppercase' }}>
          Diversity
        </Typography>
        <Box sx={{ display: 'flex', alignItems: 'baseline', gap: 0.5 }}>
          <Typography sx={{ fontSize: 22, fontWeight: 700, lineHeight: 1, color, fontVariantNumeric: 'tabular-nums' }}>
            {score ?? '—'}
          </Typography>
          <Typography variant="caption" sx={{ color: 'text.disabled' }}>/ 5</Typography>
        </Box>
        {needsCap && (
          <IconButton
            size="small"
            onClick={() => setOpen((v) => !v)}
            sx={{ ml: 'auto', alignSelf: 'center' }}
            aria-label={open ? 'Collapse rationale' : 'Expand rationale'}
          >
            {open ? <KeyboardArrowUpIcon fontSize="small" /> : <KeyboardArrowDownIcon fontSize="small" />}
          </IconButton>
        )}
      </Box>
      {begruendung && (
        needsCap ? (
          <>
            {!open && (
              <Typography variant="body2" sx={{ color: 'text.secondary', mt: 0.75, lineHeight: 1.5 }}>
                {`${begruendung.slice(0, DIVERSITY_CAP)}…`}
              </Typography>
            )}
            <Collapse in={open} timeout="auto" unmountOnExit>
              <Typography variant="body2" sx={{ color: 'text.secondary', mt: 0.75, lineHeight: 1.5 }}>
                {begruendung}
              </Typography>
            </Collapse>
          </>
        ) : (
          <Typography variant="body2" sx={{ color: 'text.secondary', mt: 0.75, lineHeight: 1.5 }}>
            {begruendung}
          </Typography>
        )
      )}
    </Box>
  );
}

function Evaluation() {
  const { analysis: analysisService, evaluation: evaluationService } = useServices();
  const [searchParams] = useSearchParams();

  const [analyses, setAnalyses] = useState([]);
  const [analysesLoading, setAnalysesLoading] = useState(true);

  const [selectedAnalysisId, setSelectedAnalysisId] = useState(
    searchParams.get('analysisId') ? Number(searchParams.get('analysisId')) : null
  );
  const [selectedModel, setSelectedModel] = useState('');

  const [running, setRunning] = useState(false);
  const [error, setError] = useState(null);
  const [results, setResults] = useState(null);
  const [tableSimilarity, setTableSimilarity] = useState(null);
  const [metrics, setMetrics] = useState(EMPTY_METRICS);
  const [tokenUsage, setTokenUsage] = useState(null);
  const [cardCollapsed, setCardCollapsed] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [resultsLoading, setResultsLoading] = useState(false);

  const chartsRef = useRef(null);
  const tableRef = useRef(null);

  const { models, loading: modelsLoading } = useOpenRouterModels();

  // History push so back returns to selection view
  useEffect(() => {
    if (!cardCollapsed) return;
    window.history.pushState({ evaluationResults: true }, '');
    const handlePop = () => {
      setCardCollapsed(false);
      setResults(null);
      setMetrics(EMPTY_METRICS);
      setSelectedAnalysisId(null);
    };
    window.addEventListener('popstate', handlePop);
    return () => window.removeEventListener('popstate', handlePop);
  }, [cardCollapsed]);

  useEffect(() => {
    let active = true;
    setAnalysesLoading(true);
    analysisService.fetchAnalyses()
      .then((data) => { if (active) setAnalyses(data); })
      .catch(() => { if (active) setAnalyses([]); })
      .finally(() => { if (active) setAnalysesLoading(false); });
    return () => { active = false; };
  }, [analysisService]);

  useEffect(() => {
    if (!selectedAnalysisId) return;
    let active = true;
    setResultsLoading(true);
    setResults(null);
    setTableSimilarity(null);
    setMetrics(EMPTY_METRICS);
    setTokenUsage(null);
    setCardCollapsed(false);
    evaluationService.fetchLatestEvaluation(selectedAnalysisId)
      .then((run) => {
        if (!active) return;
        const validResults = run?.result?.filter(Boolean);
        if (validResults?.length) {
          setResults(validResults);
          setTableSimilarity(run.tableSimilarity ?? null);
          setMetrics({
            chunkStats:   run.chunkStats   ?? null,
            lengthStats:  run.lengthStats  ?? null,
            ttrStats:     run.ttrStats     ?? null,
            jaccardStats: run.jaccardStats ?? null,
          });
          setTokenUsage(run.tokenUsage ?? null);
          setCardCollapsed(true);
          if (run.model) setSelectedModel(run.model);
        }
      })
      .catch(() => {})
      .finally(() => { if (active) setResultsLoading(false); });
    return () => { active = false; };
  }, [selectedAnalysisId, evaluationService]);

  const handleRun = async () => {
    if (!selectedAnalysisId) return;
    setRunning(true);
    setError(null);
    try {
      const { results: data, tableSimilarity: ts, chunkStats, lengthStats, ttrStats, jaccardStats, tokenUsage: tu } =
        await evaluationService.runEvaluation(selectedAnalysisId, selectedModel || null);
      setResults(data);
      setTableSimilarity(ts ?? null);
      setMetrics({ chunkStats, lengthStats, ttrStats, jaccardStats });
      setTokenUsage(tu ?? null);
      setCardCollapsed(true);
    } catch (err) {
      setError(err.message || 'Evaluation failed');
    } finally {
      setRunning(false);
    }
  };

  const handleExportPdf = useCallback(async () => {
    setExporting(true);
    await new Promise((resolve) => setTimeout(resolve, 350));
    try {
      await exportEvaluationPdf({ chartsRef: chartsRef.current, tableRef: tableRef.current });
    } finally {
      setExporting(false);
    }
  }, []);

  const handleExportJson = useCallback(() => {
    const allScores = results.flatMap((r) =>
      DIMENSION_KEYS.map((k) => r.bewertungen?.[k]?.score).filter((s) => s != null)
    );
    const overallMeanScore = allScores.length
      ? parseFloat((allScores.reduce((a, b) => a + b, 0) / allScores.length).toFixed(2))
      : null;

    const knownFields = new Set(['handlungsfeld_id', 'kriterium_id', 'bewertungen', 'verbesserungsvorschlag']);

    const evaluationResults = results.map((row) => {
      const scores = DIMENSION_KEYS.map((k) => row.bewertungen?.[k]?.score).filter((s) => s != null);
      const averageScore = scores.length
        ? parseFloat((scores.reduce((a, b) => a + b, 0) / scores.length).toFixed(2))
        : null;
      const text = Object.fromEntries(Object.entries(row).filter(([k]) => !knownFields.has(k)));
      return {
        handlungsfeldId: row.handlungsfeld_id,
        kriteriumId: row.kriterium_id,
        averageScore,
        dimensions: Object.fromEntries(DIMENSION_KEYS.map((k) => [k, row.bewertungen?.[k] ?? null])),
        verbesserungsvorschlag: row.verbesserungsvorschlag ?? null,
        ...(Object.keys(text).length ? { text } : {}),
      };
    });

    const payload = {
      exportedAt: new Date().toISOString(),
      analysisId: selectedAnalysisId,
      model: selectedModel || null,
      totalCriteria: results.length,
      overallMeanScore,
      tableSimilarity: tableSimilarity ?? null,
      tokenUsage: tokenUsage ?? null,
      evaluationResults,
      metrics: {
        chunkStats: metrics.chunkStats,
        lengthStats: metrics.lengthStats,
        ttrStats: metrics.ttrStats,
        jaccardStats: metrics.jaccardStats,
      },
    };

    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `evaluation-${selectedAnalysisId ?? 'export'}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }, [results, metrics, tokenUsage, tableSimilarity, selectedAnalysisId, selectedModel]);

  // Derive top-strip stats from current results
  const stats = useMemo(() => {
    if (!results?.length) return null;
    const overallAll = results.flatMap((r) =>
      DIMENSION_KEYS.map((k) => r.bewertungen?.[k]?.score).filter((s) => s != null)
    );
    const overall = overallAll.length
      ? parseFloat((overallAll.reduce((a, b) => a + b, 0) / overallAll.length).toFixed(2))
      : null;
    const perDim = DIMENSION_KEYS.map((k) => {
      const scs = results.map((r) => r.bewertungen?.[k]?.score).filter((s) => s != null);
      return {
        key: k,
        label: DIMENSION_SHORT[k],
        avg: scs.length ? parseFloat((scs.reduce((a, b) => a + b, 0) / scs.length).toFixed(2)) : null,
      };
    });
    return { overall, perDim };
  }, [results]);

  const currentAnalysis = analyses.find((a) => a.id === selectedAnalysisId);

  const headerActions = cardCollapsed ? (
    <>
      <Box sx={{ minWidth: 220 }}>
        <SearchableModelSelect
          label="Model"
          value={selectedModel}
          onChange={setSelectedModel}
          options={models}
          loading={modelsLoading}
          disabled={running}
        />
      </Box>
      <AppButton variant="outlined" size="small" startIcon={<DataObjectIcon fontSize="small" />} onClick={handleExportJson} disabled={!results?.length}>
        JSON
      </AppButton>
      <AppButton
        variant="outlined" size="small"
        startIcon={exporting ? <CircularProgress size={14} /> : <DownloadIcon fontSize="small" />}
        onClick={handleExportPdf} disabled={exporting}
      >
        {exporting ? 'Exporting…' : 'PDF'}
      </AppButton>
      <AppButton
        variant="contained" color="primary" size="small"
        startIcon={running ? <CircularProgress size={14} color="inherit" /> : <ReplayIcon fontSize="small" />}
        onClick={handleRun} disabled={running}
      >
        {running ? 'Running…' : 'Rerun'}
      </AppButton>
    </>
  ) : null;

  return (
    <Layout title="GRIPS">
      <Box sx={{ display: 'flex', flexDirection: 'column', flex: 1, minWidth: 0 }}>
        <PageHeader
          breadcrumb={[
            'Workspace',
            'Evaluation',
            ...(cardCollapsed && currentAnalysis?.name ? [currentAnalysis.name] : []),
          ]}
          title={cardCollapsed ? (currentAnalysis?.name || 'Evaluation') : 'Evaluation'}
          subtitle="LLM-judged scores across five dimensions, plus chunk-retrieval and lexical-diversity metrics."
          actions={headerActions}
        />

        <Box sx={{ px: { xs: 2, md: 3 }, py: 3 }}>
          {cardCollapsed ? (
            <Stack spacing={2}>
              <Box ref={chartsRef} sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                {/* Stat strip */}
                {stats && (
                  <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'repeat(2, 1fr)', md: 'repeat(6, 1fr)' }, gap: 1.5 }}>
                    <StatTile
                      label="Overall mean"
                      value={stats.overall ?? '—'}
                      suffix="/ 5"
                      color={scoreColor(stats.overall)}
                    />
                    {stats.perDim.map((d) => (
                      <StatTile
                        key={d.key}
                        label={d.label}
                        value={d.avg ?? '—'}
                        color={scoreColor(d.avg)}
                      />
                    ))}
                  </Box>
                )}
                <TableSimilarityCard data={tableSimilarity} expandAll={exporting} />
                <EvaluationCharts results={results} {...metrics} tokenUsage={tokenUsage} pdfMode={exporting} />
              </Box>
              <EvaluationResultTable ref={tableRef} results={results} expandAll={exporting} />
            </Stack>
          ) : (
            <Grid container spacing={2}>
              <Grid size={{ xs: 12, md: 6, lg: 5 }}>
                <EvaluationConfigCard
                  analyses={analyses}
                  analysesLoading={analysesLoading}
                  selectedAnalysisId={selectedAnalysisId}
                  onSelectAnalysis={setSelectedAnalysisId}
                  models={models}
                  modelsLoading={modelsLoading}
                  selectedModel={selectedModel}
                  onSelectModel={setSelectedModel}
                  onRun={handleRun}
                  running={running || resultsLoading}
                  error={error}
                />
              </Grid>
            </Grid>
          )}
        </Box>
      </Box>
    </Layout>
  );
}

export default Evaluation;

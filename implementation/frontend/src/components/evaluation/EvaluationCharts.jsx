import { useMemo, forwardRef } from 'react';
import { Card, Typography, Box, Grid, Tooltip as MuiTooltip } from '@mui/material';
import InfoOutlinedIcon from '@mui/icons-material/InfoOutlined';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  ResponsiveContainer,
  Cell,
  RadarChart,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
  Radar,
  Legend,
} from 'recharts';
import { tokens } from '../../theme';

// Paper palette for chart elements
const CHART = {
  accent:       tokens.accent,
  accentLight:  '#A6C2AC',
  border:       tokens.border,
  grid:         tokens.divider,
  textPrimary:  tokens.textPrimary,
  textMuted:    tokens.textSecondary,
  axisTick:     tokens.textSecondary,
  // Semantic score colors
  scoreLow:     tokens.error,
  scoreMid:     tokens.warning,
  scoreHigh:    tokens.success,
  // For multi-series bars (min/avg/max), use a monochrome ramp of the accent
  rampLight:    '#BFD2C5',
  rampMid:      tokens.accent,
  rampDark:     '#2E4836',
};

const DIMENSION_KEYS = [
  'fachliche_korrektheit_relevanz',
  'vollstaendigkeit_beschreibung',
  'nachweisbarkeit_ueberpruefbarkeit',
  'sprachliche_formale_qualitaet',
  'faktenbasiertheit',
];

const DIMENSION_SHORT_LABELS = {
  fachliche_korrektheit_relevanz:   'Fachlichkeit',
  vollstaendigkeit_beschreibung:    'Vollständigkeit',
  nachweisbarkeit_ueberpruefbarkeit: 'Nachweisbarkeit',
  sprachliche_formale_qualitaet:     'Sprache & Form',
  faktenbasiertheit:                 'Faktenbasis',
};

function scoreToColor(score) {
  if (score <= 1) return CHART.scoreLow;
  if (score <= 3) return CHART.scoreMid;
  return CHART.scoreHigh;
}

// ── Tooltips ──────────────────────────────────────────────────────────
const TooltipBox = ({ children }) => (
  <Box sx={{
    bgcolor: 'background.paper',
    border: 1,
    borderColor: 'divider',
    borderRadius: 1,
    p: 1.25,
    fontSize: '0.75rem',
    minWidth: 160,
  }}>
    {children}
  </Box>
);

const CustomRowTooltip = ({ active, payload }) => {
  if (!active || !payload?.length) return null;
  const { rowLabel, avg, scores } = payload[0].payload;
  return (
    <TooltipBox>
      <Typography variant="caption" fontWeight={600} display="block" sx={{ mb: 0.5 }}>
        {rowLabel}
      </Typography>
      <Typography variant="caption" display="block" color="text.secondary" sx={{ mb: 0.5 }}>
        Ø {avg.toFixed(2)} / 5
      </Typography>
      {DIMENSION_KEYS.map((k) => (
        <Typography key={k} variant="caption" display="block" color="text.secondary">
          {DIMENSION_SHORT_LABELS[k]}: {scores[k] ?? '—'}
        </Typography>
      ))}
    </TooltipBox>
  );
};

const CustomCategoryTooltip = ({ active, payload }) => {
  if (!active || !payload?.length) return null;
  const { fullLabel, avg } = payload[0].payload;
  return (
    <TooltipBox>
      <Typography variant="caption" fontWeight={600} display="block" sx={{ mb: 0.5 }}>
        {fullLabel}
      </Typography>
      <Typography variant="caption" display="block" color="text.secondary">
        Ø {avg.toFixed(2)} / 5
      </Typography>
    </TooltipBox>
  );
};

const LENGTH_FIELD_LABELS = {
  handlungsfeld:           'Handlungsfeld',
  ausschreibungskriterium: 'Ausschreibungskriterium',
  ambitionsniveauBasis:    'AN Basis',
  ambitionsniveauGutePraxis: 'AN Gute Praxis',
  ambitionsniveauVorbild:  'AN Vorbild',
};

const LengthTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null;
  return (
    <TooltipBox>
      <Typography variant="caption" fontWeight={600} display="block" sx={{ mb: 0.5 }}>{label}</Typography>
      {payload.map((p) => (
        <Typography key={p.dataKey} variant="caption" display="block" color="text.secondary">
          {p.name}: <strong>{p.value}</strong>
        </Typography>
      ))}
    </TooltipBox>
  );
};

// Stat tile matching the top-strip StatTile style in Evaluation.jsx
function MetricTile({ label, value, tooltip }) {
  const inner = (
    <Box sx={{ border: 1, borderColor: 'divider', borderRadius: 1, bgcolor: 'background.paper', px: 1.75, py: 1.5, cursor: tooltip ? 'default' : undefined }}>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.4, mb: 0.5 }}>
        <Typography variant="overline" sx={{ fontWeight: 600, color: 'text.secondary', lineHeight: 1.3 }}>
          {label}
        </Typography>
        {tooltip && <InfoOutlinedIcon sx={{ fontSize: 11, color: 'text.disabled', flexShrink: 0 }} />}
      </Box>
      <Typography sx={{ fontSize: 22, fontWeight: 600, letterSpacing: '-0.02em', lineHeight: 1.1, color: 'text.primary', fontVariantNumeric: 'tabular-nums' }}>
        {value ?? '—'}
      </Typography>
    </Box>
  );
  return tooltip
    ? <MuiTooltip title={tooltip} placement="top" arrow>{inner}</MuiTooltip>
    : inner;
}

// Card wrapper used by every chart panel
function ChartPanel({ title, subtitle, action, children }) {
  return (
    <Card variant="outlined" sx={{ height: '100%' }}>
      <Box sx={{ px: 2, py: 1.25, borderBottom: 1, borderColor: 'divider', display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 1.5 }}>
        <Box sx={{ minWidth: 0 }}>
          <Typography variant="body1" sx={{ fontWeight: 600 }}>{title}</Typography>
          {subtitle && (
            <Typography variant="caption" sx={{ color: 'text.secondary', mt: 0.25 }}>{subtitle}</Typography>
          )}
        </Box>
        {action}
      </Box>
      <Box sx={{ p: 2 }}>{children}</Box>
    </Card>
  );
}

// ── Main ──────────────────────────────────────────────────────────────
const EvaluationCharts = forwardRef(function EvaluationCharts(
  { results, chunkStats, lengthStats, ttrStats, jaccardStats, tokenUsage, pdfMode = false },
  ref,
) {
  const categoryData = useMemo(() => DIMENSION_KEYS
    .map((key) => {
      const scores = results.map((r) => r.bewertungen?.[key]?.score).filter((s) => s != null);
      if (!scores.length) return null;
      const avg = scores.reduce((a, b) => a + b, 0) / scores.length;
      return {
        key,
        label: DIMENSION_SHORT_LABELS[key],
        fullLabel: DIMENSION_SHORT_LABELS[key],
        avg: parseFloat(avg.toFixed(2)),
      };
    })
    .filter(Boolean), [results]);

  const overallMean = useMemo(() => {
    const all = results.flatMap((r) =>
      DIMENSION_KEYS.map((k) => r.bewertungen?.[k]?.score).filter((s) => s != null)
    );
    if (!all.length) return null;
    return parseFloat((all.reduce((a, b) => a + b, 0) / all.length).toFixed(2));
  }, [results]);

  const rowData = useMemo(() => results.map((row, idx) => {
    const scores = DIMENSION_KEYS.reduce((acc, k) => {
      acc[k] = row.bewertungen?.[k]?.score ?? null;
      return acc;
    }, {});
    const validScores = Object.values(scores).filter((s) => s != null);
    const avg = validScores.length ? validScores.reduce((a, b) => a + b, 0) / validScores.length : 0;
    const rowLabel = row.kriterium_id ? `${row.handlungsfeld_id}.${row.kriterium_id}` : `Row ${idx + 1}`;
    return { rowLabel, avg: parseFloat(avg.toFixed(2)), scores };
  }), [results]);

  const ttrData = useMemo(() => {
    if (!ttrStats?.fieldTTR) return null;
    return Object.entries(LENGTH_FIELD_LABELS).map(([key, label]) => ({
      label,
      ttr: ttrStats.fieldTTR[key] ?? 0,
    }));
  }, [ttrStats]);

  const handlungsfeldData = useMemo(() => {
    const counts = {};
    for (const row of results) {
      const id = row.handlungsfeld_id ?? 'Unknown';
      counts[id] = (counts[id] ?? 0) + 1;
    }
    return Object.entries(counts)
      .map(([id, count]) => ({ id, count }))
      .sort((a, b) => a.id.localeCompare(b.id, undefined, { numeric: true }));
  }, [results]);

  const lengthData = useMemo(() => {
    if (!lengthStats) return null;
    return Object.entries(LENGTH_FIELD_LABELS).map(([key, label]) => ({
      label,
      min: lengthStats[key]?.min ?? 0,
      avg: lengthStats[key]?.avg ?? 0,
      max: lengthStats[key]?.max ?? 0,
    }));
  }, [lengthStats]);

  if (!results?.length) return null;

  return (
    <Grid container spacing={2} ref={ref}>
      {/* Dimension averages — Radar */}
      <Grid size={{ xs: 12, md: 6 }}>
        <ChartPanel
          title="Average score by dimension"
          subtitle="Mean (0–5) across all evaluated criteria, per dimension."
        >
          <ResponsiveContainer width="100%" height={320}>
            <RadarChart data={categoryData} margin={{ top: 20, right: 50, bottom: 20, left: 50 }}>
              <PolarGrid stroke={CHART.grid} />
              <PolarAngleAxis dataKey="label" tick={{ fontSize: 12, fill: CHART.textMuted }} />
              <PolarRadiusAxis angle={90} domain={[1, 5]} tick={{ fontSize: 10, fill: CHART.textMuted }} tickCount={5} />
              <Radar
                name="Avg score"
                dataKey="avg"
                stroke={CHART.accent}
                fill={CHART.accent}
                fillOpacity={0.18}
                dot={{ r: 3, fill: CHART.accent }}
              />
              <Tooltip content={<CustomCategoryTooltip />} />
              <Legend formatter={() => 'Ø score'} wrapperStyle={{ fontSize: 11 }} />
            </RadarChart>
          </ResponsiveContainer>
        </ChartPanel>
      </Grid>

      {/* Per-row average — Bar */}
      <Grid size={{ xs: 12, md: 6 }}>
        <ChartPanel
          title="Average score per row"
          subtitle="Mean across all four dimensions for each evaluated criterion."
          action={
            overallMean !== null && (
              <Box sx={{ fontSize: '0.6875rem', color: 'text.secondary', whiteSpace: 'nowrap' }}>
                Ø{' '}
                <Box component="span" sx={{ fontWeight: 700, color: scoreToColor(overallMean) }}>
                  {overallMean}
                </Box>
                {' '}/ 5
              </Box>
            )
          }
        >
          <ResponsiveContainer width="100%" height={Math.max(280, rowData.length * 26 + 60)}>
            <BarChart
              data={rowData}
              layout="vertical"
              margin={{ top: 4, right: 40, bottom: 4, left: 8 }}
              barCategoryGap="30%"
            >
              <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke={CHART.grid} />
              <XAxis type="number" domain={[0, 5]} ticks={[0, 1, 2, 3, 4, 5]}
                tick={{ fontSize: 10, fill: CHART.axisTick }} tickLine={false} axisLine={false} />
              <YAxis type="category" dataKey="rowLabel" width={56}
                tick={{ fontSize: 10, fill: CHART.axisTick }} tickLine={false} axisLine={false} />
              <Tooltip content={<CustomRowTooltip />} cursor={{ fill: 'rgba(0,0,0,0.03)' }} />
              {overallMean !== null && (
                <ReferenceLine
                  x={overallMean}
                  stroke={CHART.textPrimary}
                  strokeDasharray="3 3"
                  strokeWidth={1}
                  label={{ value: `Ø ${overallMean}`, position: 'insideTopRight', fontSize: 10, fill: CHART.textMuted, dy: -4 }}
                />
              )}
              <Bar dataKey="avg" radius={[0, 2, 2, 0]} maxBarSize={16}>
                {rowData.map((entry, index) => (
                  <Cell key={index} fill={scoreToColor(entry.avg)} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </ChartPanel>
      </Grid>

      {/* Text length stats */}
      {!pdfMode && lengthData && (
        <Grid size={{ xs: 12, md: 6 }}>
          <ChartPanel
            title="Text length by field"
            subtitle="Character count (min / avg / max) per output field."
          >
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={lengthData} margin={{ top: 4, right: 16, bottom: 40, left: 8 }} barCategoryGap="25%" barGap={3}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART.grid} />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: CHART.axisTick }} tickLine={false} axisLine={false}
                  interval={0} angle={-20} textAnchor="end" />
                <YAxis tick={{ fontSize: 11, fill: CHART.axisTick }} tickLine={false} axisLine={false} />
                <Tooltip content={<LengthTooltip />} cursor={{ fill: 'rgba(0,0,0,0.03)' }} />
                <Bar dataKey="min" name="Min" fill={CHART.rampLight} radius={[2, 2, 0, 0]} maxBarSize={24} />
                <Bar dataKey="avg" name="Avg" fill={CHART.rampMid}   radius={[2, 2, 0, 0]} maxBarSize={24} />
                <Bar dataKey="max" name="Max" fill={CHART.rampDark}  radius={[2, 2, 0, 0]} maxBarSize={24} />
              </BarChart>
            </ResponsiveContainer>
          </ChartPanel>
        </Grid>
      )}

      {/* Type-token ratio */}
      {!pdfMode && ttrData && (
        <Grid size={{ xs: 12, md: 6 }}>
          <ChartPanel
            title="Lexical diversity (type-token ratio)"
            subtitle="Ratio of unique words to total words per field (0–1). Higher = more varied vocabulary."
          >
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={ttrData} margin={{ top: 4, right: 16, bottom: 40, left: 8 }} barCategoryGap="35%">
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART.grid} />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: CHART.axisTick }} tickLine={false} axisLine={false}
                  interval={0} angle={-20} textAnchor="end" />
                <YAxis domain={[0, 1]} ticks={[0, 0.25, 0.5, 0.75, 1]}
                  tick={{ fontSize: 11, fill: CHART.axisTick }} tickLine={false} axisLine={false} />
                <Tooltip
                  formatter={(val) => [val.toFixed(3), 'TTR']}
                  contentStyle={{ fontSize: 12 }}
                  cursor={{ fill: 'rgba(0,0,0,0.03)' }}
                />
                <Bar dataKey="ttr" name="TTR" radius={[2, 2, 0, 0]} maxBarSize={32}>
                  {ttrData.map((entry, i) => (
                    <Cell key={i} fill={entry.ttr >= 0.5 ? CHART.accent : CHART.scoreMid} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </ChartPanel>
        </Grid>
      )}

      {/* Handlungsfeld distribution */}
      {!pdfMode && (
      <Grid size={{ xs: 12, md: 6 }}>
        <ChartPanel
          title="Handlungsfeld distribution"
          subtitle="Number of criteria per Handlungsfeld."
        >
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={handlungsfeldData} margin={{ top: 4, right: 16, bottom: 8, left: 8 }} barCategoryGap="30%">
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART.grid} />
              <XAxis dataKey="id" tick={{ fontSize: 11, fill: CHART.axisTick }} tickLine={false} axisLine={false} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: CHART.axisTick }} tickLine={false} axisLine={false} />
              <Tooltip formatter={(val) => [val, 'Criteria']} contentStyle={{ fontSize: 12 }} cursor={{ fill: 'rgba(0,0,0,0.03)' }} />
              <Bar dataKey="count" name="Criteria" fill={CHART.accent} radius={[2, 2, 0, 0]} maxBarSize={32} />
            </BarChart>
          </ResponsiveContainer>
        </ChartPanel>
      </Grid>
      )}

      {/* Cross-row Jaccard overlap */}
      {!pdfMode && jaccardStats && (
        <Grid size={{ xs: 12, md: 6 }}>
          <ChartPanel
            title="Cross-row similarity (Jaccard)"
            subtitle="Pairwise Jaccard on Ausschreibungskriterium tokens. Pairs above the threshold may be near-duplicates."
            action={
              <Box sx={{ fontSize: '0.6875rem', color: 'text.secondary', textAlign: 'right', lineHeight: 1.6, whiteSpace: 'nowrap' }}>
                {jaccardStats.flaggedCount === 0
                  ? <span>no near-duplicates</span>
                  : <Box component="span" sx={{ color: 'error.main', fontWeight: 600 }}>
                      {jaccardStats.flaggedCount} flagged
                    </Box>
                }
                {' · '}avg <strong>{(jaccardStats.avgSimilarity * 100).toFixed(1)}%</strong>
                {' · '}max <strong>{(jaccardStats.maxSimilarity * 100).toFixed(1)}%</strong>
                {' · '}thr <strong>{Math.round(jaccardStats.threshold * 100)}%</strong>
              </Box>
            }
          >
            {jaccardStats.flaggedPairs.length > 0 ? (
              <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.25 }}>
                <Box sx={{ display: 'grid', gridTemplateColumns: '1fr 1fr auto', gap: 1, px: 1, pb: 0.5, borderBottom: 1, borderColor: 'divider' }}>
                  <Typography variant="caption" color="text.secondary" fontWeight={600}>Row A</Typography>
                  <Typography variant="caption" color="text.secondary" fontWeight={600}>Row B</Typography>
                  <Typography variant="caption" color="text.secondary" fontWeight={600}>Similarity</Typography>
                </Box>
                {jaccardStats.flaggedPairs.map((pair, i) => (
                  <Box key={i} sx={{
                    display: 'grid',
                    gridTemplateColumns: '1fr 1fr auto',
                    gap: 1, px: 1, py: 0.25, borderRadius: 1,
                    '&:hover': { bgcolor: 'action.hover' },
                  }}>
                    <Typography variant="caption">{pair.rowA}</Typography>
                    <Typography variant="caption">{pair.rowB}</Typography>
                    <Typography variant="caption" fontWeight={600}
                      sx={{ color: pair.similarity >= 0.75 ? 'error.main' : 'warning.main' }}>
                      {Math.round(pair.similarity * 100)}%
                    </Typography>
                  </Box>
                ))}
              </Box>
            ) : (
              <Typography variant="caption" color="text.secondary" sx={{ display: 'block', textAlign: 'center', py: 3 }}>
                No near-duplicate pairs.
              </Typography>
            )}
          </ChartPanel>
        </Grid>
      )}

      {/* Chunk retrieval + token usage — grouped metric tiles */}
      {(chunkStats || ttrStats?.avgAmbitionDifferentiation != null || tokenUsage) && (
        <Grid size={{ xs: 12 }}>
          <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', md: '1fr 1fr' }, gap: 2, alignItems: 'start' }}>

            {(chunkStats || ttrStats?.avgAmbitionDifferentiation != null) && (
              <Card variant="outlined">
                <Box sx={{ px: 2, py: 1.25, borderBottom: 1, borderColor: 'divider' }}>
                  <Typography variant="body1" sx={{ fontWeight: 600 }}>Chunk retrieval</Typography>
                  <Typography variant="caption" sx={{ color: 'text.secondary', mt: 0.25 }}>Source passages used across all generated criteria.</Typography>
                </Box>
                <Box sx={{ p: 2, display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(148px, 1fr))', gap: 1.5 }}>
                  {chunkStats && (<>
                    <MetricTile label="Unique chunks" value={chunkStats.uniqueChunkCount} />
                    <MetricTile label="Avg / criterion" value={chunkStats.avgChunksPerCriterion} />
                    <MetricTile
                      label="Chunk diversity"
                      value={`${Math.round(chunkStats.chunkDiversity * 100)}%`}
                      tooltip="Ratio of unique chunks to total chunk references. 100% = every chunk cited exactly once. Low values mean the same passages are reused repeatedly."
                    />
                  </>)}
                  {ttrStats?.avgAmbitionDifferentiation != null && (
                    <MetricTile
                      label="AN differentiation"
                      value={`${Math.round(ttrStats.avgAmbitionDifferentiation * 100)}%`}
                      tooltip="Average type-token ratio over the concatenated Basis, Gute Praxis, and Vorbild texts per row. Higher = ambition levels use largely distinct vocabulary."
                    />
                  )}
                </Box>
              </Card>
            )}

            {tokenUsage && (
              <Card variant="outlined">
                <Box sx={{ px: 2, py: 1.25, borderBottom: 1, borderColor: 'divider' }}>
                  <Typography variant="body1" sx={{ fontWeight: 600 }}>Token usage & cost</Typography>
                  <Typography variant="caption" sx={{ color: 'text.secondary', mt: 0.25 }}>LLM consumption for this evaluation run.</Typography>
                </Box>
                <Box sx={{ p: 2, display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(148px, 1fr))', gap: 1.5 }}>
                  <MetricTile label="Input tokens"  value={tokenUsage.input_tokens?.toLocaleString()} />
                  <MetricTile label="Output tokens" value={tokenUsage.output_tokens?.toLocaleString()} />
                  <MetricTile label="Total tokens"  value={tokenUsage.total_tokens?.toLocaleString()} />
                  {tokenUsage.cached_tokens != null && (
                    <MetricTile
                      label="Cached tokens"
                      value={tokenUsage.cached_tokens?.toLocaleString()}
                      tooltip={
                        tokenUsage.input_tokens
                          ? `${((tokenUsage.cached_tokens / tokenUsage.input_tokens) * 100).toFixed(1)}% of input tokens served from cache`
                          : undefined
                      }
                    />
                  )}
                  {tokenUsage.cached_tokens != null && tokenUsage.input_tokens > 0 && (
                    <MetricTile
                      label="Cache hit rate"
                      value={`${((tokenUsage.cached_tokens / tokenUsage.input_tokens) * 100).toFixed(1)}%`}
                      tooltip="Cached tokens as a percentage of input tokens. Higher = more prompt caching reuse."
                    />
                  )}
                  {tokenUsage.cache_write_tokens != null && (
                    <MetricTile label="Cache write" value={tokenUsage.cache_write_tokens?.toLocaleString()} />
                  )}
                  {tokenUsage.cost_usd != null && (
                    <MetricTile label="Cost (USD)" value={`$${tokenUsage.cost_usd.toFixed(4)}`} />
                  )}
                </Box>
              </Card>
            )}

          </Box>
        </Grid>
      )}
    </Grid>
  );
});

export default EvaluationCharts;

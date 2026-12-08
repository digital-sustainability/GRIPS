import {
  Card,
  Typography,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Paper,
  Stack,
  Collapse,
  Box,
  IconButton,
  Tooltip,
} from '@mui/material';
import { useState, forwardRef } from 'react';
import KeyboardArrowDownIcon from '@mui/icons-material/KeyboardArrowDown';
import KeyboardArrowUpIcon from '@mui/icons-material/KeyboardArrowUp';
import TableViewIcon from '@mui/icons-material/TableView';
import DataObjectIcon from '@mui/icons-material/DataObject';
import { tokens } from '../../theme';

const DIMENSION_LABELS = {
  fachliche_korrektheit_relevanz:    'Fachlichkeit',
  vollstaendigkeit_beschreibung:     'Vollständigkeit',
  nachweisbarkeit_ueberpruefbarkeit: 'Nachweisbarkeit',
  sprachliche_formale_qualitaet:     'Sprache & Form',
  faktenbasiertheit:                 'Faktenbasis',
};

const DIMENSION_KEYS = Object.keys(DIMENSION_LABELS);

// Five distinct color stops — one per score level.
const SCORE_PALETTE = {
  1: { fg: '#8B2315', bg: '#F5DDD8' },  // deep red
  2: { fg: '#8B4510', bg: '#F5E5D5' },  // burnt orange
  3: { fg: '#7A5A10', bg: '#F5EDD5' },  // amber
  4: { fg: '#3D6B35', bg: '#DFF0DC' },  // sage green
  5: { fg: '#2D5540', bg: '#D5EDDF' },  // forest green
};

function scoreColors(score) {
  const idx = Math.min(5, Math.max(1, Math.round(score)));
  return SCORE_PALETTE[idx] ?? { fg: tokens.textSecondary, bg: tokens.surfaceAlt };
}

const CAP = 90;

function ExpandableCell({ text, expandAll }) {
  const [open, setOpen] = useState(false);
  const [prevExpandAll, setPrevExpandAll] = useState(expandAll);
  if (prevExpandAll !== expandAll) {
    setPrevExpandAll(expandAll);
    setOpen(expandAll);
  }
  const needsCap = text && text.length > CAP;

  if (!text) return <Typography variant="caption" color="text.disabled">—</Typography>;

  return (
    <Box>
      <Stack direction="row" alignItems="flex-start" spacing={0.5}>
        <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>
          {needsCap && !open ? `${text.slice(0, CAP)}…` : text}
        </Typography>
        {needsCap && (
          <IconButton size="small" onClick={() => setOpen((v) => !v)} sx={{ flexShrink: 0, mt: '-2px' }}>
            {open ? <KeyboardArrowUpIcon fontSize="small" /> : <KeyboardArrowDownIcon fontSize="small" />}
          </IconButton>
        )}
      </Stack>
    </Box>
  );
}

function ScoreCell({ dimension, expandAll }) {
  const [open, setOpen] = useState(false);
  const [prevExpandAll, setPrevExpandAll] = useState(expandAll);
  if (prevExpandAll !== expandAll) {
    setPrevExpandAll(expandAll);
    setOpen(expandAll);
  }
  const { score, begruendung } = dimension;
  const { fg, bg } = scoreColors(score);

  return (
    <Box>
      <Stack direction="row" alignItems="center" spacing={0.5}>
        <Box
          sx={{
            display: 'inline-flex',
            alignItems: 'center',
            justifyContent: 'center',
            minWidth: 26,
            height: 22,
            borderRadius: 1,
            bgcolor: bg,
            color: fg,
            fontWeight: 600,
            fontSize: '0.75rem',
            fontVariantNumeric: 'tabular-nums',
          }}
        >
          {score}
        </Box>
        <IconButton size="small" onClick={() => setOpen((v) => !v)}>
          {open ? <KeyboardArrowUpIcon fontSize="small" /> : <KeyboardArrowDownIcon fontSize="small" />}
        </IconButton>
      </Stack>
      <Collapse in={open}>
        <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 0.5, maxWidth: 260 }}>
          {begruendung}
        </Typography>
      </Collapse>
    </Box>
  );
}

const EvaluationResultTable = forwardRef(function EvaluationResultTable({ results, expandAll = false }, ref) {
  const escape = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`;

  const handleDownloadCSV = () => {
    const dimHeaders = DIMENSION_KEYS.flatMap((k) => [
      escape(`${DIMENSION_LABELS[k]} – Score`),
      escape(`${DIMENSION_LABELS[k]} – Begründung`),
    ]);
    const header = [escape('Handlungsfeld-ID'), escape('Kriterium-ID'), ...dimHeaders, escape('Verbesserungsvorschlag')].join(',');
    const body = results.map((row) => {
      const dimCells = DIMENSION_KEYS.flatMap((k) => [
        escape(row.bewertungen?.[k]?.score ?? ''),
        escape(row.bewertungen?.[k]?.begruendung ?? ''),
      ]);
      return [escape(row.handlungsfeld_id), escape(row.kriterium_id), ...dimCells, escape(row.verbesserungsvorschlag ?? '')].join(',');
    }).join('\n');
    const blob = new Blob(['\ufeff' + header + '\n' + body], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'evaluation-results.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDownloadJSON = () => {
    const blob = new Blob([JSON.stringify(results, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'evaluation-results.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <Card variant="outlined" ref={ref} sx={{ display: 'flex', flexDirection: 'column' }}>
      {/* Header */}
      <Stack
        direction="row"
        alignItems="center"
        justifyContent="space-between"
        sx={{ px: 2, py: 1.25, borderBottom: 1, borderColor: 'divider' }}
      >
        <Box>
          <Typography variant="body2" sx={{ fontWeight: 600 }}>Evaluation results</Typography>
          <Typography variant="caption" sx={{ color: 'text.secondary', mt: 0.25 }}>
            Scores 0 (poor) – 5 (excellent). Expand the arrow on a score to read the justification.
          </Typography>
        </Box>
        <Stack direction="row" spacing={0.5}>
          <Tooltip title="Download CSV">
            <span>
              <IconButton size="small" onClick={handleDownloadCSV} disabled={!results?.length}>
                <TableViewIcon fontSize="small" />
              </IconButton>
            </span>
          </Tooltip>
          <Tooltip title="Download JSON">
            <span>
              <IconButton size="small" onClick={handleDownloadJSON} disabled={!results?.length}>
                <DataObjectIcon fontSize="small" />
              </IconButton>
            </span>
          </Tooltip>
        </Stack>
      </Stack>

      <TableContainer component={Paper} elevation={0} sx={{ border: 'none', borderRadius: 0, maxHeight: expandAll ? 'none' : 700 }}>
        <Table
          size="small"
          stickyHeader
          sx={{
            '& .MuiTableCell-root': {
              verticalAlign: 'top',
              borderBottom: 1,
              borderColor: 'divider',
              fontSize: '0.75rem',
            },
            '& .MuiTableCell-stickyHeader': { backgroundColor: 'background.paper' },
          }}
        >
          <TableHead>
            <TableRow>
              <TableCell sx={{ width: 56 }}>HF</TableCell>
              <TableCell sx={{ width: 64 }}>KrID</TableCell>
              {DIMENSION_KEYS.map((key) => (
                <TableCell key={key}>{DIMENSION_LABELS[key]}</TableCell>
              ))}
              <TableCell>Verbesserungsvorschlag</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {results.length === 0 && (
              <TableRow>
                <TableCell colSpan={2 + DIMENSION_KEYS.length + 1} align="center" sx={{ py: 4, borderBottom: 0 }}>
                  <Typography variant="body2" color="text.secondary">No evaluation results yet.</Typography>
                </TableCell>
              </TableRow>
            )}
            {results.map((row, idx) => (
              <TableRow key={`${row.handlungsfeld_id}-${row.kriterium_id}-${idx}`} hover>
                <TableCell sx={{ fontFamily: 'JetBrains Mono, ui-monospace, monospace', color: 'text.secondary', fontSize: '0.6875rem' }}>
                  {row.handlungsfeld_id}
                </TableCell>
                <TableCell sx={{ fontFamily: 'JetBrains Mono, ui-monospace, monospace', color: 'text.secondary', fontSize: '0.6875rem' }}>
                  {row.kriterium_id}
                </TableCell>
                {DIMENSION_KEYS.map((key) => (
                  <TableCell key={key}>
                    {row.bewertungen?.[key]
                      ? <ScoreCell dimension={row.bewertungen[key]} expandAll={expandAll} />
                      : <Typography variant="caption" color="text.disabled">—</Typography>}
                  </TableCell>
                ))}
                <TableCell>
                  <ExpandableCell text={row.verbesserungsvorschlag} expandAll={expandAll} />
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
    </Card>
  );
});

export default EvaluationResultTable;

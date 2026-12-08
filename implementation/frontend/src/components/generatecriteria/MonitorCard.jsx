import { useRef, useEffect, useState } from 'react';
import {
  Box,
  Card,
  CardContent,
  Chip,
  CircularProgress,
  LinearProgress,
  Tab,
  Tabs,
  Typography,
  Divider,
} from '@mui/material';
import AppButton from '../AppButton';

const STEP_LABELS = {
  retrieval: 'RAG retrieval',
  gap_analysis: 'Gap analysis',
  web_search: 'Web search',
  extraction: 'Extraction',
  verification: 'Verification',
  generation: 'Generation',
};

function EventRow({ event, hideMetadata }) {
  const time = new Date(event.timestamp).toLocaleTimeString();
  const label = event.step ? (STEP_LABELS[event.step] ?? event.step) : null;

  const isError = event.type === 'error';
  const isComplete = event.type === 'complete' || event.type === 'step_complete';

  let chipColor = 'default';
  if (isComplete) chipColor = 'success';
  if (isError) chipColor = 'error';

  return (
    <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 1, mb: 0.6 }}>
      {!hideMetadata && (
        <Typography
          sx={{ fontSize: '0.6875rem', color: 'text.disabled', minWidth: 64, flexShrink: 0, mt: 0.1, fontFamily: 'inherit' }}
        >
          {time}
        </Typography>
      )}

      {!hideMetadata && label && (
        <Chip
          label={label}
          size="small"
          {...(chipColor !== 'default' ? { color: chipColor } : {})}
          sx={{ fontSize: '0.6875rem', height: 17, flexShrink: 0, fontFamily: 'inherit' }}
        />
      )}

      <Typography
        sx={{
          fontSize: '0.6875rem',
          color: isError ? 'error.main' : 'text.primary',
          wordBreak: 'break-word',
          lineHeight: 1.4,
        }}
      >
        {event.message}
      </Typography>
    </Box>
  );
}

function TokenUsageRow({ tokenUsage }) {
  if (!tokenUsage) return null;
  const fmt = (n) => n?.toLocaleString() ?? '—';
  return (
    <Box sx={{ display: 'flex', gap: 0.75, mt: 1.25, flexWrap: 'wrap' }}>
      <Chip label={`Total ${fmt(tokenUsage.total_tokens)}`} size="small" />
      <Chip label={`In ${fmt(tokenUsage.input_tokens)}`}    size="small" color="primary" />
      <Chip label={`Out ${fmt(tokenUsage.output_tokens)}`}  size="small" color="info" />
      {tokenUsage.cached_tokens != null && (
        <Chip label={`Cached ${fmt(tokenUsage.cached_tokens)}`} size="small" />
      )}
      {tokenUsage.cache_write_tokens != null && (
        <Chip label={`Cache w. ${fmt(tokenUsage.cache_write_tokens)}`} size="small" />
      )}
      {tokenUsage.cost_usd != null && (
        <Chip label={`$${tokenUsage.cost_usd.toFixed(4)}`} size="small" color="success" />
      )}
    </Box>
  );
}

// Threshold (px) below which message text is hidden to avoid 1-char-per-line wrapping
const NARROW_THRESHOLD = 300;

function EventsList({ events, bottomRef }) {
  const containerRef = useRef(null);
  const [hideMessage, setHideMessage] = useState(false);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => {
      setHideMessage(entry.contentRect.width < NARROW_THRESHOLD);
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  return (
    <Box ref={containerRef} sx={{ flex: 1, overflowY: 'auto', pr: 0.5 }}>
      {events.map((ev, i) => <EventRow key={i} event={ev} hideMetadata={hideMessage} />)}
      <div ref={bottomRef} />
    </Box>
  );
}

function OverviewTab({ events, streamStatus, tokenUsage }) {
  let progress = 0;
  let currentStep = null;
  let latestMessage = null;

  for (const ev of events) {
    if (typeof ev.progress === 'number' && ev.progress > progress) progress = ev.progress;
    if (ev.step) currentStep = ev.step;
    if (ev.message && ev.type !== 'complete' && ev.type !== 'error' && ev.type !== 'cancelled') {
      latestMessage = ev.message;
    }
  }

  // tokenUsage present with no live events means a previously completed analysis was loaded
  const loadedComplete = !!tokenUsage && events.length === 0;

  const isDone      = streamStatus === 'complete' || loadedComplete;
  const isError     = streamStatus === 'error';
  const isCancelled = streamStatus === 'cancelled';
  const isActive    = streamStatus === 'connecting' || streamStatus === 'streaming';

  if (isDone && events.length === 0) progress = 100;

  const stepLabel = currentStep ? (STEP_LABELS[currentStep] ?? currentStep) : null;

  const statusText = isDone
    ? 'Pipeline complete'
    : isCancelled
    ? 'Analysis cancelled'
    : isError
    ? 'Pipeline error'
    : latestMessage ?? 'Connecting…';

  const barColor = isError ? 'error' : isCancelled ? 'warning' : isDone ? 'success' : 'primary';

  return (
    <Box>
      {events.length === 0 && streamStatus === 'idle' && !tokenUsage ? (
        <Box sx={{ py: 4, textAlign: 'center' }}>
          <Typography variant="body2" color="text.secondary">
            Start an analysis to see progress here.
          </Typography>
        </Box>
      ) : (
        <>
          <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', mb: 0.5 }}>
            {stepLabel && isActive ? (
              <Chip label={stepLabel} size="small" />
            ) : <Box />}
            <Typography variant="body1" sx={{ fontWeight: 600, fontVariantNumeric: 'tabular-nums' }}>
              {progress}<Box component="span" sx={{ fontSize: '0.6875rem', color: 'text.secondary', fontWeight: 400, ml: 0.25 }}>%</Box>
            </Typography>
          </Box>
          <Typography
            variant="body2"
            sx={{
              color: isError ? 'error.main' : isCancelled ? 'warning.main' : isDone ? 'success.main' : 'text.secondary',
              display: 'block',
              mb: 1,
              minHeight: '1.2em',
            }}
          >
            {statusText}
          </Typography>
          <LinearProgress
            variant="determinate"
            value={progress}
            color={barColor}
            sx={{ height: 4, borderRadius: 2 }}
          />
          <TokenUsageRow tokenUsage={tokenUsage} />
        </>
      )}
    </Box>
  );
}

export default function MonitorCard({ events, streamStatus, tokenUsage, onCancel, cancelLoading }) {
  const bottomRef = useRef(null);
  const [tab, setTab] = useState(0);

  useEffect(() => {
    // Use scroll API directly (do not use scrollIntoView).
    if (tab === 1 && bottomRef.current?.parentElement) {
      const parent = bottomRef.current.parentElement;
      parent.scrollTop = parent.scrollHeight;
    }
  }, [events, tab]);

  const isActive = streamStatus === 'connecting' || streamStatus === 'streaming';

  let statusChip = null;
  if (streamStatus === 'complete')  statusChip = <Chip label="Done"      color="success" size="small" />;
  if (streamStatus === 'cancelled') statusChip = <Chip label="Cancelled" color="warning" size="small" />;
  if (streamStatus === 'error')     statusChip = <Chip label="Error"     color="error"   size="small" />;

  return (
    <Card variant="outlined" sx={{ maxHeight: '80vh', display: 'flex', flexDirection: 'column' }}>
      <Box sx={{ px: 2, py: 1.25, borderBottom: 1, borderColor: 'divider', display: 'flex', alignItems: 'center', gap: 1 }}>
        <Typography variant="body2" sx={{ fontWeight: 600, flex: 1 }}>Monitor</Typography>
        {isActive && <CircularProgress size={14} />}
        {statusChip}
        {isActive && onCancel && (
          <AppButton
            variant="outlined"
            color="error"
            size="small"
            onClick={onCancel}
            disabled={cancelLoading}
          >
            {cancelLoading ? 'Stopping…' : 'Stop'}
          </AppButton>
        )}
      </Box>

      <CardContent sx={{ display: 'flex', flexDirection: 'column', flex: 1, overflow: 'hidden', p: 0, '&:last-child': { pb: 0 } }}>
        <Tabs
          value={tab}
          onChange={(_, v) => setTab(v)}
          sx={{ minHeight: 32, flexShrink: 0, px: 1 }}
        >
          <Tab label="Overview" sx={{ minHeight: 32, py: 0.5 }} />
          <Tab label="Events"   sx={{ minHeight: 32, py: 0.5 }} />
        </Tabs>
        <Divider />

        <Box sx={{ flex: 1, overflow: 'hidden', display: 'flex', flexDirection: 'column', p: 2 }}>
          {tab === 0 && (
            <OverviewTab events={events} streamStatus={streamStatus} tokenUsage={tokenUsage} />
          )}

          {tab === 1 && (
            events.length === 0 ? (
              <Typography variant="body2" color="text.secondary">
                {streamStatus === 'idle'
                  ? 'Start an analysis to see live pipeline progress here.'
                  : 'Connecting to pipeline…'}
              </Typography>
            ) : (
              <EventsList events={events} bottomRef={bottomRef} />
            )
          )}
        </Box>
      </CardContent>
    </Card>
  );
}

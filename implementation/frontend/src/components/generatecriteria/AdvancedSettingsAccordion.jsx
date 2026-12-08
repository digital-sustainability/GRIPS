import { useState, useId } from 'react';
import {
  Box,
  CircularProgress,
  FormControl,
  MenuItem,
  Select,
  Tooltip,
  Typography,
} from '@mui/material';
import KeyboardArrowDownIcon from '@mui/icons-material/KeyboardArrowDown';
import InfoOutlinedIcon from '@mui/icons-material/InfoOutlined';
import SearchableModelSelect from '../SearchableModelSelect';
import { tokens as T } from '../../theme';

/**
 * Advanced settings — Console direction.
 *
 * A monospace config-file layout: one row per schema entry, hairline dashed
 * dividers, inline bar-sliders for numeric ranges, segmented pickers for
 * short selects, a SearchableModelSelect-driven dropdown for long external
 * lists, and a compact rocker switch for booleans. A small dot in the right
 * gutter lights up whenever a row holds a non-default value; clicking it
 * resets just that row. The header strip carries an override badge + reset-
 * all action; clicking the header chevron collapses the body (controlled by
 * the same `expanded` / `onExpandedChange` props as the previous accordion).
 *
 * Drop-in for the previous AdvancedSettingsAccordion — same props, same
 * schema-driven dispatch (select / select-search / boolean / bounded number /
 * unbounded number), same `show_when` handling, same disabled + loading
 * semantics. Backend contract and parent wiring are unchanged.
 */
export default function AdvancedSettingsAccordion({
  schema,
  schemaLoading,
  values,
  onChange,
  selectOptions = {},
  selectLoading = {},
  disabled = false,
  expanded,
  onExpandedChange,
  headless = false,
}) {
  // Local fallback for uncontrolled mode — matches previous accordion behavior
  // where the parent could either own expanded state or let the component own it.
  const [localOpen, setLocalOpen] = useState(true);
  const isControlled = expanded !== undefined;
  const open = isControlled ? expanded : localOpen;
  const setOpen = (v) => {
    if (!isControlled) setLocalOpen(v);
    onExpandedChange?.(v);
  };

  const matchesCondition = (show_when) => {
    const conditions = Array.isArray(show_when) ? show_when : [show_when];
    return conditions.every(({ key, value }) => {
      const current = values[key] ?? null;
      return Array.isArray(value) ? value.includes(current) : current === value;
    });
  };

  const visibleParams = (schema || []).filter(
    (param) => !param.show_when || matchesCondition(param.show_when),
  );

  const overrideCount = (schema || []).filter((p) => {
    const v = values[p.key];
    if (v === undefined || v === null || v === '') return false;
    // Schema defaults may be untyped; compare as strings where the source
    // could be either (e.g. number stored as string from a TextField).
    return String(v) !== String(p.default);
  }).length;

  const resetAll = () => {
    if (disabled) return;
    (schema || []).forEach((p) => {
      if (p.default !== undefined) onChange(p.key, p.default);
    });
  };

  if (headless) {
    return (
      <Box>
        {schemaLoading ? (
          <Box sx={{ display: 'flex', justifyContent: 'center', py: 2 }}>
            <CircularProgress size={18} />
          </Box>
        ) : visibleParams.length === 0 ? (
          <Typography variant="body2" color="text.secondary">
            No configurable parameters available.
          </Typography>
        ) : (
          <>
            <Box
              sx={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                pb: '6px',
                borderBottom: `1px solid ${T.border}`,
                mb: '2px',
              }}
            >
              <Typography variant="body2" color="text.secondary">parameter</Typography>
              {overrideCount > 0 ? (
                <Box
                  component="button"
                  type="button"
                  onClick={resetAll}
                  disabled={disabled}
                  sx={{
                    all: 'unset',
                    fontSize: '0.875rem',
                    color: T.textSecondary,
                    cursor: 'pointer',
                    px: 0.5,
                    borderRadius: '3px',
                    '&:hover': { color: T.textPrimary },
                  }}
                >
                  Reset all ({overrideCount})
                </Box>
              ) : (
                <Typography variant="body2" color="text.secondary">value</Typography>
              )}
            </Box>
            {visibleParams.map((param) => (
              <ConsoleRow
                key={param.key}
                param={param}
                value={values[param.key]}
                onChange={onChange}
                selectOptions={selectOptions[param.key]}
                selectLoading={selectLoading[param.key] ?? false}
                disabled={disabled}
              />
            ))}
          </>
        )}
      </Box>
    );
  }

  return (
    <Box
      sx={{
        border: `1px solid ${T.border}`,
        borderRadius: `${T.radius}px`,
        bgcolor: T.surface,
        overflow: 'hidden',
      }}
    >
      {/* Header strip — title + override badge + reset-all + collapse chevron */}
      <Box
        component="button"
        type="button"
        onClick={() => setOpen(!open)}
        sx={{
          all: 'unset',
          display: 'flex',
          alignItems: 'center',
          gap: 1,
          width: '100%',
          px: 1.5,
          py: 1,
          cursor: 'pointer',
          borderBottom: open ? `1px solid ${T.border}` : 'none',
          '&:hover': { bgcolor: T.surfaceAlt },
        }}
      >
        <Typography
          variant="body2"
          sx={{
            fontWeight: 600,
            color: T.textPrimary,
            letterSpacing: '-0.005em',
          }}
        >
          Advanced settings
        </Typography>

        {overrideCount > 0 && (
          <Box
            component="span"
            sx={{
              fontSize: '0.875rem',
              fontWeight: 600,
              px: '6px',
              py: '2px',
              borderRadius: '999px',
              bgcolor: T.accentBg,
              color: T.accent,
              lineHeight: 1.2,
            }}
          >
            {overrideCount} {overrideCount === 1 ? 'override' : 'overrides'}
          </Box>
        )}

        <Box sx={{ flex: 1 }} />

        {overrideCount > 0 && (
          <Box
            component="span"
            role="button"
            tabIndex={0}
            onClick={(e) => {
              e.stopPropagation();
              resetAll();
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                e.stopPropagation();
                resetAll();
              }
            }}
            sx={{
              fontSize: '0.875rem',
              color: T.textSecondary,
              cursor: 'pointer',
              px: 0.5,
              borderRadius: '3px',
              '&:hover': { color: T.textPrimary },
            }}
          >
            Reset all
          </Box>
        )}

        <KeyboardArrowDownIcon
          fontSize="small"
          sx={{
            color: T.textSecondary,
            transform: open ? 'rotate(180deg)' : 'rotate(0)',
            transition: 'transform 0.15s',
          }}
        />
      </Box>

      {open && (
        <Box sx={{ px: 1.5, py: 1 }}>
          {schemaLoading ? (
            <Box sx={{ display: 'flex', justifyContent: 'center', py: 2 }}>
              <CircularProgress size={18} />
            </Box>
          ) : visibleParams.length === 0 ? (
            <Typography variant="body2" color="text.secondary">
              No configurable parameters available.
            </Typography>
          ) : (
            <>
              {/* Column legend — printed once at the top */}
              <Box
                sx={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  pb: '6px',
                  borderBottom: `1px solid ${T.border}`,
                  mb: '2px',
                }}
              >
                <Typography variant="body2" color="text.secondary">parameter</Typography>
                <Typography variant="body2" color="text.secondary">value</Typography>
              </Box>

              {visibleParams.map((param) => (
                <ConsoleRow
                  key={param.key}
                  param={param}
                  value={values[param.key]}
                  onChange={onChange}
                  selectOptions={selectOptions[param.key]}
                  selectLoading={selectLoading[param.key] ?? false}
                  disabled={disabled}
                />
              ))}
            </>
          )}
        </Box>
      )}
    </Box>
  );
}

// ─────────────────────────────────────────────────────────────────────
// Row — dispatches to the right control by schema type.
// ─────────────────────────────────────────────────────────────────────
function ConsoleRow({ param, value, onChange, selectOptions, selectLoading, disabled }) {
  const isOverride =
    value !== undefined &&
    value !== null &&
    value !== '' &&
    String(value) !== String(param.default);

  const reset = () => {
    if (disabled) return;
    if (param.default !== undefined) onChange(param.key, param.default);
  };

  return (
    <Box
      sx={{
        display: 'grid',
        gridTemplateColumns: '36% 1fr 14px',
        alignItems: 'center',
        columnGap: 1.5,
        py: '6px',
        borderBottom: `1px dashed ${T.divider}`,
        opacity: disabled ? 0.55 : 1,
        pointerEvents: disabled ? 'none' : 'auto',
      }}
    >
      {/* parameter name column */}
      <Box
        sx={{
          pl: 0,
          display: 'flex',
          alignItems: 'center',
          gap: '4px',
          overflow: 'hidden',
        }}
      >
        <Box
          sx={{
            fontFamily: T.fontMono,
            fontSize: '0.875rem',
            color: T.textSecondary,
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            whiteSpace: 'nowrap',
            flex: 1,
          }}
        >
          {(param.label || param.key)}
        </Box>
        {param.help && (
          <Tooltip title={param.help} placement="top" arrow>
            <InfoOutlinedIcon sx={{ fontSize: 12, color: T.textFaint, flexShrink: 0, cursor: 'default' }} />
          </Tooltip>
        )}
      </Box>

      {/* control column */}
      <Box sx={{ minWidth: 0 }}>
        <ConsoleControl
          param={param}
          value={value}
          onChange={(v) => onChange(param.key, v)}
          selectOptions={selectOptions}
          selectLoading={selectLoading}
        />
      </Box>

      {/* override-dot gutter — click to reset just this row */}
      <Box
        role={isOverride ? 'button' : undefined}
        tabIndex={isOverride ? 0 : -1}
        title={isOverride ? `Reset to ${formatValue(param, param.default)}` : ''}
        onClick={isOverride ? reset : undefined}
        onKeyDown={(e) => {
          if (isOverride && (e.key === 'Enter' || e.key === ' ')) {
            e.preventDefault();
            reset();
          }
        }}
        sx={{
          width: 8,
          height: 8,
          borderRadius: '999px',
          justifySelf: 'center',
          bgcolor: isOverride ? T.accent : 'transparent',
          border: isOverride ? 'none' : `1px solid ${T.border}`,
          cursor: isOverride ? 'pointer' : 'default',
          transition: 'background-color 0.12s',
          '&:hover': isOverride ? { bgcolor: T.accentHover } : undefined,
        }}
      />
    </Box>
  );
}

// ─────────────────────────────────────────────────────────────────────
// Control dispatch — picks the right input style by schema type.
// ─────────────────────────────────────────────────────────────────────
function ConsoleControl({ param, value, onChange, selectOptions, selectLoading }) {
  // Selects ── inline options (param.options) render as a segmented picker
  // when the list is short, MUI Select when long. External options
  // (selectOptions[key]) delegate to SearchableModelSelect to preserve the
  // previous component's model-picker behaviour.
  if (param.type === 'select') {
    const inlineOptions = param.options ?? null;
    const externalOpts = selectOptions ?? [];
    const currentValue = value ?? param.default ?? '';

    if (inlineOptions == null && externalOpts.length > 0) {
      return (
        <Box sx={{ '& .MuiOutlinedInput-root': { fontSize: '0.875rem' } }}>
          <SearchableModelSelect
            label=""
            value={currentValue}
            onChange={(val) => onChange(val)}
            options={externalOpts}
            loading={selectLoading}
            placeholder={param.default ? String(param.default) : 'Default model'}
          />
        </Box>
      );
    }

    // Short inline list (≤4 options) → segmented control.
    if (inlineOptions && inlineOptions.length <= 4) {
      return <Segmented options={inlineOptions} value={currentValue} onChange={onChange} />;
    }

    // Longer inline list → MUI Select styled to match the dense row.
    return (
      <FormControl size="small" fullWidth disabled={selectLoading}>
        <Select
          value={currentValue}
          onChange={(e) => onChange(e.target.value)}
          IconComponent={KeyboardArrowDownIcon}
          startAdornment={
            selectLoading ? <CircularProgress size={12} sx={{ mr: 1 }} /> : null
          }
          sx={{
            fontFamily: T.fontMono,
            fontSize: '0.875rem',
            '& .MuiOutlinedInput-input': { py: '4px', px: '8px' },
            '& .MuiSelect-icon': { color: T.textFaint },
          }}
        >
          {(inlineOptions ?? []).map((opt) => (
            <MenuItem key={opt} value={opt} sx={{ fontFamily: T.fontMono, fontSize: '0.875rem' }}>
              {opt}
            </MenuItem>
          ))}
        </Select>
      </FormControl>
    );
  }

  if (param.type === 'boolean') {
    const raw = value;
    const checked = raw !== undefined ? raw === true || raw === 'true' : Boolean(param.default);
    return <Rocker checked={checked} onChange={(b) => onChange(b)} />;
  }

  if (param.min != null && param.max != null) {
    return <BarSlider param={param} value={value} onChange={onChange} />;
  }

  // Unbounded number → simple monospace input.
  return <NumberInput param={param} value={value} onChange={onChange} />;
}

// ─────────────────────────────────────────────────────────────────────
// BarSlider — 16 unicode cells over a real <input type=range> for full
// keyboard + a11y support. The native input lives invisibly above the
// visual cells so click + drag + arrow keys all work.
// ─────────────────────────────────────────────────────────────────────
function BarSlider({ param, value, onChange }) {
  const v = Number(value ?? param.default ?? param.min);
  const clamped = Math.max(param.min, Math.min(param.max, isFinite(v) ? v : param.min));
  const pct = (clamped - param.min) / (param.max - param.min);
  const cells = 16;
  const filled = Math.round(pct * cells);
  const isInt = Number.isInteger(param.min) && Number.isInteger(param.max);
  const inputId = useId();

  return (
    <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.25 }}>
      <Box sx={{ flex: 1, position: 'relative', height: 16, display: 'flex', alignItems: 'center' }}>
        {/* Visual cells — decorative; the real control is the input below */}
        <Box sx={{ display: 'flex', width: '100%', gap: '2px', pointerEvents: 'none' }}>
          {Array.from({ length: cells }).map((_, i) => (
            <Box
              key={i}
              sx={{
                flex: 1,
                height: '2px',
                borderRadius: '1px',
                bgcolor: i < filled ? T.accent : T.borderStrong,
                opacity: i < filled ? 1 : 0.45,
              }}
            />
          ))}
        </Box>
        {/* Real slider — invisible but functional. Hugs the cell row. */}
        <Box
          component="input"
          id={inputId}
          type="range"
          min={param.min}
          max={param.max}
          step={param.step || (isInt ? 1 : (param.max - param.min) / 100)}
          value={clamped}
          onChange={(e) => {
            const n = Number(e.target.value);
            onChange(isInt ? String(Math.round(n)) : String(n));
          }}
          sx={{
            position: 'absolute',
            inset: 0,
            width: '100%',
            height: '100%',
            opacity: 0,
            cursor: 'ew-resize',
            margin: 0,
            // Wider hit area for keyboard focus ring
            '&:focus-visible + .console-focus-ring': {
              outline: `2px solid ${T.accent}`,
              outlineOffset: 2,
              borderRadius: '2px',
            },
          }}
          aria-label={param.label || param.key}
        />
        <Box className="console-focus-ring" sx={{ position: 'absolute', inset: 0, pointerEvents: 'none' }} />
      </Box>
      <Box
        sx={{
          fontFamily: T.fontMono,
          fontSize: '0.875rem',
          color: T.textPrimary,
          minWidth: 56,
          textAlign: 'right',
          fontVariantNumeric: 'tabular-nums',
        }}
      >
        {formatValue(param, clamped)}
      </Box>
    </Box>
  );
}

// ─────────────────────────────────────────────────────────────────────
// Segmented — short inline-options picker (≤4 options).
// ─────────────────────────────────────────────────────────────────────
function Segmented({ options, value, onChange }) {
  return (
    <Box sx={{ display: 'flex', gap: '2px' }}>
      {options.map((opt) => {
        const active = value === opt;
        return (
          <Box
            key={opt}
            component="button"
            type="button"
            onClick={() => onChange(opt)}
            sx={{
              all: 'unset',
              flex: '0 1 auto',
              px: '8px',
              py: '2px',
              cursor: 'pointer',
              border: `1px solid ${active ? T.accent : T.border}`,
              borderRadius: '3px',
              bgcolor: active ? T.accentBg : T.surface,
              color: active ? T.accent : T.textSecondary,
              fontFamily: T.fontMono,
              fontSize: '0.875rem',
              fontWeight: active ? 600 : 400,
              textAlign: 'center',
              '&:hover': { borderColor: T.borderStrong },
            }}
          >
            {opt}
          </Box>
        );
      })}
    </Box>
  );
}

// ─────────────────────────────────────────────────────────────────────
// Rocker — compact ON/OFF physical-looking switch (kept narrow so the row
// stays on a single line at any panel width).
// ─────────────────────────────────────────────────────────────────────
function Rocker({ checked, onChange }) {
  return (
    <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
      <Box
        component="button"
        type="button"
        role="switch"
        aria-checked={checked}
        onClick={() => onChange(!checked)}
        sx={{
          all: 'unset',
          position: 'relative',
          width: 28,
          height: 14,
          borderRadius: '999px',
          bgcolor: checked ? T.accent : T.surfaceSunk,
          border: `1px solid ${checked ? T.accent : T.border}`,
          cursor: 'pointer',
          transition: 'background-color 0.15s, border-color 0.15s',
          '&:focus-visible': { outline: `2px solid ${T.accent}`, outlineOffset: 2 },
        }}
      >
        <Box
          sx={{
            position: 'absolute',
            top: '1px',
            left: checked ? '14px' : '1px',
            width: 10,
            height: 10,
            bgcolor: T.surface,
            borderRadius: '999px',
            transition: 'left 0.15s',
            boxShadow: '0 1px 2px rgba(26,26,20,0.18)',
          }}
        />
      </Box>
      <Box
        sx={{
          fontFamily: T.fontMono,
          fontSize: '0.875rem',
          color: T.textPrimary,
          minWidth: 24,
        }}
      >
        {checked ? 'on' : 'off'}
      </Box>
    </Box>
  );
}

// ─────────────────────────────────────────────────────────────────────
// NumberInput — unbounded number (no min/max in schema).
// ─────────────────────────────────────────────────────────────────────
function NumberInput({ param, value, onChange }) {
  return (
    <Box
      component="input"
      type="number"
      value={value ?? ''}
      onChange={(e) => onChange(e.target.value)}
      placeholder={param.default !== undefined ? String(param.default) : ''}
      min={param.min}
      max={param.max}
      sx={{
        width: '100%',
        fontFamily: T.fontMono,
        fontSize: '0.875rem',
        py: '4px',
        px: '8px',
        bgcolor: T.surface,
        color: T.textPrimary,
        border: `1px solid ${T.border}`,
        borderRadius: '3px',
        outline: 'none',
        '&:focus': { borderColor: T.accent },
      }}
    />
  );
}

// ─────────────────────────────────────────────────────────────────────
// Value formatter for the right-hand readout + reset titles.
// ─────────────────────────────────────────────────────────────────────
function formatValue(param, v) {
  if (param.type === 'boolean') return v ? 'on' : 'off';
  if (v == null || v === '') return '—';
  const n = Number(v);
  if (Number.isNaN(n)) return String(v);
  if (Number.isInteger(param.min) && Number.isInteger(param.max)) {
    return Math.round(n).toLocaleString();
  }
  return n.toFixed(2);
}

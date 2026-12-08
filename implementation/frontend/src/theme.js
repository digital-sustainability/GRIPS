// Paper — clean, flat, editorial. Warm cream surfaces, sage accent, 1px borders, 4px radius.
// Drop-in replacement for the previous theme.js. Same export shape — only design tokens changed.

import { createTheme } from '@mui/material/styles';

// ─────────────────────────────────────────────────────────────────
// Design tokens
// ─────────────────────────────────────────────────────────────────
const TOKENS = {
  // Surfaces
  bg:           '#F4F1EA',  // page background — warm cream
  surface:      '#FBF9F3',  // card / paper
  surfaceAlt:   '#F7F4EC',  // hover / table header / subtle fill
  surfaceSunk:  '#EFEBE0',  // recessed wells

  // Lines
  border:       '#E0DACA',
  borderStrong: '#C7BFAB',
  divider:      '#E5DFD0',

  // Text
  textPrimary:  '#1A1A14',
  textSecondary:'#6A6358',
  textFaint:    '#948C7E',
  textOnAccent: '#FBF9F3',

  // Accents
  accent:       '#4F7A5C',  // muted forest — single accent
  accentHover:  '#3D6149',
  accentBg:     '#E8EFE8',

  // Semantic
  success:      '#4F7A5C',
  successBg:    '#E8EFE8',
  warning:      '#A86F23',
  warningBg:    '#F2E7D2',
  error:        '#B04A2F',
  errorBg:      '#F2DDD3',
  info:         '#3A6A8A',
  infoBg:       '#E1ECF1',

  // Typography
  fontSans:     "'Inter Tight', -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif",
  fontMono:     "'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace",

  radius:       4,
};

// Expose tokens so non-MUI styling (recharts, raw SVG, inline styles) can pull
// the same palette without re-deriving it.
export const tokens = TOKENS;

// ─────────────────────────────────────────────────────────────────
// MUI theme
// ─────────────────────────────────────────────────────────────────
const theme = createTheme({
  palette: {
    mode: 'light',
    primary: {
      main:         TOKENS.accent,
      light:        '#7BA188',
      dark:         TOKENS.accentHover,
      contrastText: TOKENS.textOnAccent,
    },
    // "secondary" is widely used in this codebase for headings/section labels
    // (e.g. `color="secondary.main"`). In Paper, those should read as
    // neutral dark text rather than a coloured accent.
    secondary: {
      main:         TOKENS.textPrimary,
      light:        TOKENS.textSecondary,
      dark:         '#000',
      contrastText: TOKENS.surface,
    },
    accent: {
      main:         TOKENS.accent,
      light:        '#7BA188',
      dark:         TOKENS.accentHover,
      contrastText: TOKENS.textOnAccent,
    },
    success: { main: TOKENS.success, light: '#7BA188', dark: '#3D6149', contrastText: '#fff' },
    warning: { main: TOKENS.warning, light: '#C99357', dark: '#7E4F17', contrastText: '#fff' },
    error:   { main: TOKENS.error,   light: '#C97561', dark: '#7E3320', contrastText: '#fff' },
    info:    { main: TOKENS.info,    light: '#6F94B0', dark: '#284A61', contrastText: '#fff' },

    background: {
      default: TOKENS.bg,
      paper:   TOKENS.surface,
    },
    text: {
      primary:   TOKENS.textPrimary,
      secondary: TOKENS.textSecondary,
      disabled:  TOKENS.textFaint,
    },
    divider: TOKENS.divider,
    action: {
      hover:           TOKENS.surfaceAlt,
      selected:        TOKENS.accentBg,
      disabledBackground: TOKENS.surfaceSunk,
    },
    grey: {
      50:  '#FAF8F2',
      100: TOKENS.surfaceAlt,
      200: TOKENS.surfaceSunk,
      300: TOKENS.border,
      400: TOKENS.borderStrong,
      500: TOKENS.textFaint,
      600: TOKENS.textSecondary,
      700: '#4A453C',
      800: '#2A2620',
      900: TOKENS.textPrimary,
    },
  },

  shape: { borderRadius: TOKENS.radius },

  // Flat — no shadows. Replace the entire elevation scale with `none`.
  shadows: Array(25).fill('none'),

  typography: {
    fontFamily: TOKENS.fontSans,
    fontSize:   16,
    htmlFontSize: 16,
    h1: { fontWeight: 600, fontSize: '2.25rem', letterSpacing: '-0.02em', lineHeight: 1.15 },
    h2: { fontWeight: 600, fontSize: '1.75rem', letterSpacing: '-0.02em', lineHeight: 1.2 },
    h3: { fontWeight: 600, fontSize: '1.5rem',  letterSpacing: '-0.015em', lineHeight: 1.25 },
    h4: { fontWeight: 600, fontSize: '1.25rem', letterSpacing: '-0.01em', lineHeight: 1.3 },
    h5: { fontWeight: 600, fontSize: '1.125rem', lineHeight: 1.35 },
    // h6 is heavily used for section labels in this codebase. Tame it.
    h6: {
      fontWeight: 600,
      fontSize:   '1rem',
      lineHeight: 1.4,
      letterSpacing: 0,
      textTransform: 'none',
    },
    subtitle1: { fontWeight: 500, fontSize: '1rem', lineHeight: 1.4 },
    subtitle2: { fontWeight: 500, fontSize: '1rem', lineHeight: 1.4 },
    body1:     { fontSize: '1rem', lineHeight: 1.5 },
    body2:     { fontSize: '1rem', lineHeight: 1.5 },
    caption:   { fontSize: '0.75rem',  lineHeight: 1.4, color: TOKENS.textSecondary },
    overline:  { fontSize: '0.6875rem', fontWeight: 600, letterSpacing: '0.06em', textTransform: 'uppercase', lineHeight: 1.4 },
    button:    { textTransform: 'none', fontWeight: 500, letterSpacing: 0 },
  },

  // ───── Component overrides ─────────────────────────────────────
  components: {
    MuiCssBaseline: {
      styleOverrides: {
        html: {
          fontSize: '16px',
        },
        'html, body': {
          backgroundColor: TOKENS.bg,
          color: TOKENS.textPrimary,
          fontFeatureSettings: '"ss01", "cv11"',
          WebkitFontSmoothing: 'antialiased',
        },
        '*::selection': { background: TOKENS.accentBg, color: TOKENS.accent },
      },
    },

    MuiPaper: {
      defaultProps: { elevation: 0 },
      styleOverrides: {
        root: {
          backgroundImage: 'none',
          backgroundColor: TOKENS.surface,
          border: `1px solid ${TOKENS.border}`,
          borderRadius: TOKENS.radius,
        },
        outlined: { borderColor: TOKENS.border },
      },
    },

    MuiCard: {
      defaultProps: { elevation: 0, variant: 'outlined' },
      styleOverrides: {
        root: {
          backgroundColor: TOKENS.surface,
          border: `1px solid ${TOKENS.border}`,
          borderRadius: TOKENS.radius,
          boxShadow: 'none',
        },
      },
    },

    MuiCardContent: {
      styleOverrides: { root: { '&:last-child': { paddingBottom: 16 } } },
    },

    MuiAppBar: {
      defaultProps: { color: 'inherit', elevation: 0 },
      styleOverrides: {
        root: {
          backgroundColor: TOKENS.surface,
          color: TOKENS.textPrimary,
          borderBottom: `1px solid ${TOKENS.border}`,
          boxShadow: 'none',
        },
      },
    },

    MuiToolbar: {
      styleOverrides: { root: { minHeight: 52, '@media (min-width:600px)': { minHeight: 52 } } },
    },

    MuiButton: {
      defaultProps: { disableElevation: true, disableRipple: false },
      styleOverrides: {
        root: {
          boxShadow: 'none',
          borderRadius: TOKENS.radius,
          fontWeight: 500,
          letterSpacing: 0,
          textTransform: 'none',
          paddingInline: 12,
          paddingBlock: 5,
          minHeight: 30,
          fontSize: '1rem',
          '&:hover': { boxShadow: 'none' },
        },
        sizeSmall: { paddingInline: 8, paddingBlock: 3, minHeight: 26, fontSize: '0.875rem' },
        sizeLarge: { paddingInline: 14, paddingBlock: 8, minHeight: 36, fontSize: '1rem' },
        contained: {
          backgroundColor: TOKENS.accent,
          color: TOKENS.textOnAccent,
          border: `1px solid ${TOKENS.accent}`,
          '&:hover': { backgroundColor: TOKENS.accentHover, borderColor: TOKENS.accentHover },
        },
        outlined: {
          borderColor: TOKENS.border,
          color: TOKENS.textPrimary,
          backgroundColor: TOKENS.surface,
          '&:hover': { backgroundColor: TOKENS.surfaceAlt, borderColor: TOKENS.borderStrong },
        },
        text: {
          color: TOKENS.textPrimary,
          '&:hover': { backgroundColor: TOKENS.surfaceAlt },
        },
      },
      variants: [
        // Restore the accent-coloured variants the existing codebase declares.
        { props: { variant: 'contained', color: 'accent' },
          style: { backgroundColor: TOKENS.accent, color: TOKENS.textOnAccent,
            '&:hover': { backgroundColor: TOKENS.accentHover } } },
        { props: { variant: 'outlined', color: 'accent' },
          style: { borderColor: TOKENS.accent, color: TOKENS.accent,
            '&:hover': { borderColor: TOKENS.accentHover, backgroundColor: TOKENS.accentBg } } },
        { props: { variant: 'text', color: 'accent' },
          style: { color: TOKENS.accent, '&:hover': { backgroundColor: TOKENS.accentBg } } },

        // Coloured *outlined* buttons: hairline border in the semantic colour,
        // ink stays dark for readability, soft tinted hover.
        { props: { variant: 'outlined', color: 'success' },
          style: { borderColor: TOKENS.success, color: TOKENS.success,
            '&:hover': { backgroundColor: TOKENS.successBg, borderColor: TOKENS.success } } },
        { props: { variant: 'outlined', color: 'warning' },
          style: { borderColor: TOKENS.warning, color: TOKENS.warning,
            '&:hover': { backgroundColor: TOKENS.warningBg, borderColor: TOKENS.warning } } },
        { props: { variant: 'outlined', color: 'error' },
          style: { borderColor: TOKENS.error, color: TOKENS.error,
            '&:hover': { backgroundColor: TOKENS.errorBg, borderColor: TOKENS.error } } },
        { props: { variant: 'outlined', color: 'info' },
          style: { borderColor: TOKENS.info, color: TOKENS.info,
            '&:hover': { backgroundColor: TOKENS.infoBg, borderColor: TOKENS.info } } },
        { props: { variant: 'outlined', color: 'secondary' },
          style: { borderColor: TOKENS.borderStrong, color: TOKENS.textPrimary,
            '&:hover': { backgroundColor: TOKENS.surfaceAlt } } },
        { props: { variant: 'outlined', color: 'primary' },
          style: { borderColor: TOKENS.accent, color: TOKENS.accent,
            '&:hover': { backgroundColor: TOKENS.accentBg, borderColor: TOKENS.accent } } },

        // Contained semantic variants
        { props: { variant: 'contained', color: 'success' },
          style: { backgroundColor: TOKENS.success, color: '#fff',
            '&:hover': { backgroundColor: TOKENS.accentHover } } },
        { props: { variant: 'contained', color: 'error' },
          style: { backgroundColor: TOKENS.error, color: '#fff',
            '&:hover': { backgroundColor: '#923D27' } } },
      ],
    },

    MuiIconButton: {
      styleOverrides: {
        root: {
          borderRadius: TOKENS.radius,
          color: TOKENS.textSecondary,
          '&:hover': { backgroundColor: TOKENS.surfaceAlt, color: TOKENS.textPrimary },
        },
      },
    },

    MuiOutlinedInput: {
      styleOverrides: {
        root: {
          backgroundColor: TOKENS.surface,
          borderRadius: TOKENS.radius,
          fontSize: '1rem',
          '& .MuiOutlinedInput-notchedOutline': { borderColor: TOKENS.border },
          '&:hover .MuiOutlinedInput-notchedOutline': { borderColor: TOKENS.borderStrong },
          '&.Mui-focused .MuiOutlinedInput-notchedOutline': { borderColor: TOKENS.accent, borderWidth: 1 },
          '&.Mui-disabled': { backgroundColor: TOKENS.surfaceAlt },
        },
        input: { padding: '8px 12px' },
        inputSizeSmall: { padding: '6px 10px' },
      },
    },

    MuiInputLabel: {
      styleOverrides: {
        root: {
          color: TOKENS.textSecondary,
          fontSize: '1rem',
          '&.Mui-focused': { color: TOKENS.accent },
        },
        outlined: {
          transform: 'translate(12px, 9px) scale(1)',
          // Higher specificity (outlined + shrink) ensures floating label always
          // wins over the resting-position transform when the input has a value.
          '&.MuiInputLabel-shrink': { transform: 'translate(12px, -8px) scale(0.85)' },
        },
        shrink: { transform: 'translate(12px, -8px) scale(0.85)' },
      },
    },

    MuiTextField: {
      defaultProps: { size: 'small', variant: 'outlined' },
    },

    MuiFormControl: {
      defaultProps: { size: 'small' },
    },

    MuiSelect: {
      defaultProps: { size: 'small' },
    },

    MuiChip: {
      styleOverrides: {
        root: {
          borderRadius: TOKENS.radius,
          fontWeight: 500,
          fontSize: '0.875rem',
          height: 24,
          backgroundColor: TOKENS.surfaceAlt,
          color: TOKENS.textSecondary,
          border: `1px solid ${TOKENS.border}`,
        },
        sizeSmall: { height: 22, fontSize: '0.875rem' },
        outlined: { backgroundColor: TOKENS.surface },
        // Coloured filled chips: tinted bg + darkened text to meet WCAG AA 4.5:1.
        colorPrimary:   { backgroundColor: TOKENS.accentBg,  color: TOKENS.accentHover,  borderColor: TOKENS.accentBg },
        colorSuccess:   { backgroundColor: TOKENS.successBg, color: '#3D6149',            borderColor: TOKENS.successBg },
        colorWarning:   { backgroundColor: TOKENS.warningBg, color: '#7E4F17',            borderColor: TOKENS.warningBg },
        colorError:     { backgroundColor: TOKENS.errorBg,   color: '#7E3320',            borderColor: TOKENS.errorBg },
        colorInfo:      { backgroundColor: TOKENS.infoBg,    color: '#284A61',            borderColor: TOKENS.infoBg },
        colorSecondary: { backgroundColor: TOKENS.surfaceAlt, color: TOKENS.textPrimary, borderColor: TOKENS.border },
      },
    },

    MuiAlert: {
      styleOverrides: {
        root: {
          borderRadius: TOKENS.radius,
          border: '1px solid',
          padding: '6px 12px',
          fontSize: '1rem',
        },
        standardError:   { backgroundColor: TOKENS.errorBg,   color: '#7E3320', borderColor: '#E5C6BC' },
        standardWarning: { backgroundColor: TOKENS.warningBg, color: '#7E4F17', borderColor: '#E2D2B0' },
        standardSuccess: { backgroundColor: TOKENS.successBg, color: '#3D6149', borderColor: '#C9D8C9' },
        standardInfo:    { backgroundColor: TOKENS.infoBg,    color: '#284A61', borderColor: '#C8D7DF' },
        filledError:   { backgroundColor: TOKENS.error,   color: '#fff', borderColor: TOKENS.error },
        filledWarning: { backgroundColor: TOKENS.warning, color: '#fff', borderColor: TOKENS.warning },
        filledSuccess: { backgroundColor: TOKENS.success, color: '#fff', borderColor: TOKENS.success },
        filledInfo:    { backgroundColor: TOKENS.info,    color: '#fff', borderColor: TOKENS.info },
      },
    },

    MuiDivider: {
      styleOverrides: { root: { borderColor: TOKENS.divider } },
    },

    MuiTable: {
      styleOverrides: { root: { fontSize: '1rem' } },
    },
    MuiTableCell: {
      styleOverrides: {
        root: {
          borderBottom: `1px solid ${TOKENS.border}`,
          padding: '8px 12px',
          fontSize: '1rem',
          color: TOKENS.textPrimary,
        },
        head: {
          backgroundColor: TOKENS.surfaceAlt,
          color: TOKENS.textSecondary,
          fontWeight: 600,
          fontSize: '0.75rem',
          letterSpacing: '0.04em',
          textTransform: 'uppercase',
          padding: '8px 12px',
        },
        sizeSmall: { padding: '6px 10px' },
      },
    },
    MuiTableRow: {
      styleOverrides: {
        root: {
          '&:hover': { backgroundColor: TOKENS.surfaceAlt },
          '&.Mui-selected, &.Mui-selected:hover': { backgroundColor: TOKENS.accentBg },
        },
      },
    },
    MuiTableContainer: {
      styleOverrides: {
        root: { border: 'none', boxShadow: 'none' },
      },
    },

    MuiDialog: {
      styleOverrides: {
        paper: {
          backgroundColor: TOKENS.surface,
          border: `1px solid ${TOKENS.border}`,
          borderRadius: TOKENS.radius,
          boxShadow: '0 8px 40px rgba(26,26,20,0.10)',
        },
      },
    },
    MuiDialogTitle: {
      styleOverrides: {
        root: ({ theme }) => ({
          paddingTop: theme.spacing(2.5),
          paddingBottom: theme.spacing(1),
          fontWeight: 600,
          fontSize: '1rem',
          color: TOKENS.textPrimary,
        }),
      },
    },
    MuiDialogContent: {
      styleOverrides: { root: { borderColor: TOKENS.divider } },
    },

    MuiDrawer: {
      styleOverrides: {
        paper: { backgroundColor: TOKENS.surface, borderColor: TOKENS.border, backgroundImage: 'none' },
      },
    },

    MuiListItemButton: {
      styleOverrides: {
        root: {
          borderRadius: TOKENS.radius,
          margin: '2px 6px',
          padding: '6px 10px',
          '&:hover': { backgroundColor: TOKENS.surfaceAlt },
          '&.Mui-selected': {
            backgroundColor: TOKENS.accentBg,
            color: TOKENS.accent,
            '&:hover': { backgroundColor: TOKENS.accentBg },
          },
        },
      },
    },

    MuiLinearProgress: {
      styleOverrides: {
        root: { height: 4, borderRadius: 2, backgroundColor: TOKENS.surfaceSunk },
        bar:  { backgroundColor: TOKENS.accent, borderRadius: 2 },
      },
    },

    MuiTabs: {
      styleOverrides: {
        root: { minHeight: 36, borderBottom: `1px solid ${TOKENS.border}` },
        indicator: { height: 2, backgroundColor: TOKENS.accent },
      },
    },
    MuiTab: {
      styleOverrides: {
        root: {
          minHeight: 36,
          padding: '8px 14px',
          fontWeight: 500,
          fontSize: '1rem',
          textTransform: 'none',
          color: TOKENS.textSecondary,
          '&.Mui-selected': { color: TOKENS.textPrimary },
        },
      },
    },

    MuiAccordion: {
      styleOverrides: {
        root: {
          backgroundColor: TOKENS.surface,
          border: `1px solid ${TOKENS.border}`,
          borderRadius: TOKENS.radius,
          boxShadow: 'none',
          '&:before': { display: 'none' },
        },
      },
    },
    MuiAccordionSummary: {
      styleOverrides: {
        root: {
          minHeight: 40,
          padding: '0 14px',
          '&.Mui-expanded': { minHeight: 40 },
        },
        content: { margin: '10px 0', '&.Mui-expanded': { margin: '10px 0' } },
      },
    },

    MuiSwitch: {
      styleOverrides: {
        root: { padding: 7 },
        switchBase: {
          '&.Mui-checked': { color: '#fff' },
          '&.Mui-checked + .MuiSwitch-track': { backgroundColor: TOKENS.accent, opacity: 1 },
        },
        track: { backgroundColor: TOKENS.borderStrong, opacity: 1, borderRadius: 999 },
      },
    },

    MuiCircularProgress: {
      styleOverrides: { root: { color: TOKENS.accent } },
    },

    MuiTooltip: {
      styleOverrides: {
        tooltip: {
          backgroundColor: TOKENS.textPrimary,
          color: TOKENS.surface,
          fontSize: '0.6875rem',
          fontWeight: 500,
          padding: '4px 8px',
          borderRadius: TOKENS.radius,
        },
        arrow: { color: TOKENS.textPrimary },
      },
    },

    MuiSlider: {
      styleOverrides: {
        root: { color: TOKENS.accent, height: 4 },
        rail:  { backgroundColor: TOKENS.surfaceSunk, opacity: 1 },
        track: { backgroundColor: TOKENS.accent, border: 'none' },
        thumb: {
          width: 14, height: 14,
          backgroundColor: TOKENS.surface,
          border: `1.5px solid ${TOKENS.accent}`,
          '&:hover, &.Mui-focusVisible': { boxShadow: `0 0 0 6px ${TOKENS.accentBg}` },
        },
      },
    },

    MuiMenuItem: {
      styleOverrides: {
        root: {
          fontSize: '1rem',
          minHeight: 32,
          '&:hover': { backgroundColor: TOKENS.surfaceAlt },
          '&.Mui-selected, &.Mui-selected:hover': { backgroundColor: TOKENS.accentBg, color: TOKENS.accent },
        },
      },
    },

    // Restore elevation shadow for floating surfaces (Menu, Popover, Select dropdown)
    // so they visually lift off the cream background. The global shadows array is
    // intentionally flat; these overrides are the targeted exceptions.
    MuiPopover: {
      styleOverrides: {
        paper: { boxShadow: '0 4px 20px rgba(26,26,20,0.10)' },
      },
    },
    MuiMenu: {
      styleOverrides: {
        paper: { boxShadow: '0 4px 20px rgba(26,26,20,0.10)' },
      },
    },
    MuiAutocomplete: {
      styleOverrides: {
        listbox: { boxShadow: '0 4px 20px rgba(26,26,20,0.10)' },
        paper:   { boxShadow: '0 4px 20px rgba(26,26,20,0.10)' },
      },
    },
  },
});

export default theme;

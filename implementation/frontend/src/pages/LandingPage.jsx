import { Box, Stack, Typography } from '@mui/material';
import AppButton from '../components/AppButton';
import { useNavigate } from 'react-router-dom';
import { tokens } from '../theme';

// Decorative grid pattern in the bg (very faint). Pure CSS, no asset.
const gridBgSx = {
  backgroundImage: `
    linear-gradient(${tokens.border} 1px, transparent 1px),
    linear-gradient(90deg, ${tokens.border} 1px, transparent 1px)
  `,
  backgroundSize: '32px 32px',
  backgroundPosition: '-1px -1px',
  opacity: 0.4,
};

function BrandMark() {
  return (
    <Box
      sx={{
        width: 120,
        height: 44,
        borderRadius: 1,
        bgcolor: 'primary.main',
        color: 'primary.contrastText',
        display: 'grid',
        placeItems: 'center',
        fontSize: 22,
        fontWeight: 700,
        letterSpacing: '-0.04em',
      }}
    >
      GRIPS
    </Box>
  );
}

function LandingPage() {
  const navigate = useNavigate();

  return (
    <Box sx={{ minHeight: '100vh', bgcolor: 'background.default', position: 'relative', overflow: 'hidden' }}>
      {/* Faint grid backdrop */}
      <Box sx={{ position: 'absolute', inset: 0, ...gridBgSx, pointerEvents: 'none' }} />
      {/* Soft accent halo */}
      <Box
        sx={{
          position: 'absolute',
          top: '-20%',
          left: '50%',
          transform: 'translateX(-50%)',
          width: 800,
          height: 800,
          borderRadius: '50%',
          background: `radial-gradient(closest-side, ${tokens.accentBg} 0%, transparent 70%)`,
          pointerEvents: 'none',
          opacity: 0.7,
        }}
      />

      {/* Top nav (minimal — just brand + Login) */}
      <Box
        sx={{
          position: 'relative',
          zIndex: 1,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          px: { xs: 3, md: 5 },
          py: 2,
        }}
      >
        <Stack direction="row" alignItems="center" spacing={1.25}>
          <Box sx={{ width: 22, height: 22, bgcolor: 'primary.main', color: 'primary.contrastText', borderRadius: '4px', display: 'grid', placeItems: 'center', fontSize: 12, fontWeight: 700, letterSpacing: '-0.04em' }}>
            G
          </Box>
          <Typography variant="body1" sx={{ fontWeight: 600, letterSpacing: '-0.01em' }}>GRIPS</Typography>
        </Stack>
        <Stack direction="row" spacing={1}>
          <AppButton variant="text" size="small" onClick={() => navigate('/info')}>
            About
          </AppButton>
          <AppButton variant="outlined" color="primary" size="small" onClick={() => navigate('/login')}>
            Sign in
          </AppButton>
        </Stack>
      </Box>

      {/* Hero */}
      <Box
        sx={{
          position: 'relative',
          zIndex: 1,
          maxWidth: 720,
          mx: 'auto',
          px: 3,
          pt: { xs: 6, md: 10 },
          pb: 8,
          textAlign: 'center',
        }}
      >
        <Stack spacing={3} alignItems="center">
          <BrandMark />

          <Box>
            <Typography sx={{
              fontSize: '0.6875rem',
              fontWeight: 600,
              color: 'text.secondary',
              letterSpacing: '0.08em',
              mb: 2,
            }}>
              Grounded Retrieval in Procurement Sustainability
            </Typography>
            <Typography
              component="h1"
              sx={{
                fontSize: { xs: 32, md: 44 },
                fontWeight: 600,
                letterSpacing: '-0.025em',
                lineHeight: 1.05,
                color: 'text.primary',
                textWrap: 'balance',
              }}
            >
              RAG-based criteria generation for{' '}
              <Box component="span" sx={{ color: 'primary.main' }}>public procurement</Box>.
            </Typography>
            <Typography
              variant="body1"
              sx={{
                color: 'text.secondary',
                mt: 2,
                maxWidth: 540,
                mx: 'auto',
                textWrap: 'pretty',
                lineHeight: 1.55,
              }}
            >
              Generate, evaluate, and curate sustainability criteria across Handlungsfelder —
              structured at three ambition levels and grounded in your reference documents.
            </Typography>
          </Box>

          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.25} sx={{ pt: 1 }}>
            <AppButton
              variant="contained"
              color="primary"
              size="large"
              onClick={() => navigate('/login')}
              sx={{ minWidth: 140 }}
            >
              Sign in
            </AppButton>
            <AppButton
              variant="outlined"
              size="large"
              onClick={() => navigate('/info')}
              sx={{ minWidth: 140 }}
            >
              Learn more
            </AppButton>
          </Stack>

          <Typography variant="caption" sx={{ color: 'text.disabled', pt: 3 }}>
            Don't have an account?  Contact your administrator.
          </Typography>
        </Stack>
      </Box>

      {/* Capabilities strip */}
      <Box sx={{ position: 'relative', zIndex: 1, maxWidth: 1000, mx: 'auto', px: 3, pb: 8 }}>
        <Box
          sx={{
            display: 'grid',
            gridTemplateColumns: { xs: '1fr', md: 'repeat(3, 1fr)' },
            gap: 1.5,
          }}
        >
          {[
            ['RAG-grounded', 'Criteria derived from your own reference PDFs and sector documents.'],
            ['Three ambition levels', 'Every criterion produced at Basis, Gute Praxis, and Vorbild.'],
            ['Evaluated end-to-end', 'LLM-judged scores plus lexical and similarity metrics.'],
          ].map(([title, body]) => (
            <Box
              key={title}
              sx={{
                p: 2,
                border: 1,
                borderColor: 'divider',
                borderRadius: 1,
                bgcolor: 'background.paper',
              }}
            >
              <Typography variant="body1" sx={{ fontWeight: 600, mb: 0.5 }}>{title}</Typography>
              <Typography variant="body2" sx={{ color: 'text.secondary', lineHeight: 1.5 }}>
                {body}
              </Typography>
            </Box>
          ))}
        </Box>
      </Box>

      {/* Footer */}
      <Box
        sx={{
          position: 'relative',
          zIndex: 1,
          textAlign: 'center',
          py: 3,
          borderTop: 1,
          borderColor: 'divider',
          fontSize: '0.6875rem',
          color: 'text.disabled',
        }}
      >
        GRIPS · Grounded Retrieval in Procurement Sustainability
      </Box>
    </Box>
  );
}

export default LandingPage;

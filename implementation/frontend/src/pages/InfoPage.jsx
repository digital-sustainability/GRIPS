import { Box, Typography, Stack, Paper } from '@mui/material';
import ArrowBackIcon from '@mui/icons-material/ArrowBack';
import { useNavigate } from 'react-router-dom';
import AppButton from '../components/AppButton';
import { tokens } from '../theme';

const SECTIONS = [
  {
    n: '01',
    title: 'What is GRIPS?',
    body: 'An AI-assisted tool for generating sustainability criteria for public procurement tenders. It combines a retrieval-augmented generation pipeline with domain-specific knowledge to produce structured criteria across Handlungsfelder — covering environmental impact, resource efficiency, and social standards. Every criterion is delivered at three ambition levels (Basis, Gute Praxis, Vorbild).',
  },
  {
    n: '02',
    title: 'How it works',
    body: 'After signing in, pick a sector and an AI model, then choose or configure a prompt template. Optionally upload reference documents that the pipeline will use as additional context. The system streams generated criteria in real time — each row can be accepted, edited, or declined directly in the table. Accepted rows form the final output that feeds into tender documents.',
  },
  {
    n: '03',
    title: 'Evaluation & quality',
    body: 'The Evaluation page scores generated criteria along structural, lexical, and semantic metrics — text-length distributions, ambition-level differentiation, cross-row Jaccard similarity, Handlungsfeld coverage, and LLM-judged scores across four dimensions (Fachlichkeit, Vollständigkeit, Nachweisbarkeit, Sprache & Form).',
  },
];

function InfoPage() {
  const navigate = useNavigate();

  return (
    <Box sx={{ minHeight: '100vh', bgcolor: 'background.default' }}>
      {/* Top bar */}
      <Box
        sx={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          px: { xs: 2, md: 3 },
          py: 2,
          borderBottom: 1,
          borderColor: 'divider',
          bgcolor: 'background.paper',
        }}
      >
        <Stack direction="row" alignItems="center" spacing={2}>
          <AppButton
            variant="text"
            size="small"
            startIcon={<ArrowBackIcon fontSize="small" />}
            onClick={() => navigate('/')}
          >
            Back
          </AppButton>
          <Stack direction="row" alignItems="center" spacing={1.25}>
            <Box sx={{ width: 22, height: 22, bgcolor: 'primary.main', color: 'primary.contrastText', borderRadius: '4px', display: 'grid', placeItems: 'center', fontSize: 12, fontWeight: 700, letterSpacing: '-0.04em' }}>
              G
            </Box>
            <Typography variant="body1" sx={{ fontWeight: 600 }}>GRIPS</Typography>
          </Stack>
        </Stack>
        <AppButton variant="outlined" color="primary" size="small" onClick={() => navigate('/login')}>
          Sign in
        </AppButton>
      </Box>

      <Box sx={{ maxWidth: 720, mx: 'auto', px: { xs: 2, md: 3 }, py: { xs: 4, md: 6 } }}>
        <Stack spacing={6}>
          <Box>
            <Typography variant="overline" sx={{ fontWeight: 600, color: 'text.secondary', mb: 1.5 }}>
              About
            </Typography>
            <Typography component="h1" sx={{ fontSize: { xs: 28, md: 36 }, fontWeight: 600, letterSpacing: '-0.025em', lineHeight: 1.1 }}>
              About GRIPS
            </Typography>
            <Typography variant="body1" sx={{ color: 'text.secondary', mt: 1.5, lineHeight: 1.55, textWrap: 'pretty' }}>
              GRIPS turns reference materials into structured procurement criteria you can
              review, edit, and export. The sections below walk through what it does and how
              the pipeline is wired together.
            </Typography>
          </Box>

          <Stack divider={<Box sx={{ height: 1, bgcolor: 'divider' }} />}>
            {SECTIONS.map((s) => (
              <Box
                key={s.n}
                sx={{
                  py: 4,
                  display: 'grid',
                  gridTemplateColumns: { xs: '1fr', md: '64px 1fr' },
                  gap: { xs: 1.5, md: 4 },
                }}
              >
                <Box>
                  <Typography variant="body2" sx={{ fontFamily: tokens.fontMono, color: 'text.disabled', fontWeight: 500 }}>
                    {s.n}
                  </Typography>
                </Box>
                <Box>
                  <Typography variant="h5" sx={{ fontWeight: 600, letterSpacing: '-0.015em', mb: 1 }}>
                    {s.title}
                  </Typography>
                  <Typography variant="body1" sx={{ color: 'text.secondary', lineHeight: 1.6, textWrap: 'pretty' }}>
                    {s.body}
                  </Typography>
                </Box>
              </Box>
            ))}
          </Stack>

          <Paper variant="outlined" sx={{ p: 3 }}>
            <Stack direction={{ xs: 'column', sm: 'row' }} alignItems={{ xs: 'flex-start', sm: 'center' }} justifyContent="space-between" spacing={2}>
              <Box>
                <Typography variant="body1" sx={{ fontWeight: 600 }}>Ready to start?</Typography>
                <Typography variant="body2" sx={{ color: 'text.secondary', mt: 0.5 }}>
                  Sign in with your existing account to access the dashboard.
                </Typography>
              </Box>
              <Stack direction="row" spacing={1}>
                <AppButton variant="outlined" size="small" onClick={() => navigate('/')}>
                  Home
                </AppButton>
                <AppButton variant="contained" color="primary" size="small" onClick={() => navigate('/login')}>
                  Sign in
                </AppButton>
              </Stack>
            </Stack>
          </Paper>
        </Stack>
      </Box>
    </Box>
  );
}

export default InfoPage;

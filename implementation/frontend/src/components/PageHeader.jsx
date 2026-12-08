import { Box, Stack, Typography } from '@mui/material';

/**
 * PageHeader — breadcrumb + page title + actions strip.
 * Used by every page (Dashboard, GenerateCriteria, Evaluation, AdminDashboard).
 *
 * Props:
 *   breadcrumb — array of strings, last one rendered in primary text
 *   title      — main heading (string or node)
 *   subtitle   — secondary description below the title
 *   actions    — node rendered on the right (buttons, model picker, etc.)
 *   sx         — outer container sx
 */
function PageHeader({ breadcrumb, title, subtitle, actions, sx }) {
  return (
    <Box
      sx={{
        px: { xs: 2, md: 3 },
        pt: 2.5,
        pb: 2,
        borderBottom: 1,
        borderColor: 'divider',
        bgcolor: 'background.paper',
        ...sx,
      }}
    >
      {breadcrumb?.length > 0 && (
        <Box component="nav" aria-label="Breadcrumb" sx={{ mb: 0.75 }}>
          <Stack component="ol" direction="row" spacing={0.75} alignItems="center" sx={{ listStyle: 'none', m: 0, p: 0 }}>
            {breadcrumb.map((c, i) => (
              <Stack component="li" key={i} direction="row" alignItems="center" spacing={0.75}>
                {i > 0 && (
                  <Typography component="span" aria-hidden="true" sx={{ fontSize: '0.875rem', color: 'text.secondary' }}>
                    /
                  </Typography>
                )}
                <Typography
                  component="span"
                  aria-current={i === breadcrumb.length - 1 ? 'page' : undefined}
                  sx={{
                    fontSize: '0.875rem',
                    color: i === breadcrumb.length - 1 ? 'text.primary' : 'text.secondary',
                    fontWeight: i === breadcrumb.length - 1 ? 500 : 400,
                  }}
                >
                  {c}
                </Typography>
              </Stack>
            ))}
          </Stack>
        </Box>
      )}
      <Stack direction={{ xs: 'column', md: 'row' }} spacing={1.5} alignItems="flex-start" justifyContent="space-between">
        <Box sx={{ minWidth: 0, flex: 1 }}>
          <Typography
            component="h1"
            sx={{ fontSize: { xs: 20, md: 22 }, fontWeight: 600, letterSpacing: '-0.02em', lineHeight: 1.15 }}
          >
            {title}
          </Typography>
          {subtitle && (
            <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
              {subtitle}
            </Typography>
          )}
        </Box>
        {actions && (
          <Stack direction="row" spacing={1} sx={{ flexShrink: 0, alignSelf: { xs: 'stretch', md: 'auto' } }}>
            {actions}
          </Stack>
        )}
      </Stack>
    </Box>
  );
}

export default PageHeader;

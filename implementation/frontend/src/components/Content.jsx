import { Box } from '@mui/material';

/**
 * Content — page-body wrapper used by Layout. Same prop surface as before
 * (children, sx, centered). Background is the page bg from theme tokens.
 */
function Content({ children, sx, centered = false }) {
  return (
    <Box
      sx={{
        flexGrow: 1,
        display: 'flex',
        ...(centered && {
          justifyContent: 'center',
          alignItems: 'center',
        }),
        backgroundColor: 'background.default',
        // Header is now 52px tall (was 64). The wrapper just fills the rest.
        minHeight: 'calc(100vh - 52px)',
        ...sx,
      }}
    >
      {children}
    </Box>
  );
}

export default Content;

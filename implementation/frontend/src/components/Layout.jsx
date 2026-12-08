import { Box } from '@mui/material';
import Header from './Header';
import Content from './Content';

/**
 * Layout — page shell. Same props as before:
 *   title         — page title text (rendered by Header, used for brand area)
 *   titleColor    — kept for back-compat (Header now uses theme tokens)
 *   centered      — vertically/horizontally centre the Content children
 *   contentSx     — extra sx for the Content wrapper
 */
function Layout({ children, title, titleColor, centered = false, contentSx }) {
  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', minHeight: '100vh', bgcolor: 'background.default' }}>
      <Header title={title} titleColor={titleColor} />
      <Content centered={centered} sx={contentSx}>
        {children}
      </Content>
    </Box>
  );
}

export default Layout;

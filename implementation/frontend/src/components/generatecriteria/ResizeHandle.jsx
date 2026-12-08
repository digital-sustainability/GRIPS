import { Separator } from 'react-resizable-panels';
import { Box } from '@mui/material';
import DragIndicatorIcon from '@mui/icons-material/DragIndicator';

function ResizeHandle() {
  return (
    <Separator style={{ width: '8px', position: 'relative', zIndex: 10, border: 'none', outline: 'none' }}>
      <Box
        sx={{
          position: 'absolute',
          top: 0,
          left: '50%',
          transform: 'translateX(-50%)',
          width: '8px',
          height: '100%',
          borderRadius: '4px',
          bgcolor: 'divider',
          opacity: 0,
          transition: 'opacity 0.2s',
          cursor: 'col-resize',
          pointerEvents: 'none',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          '[data-separator]:hover &, [data-separator][data-active] &': {
            opacity: 1,
          },
        }}
      >
        <DragIndicatorIcon sx={{ fontSize: 14, color: 'text.secondary', transform: 'rotate(90deg)' }} />
      </Box>
    </Separator>
  );
}

export default ResizeHandle;

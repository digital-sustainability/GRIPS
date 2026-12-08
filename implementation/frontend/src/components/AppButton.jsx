import { Button } from '@mui/material';

/**
 * AppButton — flat 1px-bordered button that fits the Paper visual system.
 *
 * API note: the previous implementation forced `width: 100%` by default,
 * which made every consumer fight back with `maxWidth` overrides. We keep
 * the same exported component name and prop surface, but default to
 * intrinsic width — pass `fullWidth` (or the legacy `sx={{ width: '100%' }}`)
 * when you actually want a stretched button. All previous explicit
 * `sx={{ maxWidth: … }}` calls still work, they just become no-ops.
 */
function AppButton({ sx, variant = 'outlined', ...props }) {
  return (
    <Button
      variant={variant}
      disableElevation
      sx={{
        textTransform: 'none',
        whiteSpace: 'nowrap',
        overflow: 'hidden',
        textOverflow: 'ellipsis',
        alignSelf: 'center',
        ...sx,
      }}
      {...props}
    />
  );
}

export default AppButton;

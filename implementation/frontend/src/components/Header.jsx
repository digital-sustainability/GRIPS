import { useState } from 'react';
import {
  AppBar,
  Toolbar,
  Typography,
  Stack,
  IconButton,
  Drawer,
  List,
  ListItem,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  Box,
  Avatar,
  Divider,
  Menu,
  MenuItem,
} from '@mui/material';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/useAuth';
import DashboardIcon from '@mui/icons-material/Dashboard';
import AdminPanelSettingsIcon from '@mui/icons-material/AdminPanelSettings';
import CreateIcon from '@mui/icons-material/Create';
import AssessmentIcon from '@mui/icons-material/Assessment';
import LogoutIcon from '@mui/icons-material/Logout';
import MenuIcon from '@mui/icons-material/Menu';
import LockIcon from '@mui/icons-material/Lock';
import TwoFactorSetupDialog from './TwoFactorSetupDialog';
import { tokens } from '../theme';

// Brand mark — small sage square with the leading letter.
function BrandMark({ size = 22 }) {
  return (
    <Box
      sx={{
        width: size,
        height: size,
        bgcolor: 'primary.main',
        color: 'primary.contrastText',
        borderRadius: '4px',
        display: 'grid',
        placeItems: 'center',
        fontSize: size <= 22 ? '0.75rem' : '0.8125rem',
        fontWeight: 700,
        letterSpacing: '-0.04em',
        fontFamily: tokens.fontSans,
      }}
    >
      S
    </Box>
  );
}

// Resolve the active nav item from the current pathname so the underline
// follows the route.
const NAV_ITEMS = [
  { label: 'Dashboard',         path: '/dashboard',          icon: <DashboardIcon fontSize="small" /> },
  { label: 'Generate Criteria', path: '/generate-criteria',  icon: <CreateIcon fontSize="small" /> },
  { label: 'Evaluation',        path: '/evaluation',         icon: <AssessmentIcon fontSize="small" /> },
];

function Header({ title = 'GRIPS' /* , titleColor — accepted for back-compat */ }) {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, logout } = useAuth();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [twoFactorDialogOpen, setTwoFactorDialogOpen] = useState(false);
  const [userMenuAnchor, setUserMenuAnchor] = useState(null);

  const handleLogout = () => {
    setUserMenuAnchor(null);
    logout();
    navigate('/');
  };

  const handleNavigate = (path) => {
    if (path === '/generate-criteria') sessionStorage.removeItem('lastAnalysisId');
    navigate(path);
    setMobileMenuOpen(false);
  };

  const navItems = [
    ...NAV_ITEMS,
    ...(user?.is_admin ? [{ label: 'Admin', path: '/admin', icon: <AdminPanelSettingsIcon fontSize="small" /> }] : []),
  ];

  const isActive = (path) => location.pathname.startsWith(path);
  const userInitials = (user?.username || 'U').slice(0, 2).toUpperCase();

  return (
    <>
      <AppBar position="static" elevation={0}>
        <Toolbar sx={{ minHeight: 52, px: { xs: 2, md: 3 }, gap: 3 }}>
          {/* Brand */}
          <Stack
            direction="row"
            alignItems="center"
            spacing={1.25}
            onClick={() => user ? navigate('/dashboard') : navigate('/')}
            sx={{ cursor: 'pointer' }}
          >
            <BrandMark />
            <Typography
              variant="body1"
              sx={{ fontWeight: 600, letterSpacing: '-0.01em', color: 'text.primary' }}
            >
              {title}
            </Typography>
          </Stack>

          {user && (
            <>
              {/* Desktop Navigation */}
              <Stack
                direction="row"
                spacing={0.25}
                sx={{ display: { xs: 'none', md: 'flex' }, ml: 2, alignSelf: 'stretch', alignItems: 'center' }}
              >
                {navItems.map((item) => {
                  const active = isActive(item.path);
                  return (
                    <Box
                      key={item.path}
                      onClick={() => handleNavigate(item.path)}
                      sx={{
                        position: 'relative',
                        display: 'flex',
                        alignItems: 'center',
                        gap: 0.75,
                        px: 1.25,
                        height: 32,
                        borderRadius: 1,
                        cursor: 'pointer',
                        fontSize: '1rem',
                        fontWeight: 500,
                        color: active ? 'text.primary' : 'text.secondary',
                        bgcolor: active ? 'action.hover' : 'transparent',
                        '&:hover': { bgcolor: 'action.hover', color: 'text.primary' },
                        // Underline indicator anchored to the AppBar baseline
                        '&::after': active ? {
                          content: '""',
                          position: 'absolute',
                          left: 8,
                          right: 8,
                          bottom: -10,
                          height: 2,
                          bgcolor: 'primary.main',
                          borderRadius: 1,
                        } : undefined,
                      }}
                    >
                      <Box sx={{ display: 'inline-flex', color: active ? 'primary.main' : 'inherit' }}>
                        {item.icon}
                      </Box>
                      {item.label}
                    </Box>
                  );
                })}
              </Stack>

              {/* Spacer */}
              <Box sx={{ flexGrow: 1 }} />

              {/* Right cluster */}
              <Stack direction="row" alignItems="center" spacing={1} sx={{ display: { xs: 'none', md: 'flex' } }}>
                <IconButton
                  size="small"
                  onClick={() => setTwoFactorDialogOpen(true)}
                  title="Two-Factor Authentication"
                >
                  <LockIcon fontSize="small" />
                </IconButton>
                <Divider orientation="vertical" flexItem sx={{ my: 1, borderColor: 'divider' }} />
                <Box
                  onClick={(e) => setUserMenuAnchor(e.currentTarget)}
                  sx={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 1,
                    cursor: 'pointer',
                    px: 1,
                    py: 0.5,
                    borderRadius: 1,
                    '&:hover': { bgcolor: 'action.hover' },
                  }}
                >
                  <Typography variant="body2" sx={{ color: 'text.secondary', maxWidth: 160, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {user.username}
                  </Typography>
                  <Avatar
                    sx={{
                      width: 24,
                      height: 24,
                      bgcolor: 'action.selected',
                      color: 'primary.main',
                      fontSize: 11,
                      fontWeight: 600,
                    }}
                  >
                    {userInitials}
                  </Avatar>
                </Box>
                <Menu
                  anchorEl={userMenuAnchor}
                  open={Boolean(userMenuAnchor)}
                  onClose={() => setUserMenuAnchor(null)}
                  anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
                  transformOrigin={{ vertical: 'top', horizontal: 'right' }}
                  slotProps={{ paper: { sx: { mt: 0.5, minWidth: 180 } } }}
                >
                  <Box sx={{ px: 1.5, py: 1, borderBottom: 1, borderColor: 'divider' }}>
                    <Typography variant="caption" sx={{ color: 'text.secondary' }}>Signed in as</Typography>
                    <Typography variant="body2" sx={{ fontWeight: 500 }}>{user.username}</Typography>
                  </Box>
                  <MenuItem onClick={() => { setUserMenuAnchor(null); setTwoFactorDialogOpen(true); }}>
                    <LockIcon fontSize="small" sx={{ mr: 1, color: 'text.secondary' }} />
                    Two-Factor Auth
                  </MenuItem>
                  <MenuItem onClick={handleLogout} sx={{ color: 'error.main' }}>
                    <LogoutIcon fontSize="small" sx={{ mr: 1 }} />
                    Logout
                  </MenuItem>
                </Menu>
              </Stack>

              {/* Mobile Menu Button */}
              <IconButton
                edge="end"
                onClick={() => setMobileMenuOpen((v) => !v)}
                sx={{ display: { xs: 'flex', md: 'none' } }}
              >
                <MenuIcon />
              </IconButton>
            </>
          )}
        </Toolbar>
      </AppBar>

      {/* Mobile Drawer */}
      <Drawer anchor="right" open={mobileMenuOpen} onClose={() => setMobileMenuOpen(false)}>
        <Box sx={{ width: 260, pt: 1 }} role="presentation">
          {user && (
            <Box sx={{ px: 2.5, py: 1.5, display: 'flex', alignItems: 'center', gap: 1.25 }}>
              <Avatar sx={{ width: 28, height: 28, bgcolor: 'action.selected', color: 'primary.main', fontSize: 12, fontWeight: 600 }}>
                {userInitials}
              </Avatar>
              <Box>
                <Typography variant="body2" sx={{ fontWeight: 500 }}>{user.username}</Typography>
                <Typography variant="caption" sx={{ color: 'text.secondary' }}>{user.email}</Typography>
              </Box>
            </Box>
          )}
          <Divider />
          <List dense>
            {navItems.map((item) => (
              <ListItem key={item.path} disablePadding>
                <ListItemButton
                  selected={isActive(item.path)}
                  onClick={() => handleNavigate(item.path)}
                >
                  <ListItemIcon sx={{ minWidth: 32, color: 'inherit' }}>{item.icon}</ListItemIcon>
                  <ListItemText primary={item.label} slotProps={{ primary: { sx: { fontSize: '1rem' } } }} />
                </ListItemButton>
              </ListItem>
            ))}
            <Divider sx={{ my: 1 }} />
            <ListItem disablePadding>
              <ListItemButton onClick={() => { setTwoFactorDialogOpen(true); setMobileMenuOpen(false); }}>
                <ListItemIcon sx={{ minWidth: 32 }}><LockIcon fontSize="small" /></ListItemIcon>
                <ListItemText primary="Two-Factor Auth" slotProps={{ primary: { sx: { fontSize: '1rem' } } }} />
              </ListItemButton>
            </ListItem>
            <ListItem disablePadding>
              <ListItemButton onClick={() => { handleLogout(); setMobileMenuOpen(false); }} sx={{ color: 'error.main' }}>
                <ListItemIcon sx={{ minWidth: 32, color: 'error.main' }}><LogoutIcon fontSize="small" /></ListItemIcon>
                <ListItemText primary="Logout" slotProps={{ primary: { sx: { fontSize: '1rem' } } }} />
              </ListItemButton>
            </ListItem>
          </List>
        </Box>
      </Drawer>

      <TwoFactorSetupDialog
        open={twoFactorDialogOpen}
        onClose={() => setTwoFactorDialogOpen(false)}
      />
    </>
  );
}

export default Header;

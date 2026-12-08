import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { ThemeProvider } from '@mui/material/styles'
import CssBaseline from '@mui/material/CssBaseline'
import { AuthProvider } from './context/AuthContext'
import ProtectedRoute from './components/ProtectedRoute'
import AdminRoute from './components/AdminRoute'
import TwoFactorRequiredRoute from './components/TwoFactorRequiredRoute'
import LandingPage from './pages/LandingPage'
import LoginPage from './pages/LoginPage'
import InfoPage from './pages/InfoPage'
import Dashboard from './pages/Dashboard'
import AdminDashboard from './pages/AdminDashboard'
import GenerateCriteria from './pages/GenerateCriteria'
import Evaluation from './pages/Evaluation'
import SetupTwoFactorPage from './pages/SetupTwoFactorPage'
import theme from './theme'

function App() {
  return (
    <ThemeProvider theme={theme}>
      <CssBaseline />
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            {/* Public routes */}
            <Route path="/" element={<LandingPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/info" element={<InfoPage />} />

            {/* Mandatory 2FA setup (authenticated but not yet enrolled) */}
            <Route
              path="/setup-2fa"
              element={
                <ProtectedRoute>
                  <SetupTwoFactorPage />
                </ProtectedRoute>
              }
            />

            {/* Protected routes (require auth + 2FA enrolled) */}
            <Route
              path="/dashboard"
              element={
                <ProtectedRoute>
                  <TwoFactorRequiredRoute>
                    <Dashboard />
                  </TwoFactorRequiredRoute>
                </ProtectedRoute>
              }
            />
            <Route
              path="/generate-criteria"
              element={
                <ProtectedRoute>
                  <TwoFactorRequiredRoute>
                    <GenerateCriteria />
                  </TwoFactorRequiredRoute>
                </ProtectedRoute>
              }
            />
            <Route
              path="/evaluation"
              element={
                <ProtectedRoute>
                  <TwoFactorRequiredRoute>
                    <Evaluation />
                  </TwoFactorRequiredRoute>
                </ProtectedRoute>
              }
            />

            {/* Admin-only routes */}
            <Route
              path="/admin"
              element={
                <ProtectedRoute>
                  <TwoFactorRequiredRoute>
                    <AdminRoute>
                      <AdminDashboard />
                    </AdminRoute>
                  </TwoFactorRequiredRoute>
                </ProtectedRoute>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  )
}

export default App

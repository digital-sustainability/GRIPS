import { useAuth } from '../context/useAuth';
import { Navigate } from 'react-router-dom';

function TwoFactorRequiredRoute({ children }) {
  const { user } = useAuth();

  if (user && !user.is_2fa_enabled) {
    return <Navigate to="/setup-2fa" replace />;
  }

  return children;
}

export default TwoFactorRequiredRoute;

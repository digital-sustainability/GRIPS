import { useState, useCallback, useMemo } from 'react';
import { useAuth } from '../../context/useAuth';
import AdminService from '../../services/adminService.js';

export function useGlobalTemplates() {
  const { authFetch } = useAuth();
  const adminService = useMemo(() => new AdminService(authFetch), [authFetch]);

  const [templates, setTemplates] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const fetchTemplates = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const fetchedTemplates = await adminService.fetchGlobalTemplates();
      setTemplates(fetchedTemplates);
    } catch (err) {
      setError(err.message || 'Unable to connect to the server.');
    } finally {
      setLoading(false);
    }
  }, [adminService]);

  return {
    templates,
    loading,
    error,
    fetchTemplates,
  };
}

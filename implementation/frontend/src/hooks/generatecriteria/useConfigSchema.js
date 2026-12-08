import { useState, useEffect } from 'react';
import { useAuth } from '../../context/useAuth';
import config from '../../config';

export function useConfigSchema() {
  const { authFetch } = useAuth();
  const [schema, setSchema] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    authFetch(`${config.apiUrl}/api/pipeline-config-schema`)
      .then((r) => r.json())
      .then((data) => {
        if (active) setSchema(data?.data?.params ?? []);
      })
      .catch((err) => {
        console.error('Failed to fetch config schema:', err);
        if (active) setSchema([]);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [authFetch]);

  return { schema, loading };
}

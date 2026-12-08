import { useState, useEffect } from 'react';
import { useAuth } from '../../context/useAuth';
import config from '../../config';

export function useOpenRouterModels() {
  const { authFetch } = useAuth();
  const [models, setModels] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    authFetch(`${config.apiUrl}/api/openrouter-models`)
      .then((r) => r.json())
      .then((data) => {
        if (active) setModels(data?.data?.models ?? []);
      })
      .catch((err) => {
        console.error('Failed to fetch OpenRouter models:', err);
        if (active) setModels([]);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [authFetch]);

  return { models, loading };
}

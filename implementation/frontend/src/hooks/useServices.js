import { useMemo } from 'react';
import { useAuth } from '../context/useAuth';
import AnalysisService from '../services/analysisService';
import SectorService from '../services/sectorService';
import GeneratedCriteriaService from '../services/generatedCriteriaService';
import EvaluationService from '../services/evaluationService';

export function useServices() {
  const { authFetch } = useAuth();
  return useMemo(() => ({
    analysis: new AnalysisService(authFetch),
    sector: new SectorService(authFetch),
    generatedCriteria: new GeneratedCriteriaService(authFetch),
    evaluation: new EvaluationService(authFetch),
  }), [authFetch]);
}

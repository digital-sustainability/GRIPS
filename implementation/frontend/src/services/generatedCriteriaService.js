import config from '../config';

class GeneratedCriteriaService {
  constructor(authFetch) {
    this.authFetch = authFetch;
  }

  async startAnalysis(payload) {
    const isFormData = payload instanceof FormData;
    const response = await this.authFetch(`${config.apiUrl}/api/analyses/start`, {
      method: 'POST',
      ...(isFormData ? {} : { headers: { 'Content-Type': 'application/json' } }),
      body: isFormData ? payload : JSON.stringify(payload || {}),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to start analysis');
    return data.data;
  }

  async updateRow(rowId, payload) {
    const response = await this.authFetch(`${config.apiUrl}/api/analysis-output-rows/${rowId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload || {}),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to update row');
    return data.data.row;
  }

  async fetchCriteria(analysisId = null) {
    const query = analysisId ? `?analysis_id=${encodeURIComponent(analysisId)}` : '';
    const response = await this.authFetch(`${config.apiUrl}/api/generated-criteria${query}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to fetch generated criteria');
    return data.data.criteria;
  }
}

export default GeneratedCriteriaService;

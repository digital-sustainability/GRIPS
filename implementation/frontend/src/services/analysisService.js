import config from '../config';

class AnalysisService {
  constructor(authFetch) {
    this.authFetch = authFetch;
  }

  async fetchAnalysis(analysisId) {
    const response = await this.authFetch(`${config.apiUrl}/api/analyses/${analysisId}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to fetch analysis');
    return data.data.analysis;
  }

  async deleteAnalysis(analysisId) {
    const response = await this.authFetch(`${config.apiUrl}/api/analyses/${analysisId}`, { method: 'DELETE' });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to delete analysis');
    return true;
  }

  async updateAnalysis(analysisId, payload) {
    const response = await this.authFetch(`${config.apiUrl}/api/analyses/${analysisId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload || {}),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to update analysis');
    return data.data.analysis;
  }

  async duplicateAnalysis(analysisId) {
    const response = await this.authFetch(`${config.apiUrl}/api/analyses/${analysisId}/duplicate`, { method: 'POST' });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to duplicate analysis');
    return data.data.analysis;
  }

  async rerunAnalysis(analysisId, formData) {
    const response = await this.authFetch(`${config.apiUrl}/api/analyses/${analysisId}/rerun`, {
      method: 'POST',
      body: formData,
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to rerun analysis');
    return data.data;
  }

  async cancelAnalysis(analysisId) {
    const response = await this.authFetch(`${config.apiUrl}/api/analyses/${analysisId}/cancel`, { method: 'POST' });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to cancel analysis');
    return true;
  }

  async fetchAnalyses() {
    const response = await this.authFetch(`${config.apiUrl}/api/analyses`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to fetch analyses');
    return data.data.analyses;
  }

  async fetchCostSummary() {
    const response = await this.authFetch(`${config.apiUrl}/api/analyses/cost-summary`);
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.message || 'Failed to fetch cost summary');
    }
    const data = await response.json();
    return data.data.total_cost_usd;
  }
}

export default AnalysisService;

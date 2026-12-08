import config from '../config';

class EvaluationService {
  constructor(authFetch) {
    this.authFetch = authFetch;
  }

  async runEvaluation(analysisId, model) {
    const body = {};
    if (model) body.model = model;

    const response = await this.authFetch(`${config.apiUrl}/api/analyses/${analysisId}/evaluate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Evaluation failed');
    return {
      results: data.data.evaluation_result,
      tableSimilarity: data.data.table_similarity ?? null,
      chunkStats: data.data.chunkStats ?? null,
      lengthStats: data.data.lengthStats ?? null,
      ttrStats: data.data.ttrStats ?? null,
      jaccardStats: data.data.jaccardStats ?? null,
      tokenUsage: data.data.tokenUsage ?? null,
    };
  }

  async fetchLatestEvaluation(analysisId) {
    const response = await this.authFetch(
      `${config.apiUrl}/api/analyses/${analysisId}/evaluations?latest=true`
    );
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to fetch evaluation');
    return data.data.evaluation ?? null;
  }
}

export default EvaluationService;

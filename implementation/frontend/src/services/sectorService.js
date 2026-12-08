import config from '../config';

class SectorService {
  constructor(authFetch) {
    this.authFetch = authFetch;
  }

  async fetchSectors() {
    const response = await this.authFetch(`${config.apiUrl}/api/sectors`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to fetch sectors');
    return data.data.sectors;
  }

  async createSector(name) {
    const response = await this.authFetch(`${config.apiUrl}/api/sectors`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to create sector');
    return data.data.sector;
  }

  async deleteSector(sectorId) {
    const response = await this.authFetch(`${config.apiUrl}/api/sectors/${sectorId}`, {
      method: 'DELETE',
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to delete sector');
    return data;
  }

  async fetchSectorDocuments(sectorId) {
    const response = await this.authFetch(`${config.apiUrl}/api/sectors/${sectorId}/documents`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to fetch sector documents');
    return data.data.documents;
  }

  async uploadSectorDocuments(sectorId, files) {
    const formData = new FormData();
    for (const file of files) {
      formData.append('files', file);
    }
    const response = await this.authFetch(`${config.apiUrl}/api/sectors/${sectorId}/documents`, {
      method: 'POST',
      body: formData,
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to upload documents');
    return data.data.documents;
  }

  async deleteSectorDocument(sectorId, docId) {
    const response = await this.authFetch(`${config.apiUrl}/api/sectors/${sectorId}/documents/${docId}`, {
      method: 'DELETE',
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to delete document');
    return data;
  }
}

export default SectorService;

import config from '../config';

class TemplateService {
  constructor(authFetch) {
    this.authFetch = authFetch;
  }

  async fetchTemplates() {
    const response = await this.authFetch(`${config.apiUrl}/api/prompt-templates`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to fetch templates');
    return data.data.templates;
  }

  async createTemplate(name, text) {
    const response = await this.authFetch(`${config.apiUrl}/api/prompt-templates`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, text }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to create template');
    return data.data.template;
  }

  async createTemplateForAll(name, text) {
    const response = await this.authFetch(`${config.apiUrl}/api/prompt-templates/admin`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, text }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to create template for all users');
    return data.data.template;
  }

  async updateTemplate(templateId, text) {
    const response = await this.authFetch(`${config.apiUrl}/api/prompt-templates/${templateId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to update template');
    return data.data.template;
  }

  async deleteTemplate(templateId) {
    const response = await this.authFetch(`${config.apiUrl}/api/prompt-templates/${templateId}`, {
      method: 'DELETE',
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to delete template');
  }

  async deleteTemplateForAll(templateId) {
    const response = await this.authFetch(`${config.apiUrl}/api/prompt-templates/admin/${templateId}`, {
      method: 'DELETE',
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to delete template for all users');
  }
}

export default TemplateService;

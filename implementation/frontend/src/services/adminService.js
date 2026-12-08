import config from '../config';

class AdminService {
  constructor(authFetch) {
    this.authFetch = authFetch;
  }

  async fetchUsers() {
    const response = await this.authFetch(`${config.apiUrl}/api/users`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to fetch users');
    return data.data.users;
  }

  async createUser(userData) {
    const response = await this.authFetch(`${config.apiUrl}/api/users`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(userData),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to create user');
    return data.data.user;
  }

  async updateUser(userId, userData) {
    const response = await this.authFetch(`${config.apiUrl}/api/users/${userId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(userData),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to update user');
    return data.data.user;
  }

  async deleteUser(userId) {
    const response = await this.authFetch(`${config.apiUrl}/api/users/${userId}`, {
      method: 'DELETE',
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to delete user');
  }

  async fetchGlobalTemplates() {
    const response = await this.authFetch(`${config.apiUrl}/api/prompt-templates/global`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Failed to fetch global templates');
    return data.data.templates;
  }
}

export default AdminService;

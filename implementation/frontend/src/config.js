// API Configuration
// Vite exposes env variables that start with VITE_ to the client

const config = {
  // In development: http://localhost:5002
  // In production: this will be set by environment variable or default to same origin
  apiUrl: import.meta.env.VITE_API_URL || 'http://localhost:5002',
};

export default config;

import axios from 'axios';
import { authStorage } from './authStorage';

const configuredBaseUrl = String(import.meta.env.VITE_API_URL || '/api').trim().replace(/\/+$/, '') || '/api';

const api = axios.create({
  baseURL: configuredBaseUrl,
  timeout: 20000,
  headers: { 'Content-Type': 'application/json' },
});

api.interceptors.request.use((config) => {
  const token = authStorage.getAccess();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    if (error.response?.status === 401 && !original?._retry) {
      original._retry = true;
      const refresh = authStorage.getRefresh();
      if (refresh) {
        try {
          const response = await axios.post(`${api.defaults.baseURL}/auth/refresh/`, { refresh });
          authStorage.setAccess(response.data.access);
          original.headers.Authorization = `Bearer ${response.data.access}`;
          return api(original);
        } catch {
          authStorage.clear();
          window.location.href = '/login';
        }
      }
    }
    return Promise.reject(error);
  },
);

export function apiError(error: unknown, fallback = 'Une erreur est survenue.') {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data;
    if (typeof data === 'string' && data.trim()) {
      const clean = data.trim();
      if (clean.startsWith('<!DOCTYPE') || clean.startsWith('<html')) {
        return 'Le serveur a rencontré une erreur interne. La transaction a été annulée. Redémarrez avec la base V4.2 propre puis réessayez.';
      }
      return clean;
    }
    if (data?.detail) return String(data.detail);
    if (data && typeof data === 'object') {
      const first = Object.values(data).flat().find(Boolean);
      if (first) return String(first);
    }
    if (error.code === 'ECONNABORTED') return 'Le serveur met trop de temps à répondre.';
    if (!error.response) return 'Le serveur est inaccessible. Vérifiez que Docker est bien démarré.';
  }
  return fallback;
}

export default api;

import axios from 'axios';

// Set VITE_API_BASE_URL for a remote backend. In local development Vite proxies
// /api to Django, keeping the browser request same-origin.
export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/$/, '');
export const ACCESS_TOKEN_KEY = 'access_token';
export const REFRESH_TOKEN_KEY = 'refresh_token';

const axiosInstance = axios.create({
  baseURL: API_BASE_URL,
});

let refreshRequest;

axiosInstance.interceptors.request.use((config) => {
  const token = localStorage.getItem(ACCESS_TOKEN_KEY);
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  } else {
    delete config.headers.Authorization;
  }
  return config;
}, (error) => {
  return Promise.reject(error);
});

axiosInstance.interceptors.response.use((response) => {
  return response;
}, (error) => {
  const originalRequest = error.config;
  const isRefreshRequest = originalRequest?.url?.includes('/auth/token/refresh/');
  const isLoginRequest = originalRequest?.url?.includes('/auth/login/');

  if (error.response?.status === 401 && originalRequest && !originalRequest._retry && !isRefreshRequest && !isLoginRequest) {
    const refresh = localStorage.getItem(REFRESH_TOKEN_KEY);
    if (refresh) {
      originalRequest._retry = true;
      refreshRequest ??= axios.post(`${API_BASE_URL}/auth/token/refresh/`, { refresh })
        .then(({ data }) => {
          localStorage.setItem(ACCESS_TOKEN_KEY, data.access);
          return data.access;
        })
        .finally(() => { refreshRequest = undefined; });

      return refreshRequest.then((access) => {
        originalRequest.headers.Authorization = `Bearer ${access}`;
        return axiosInstance(originalRequest);
      }).catch((refreshError) => {
        localStorage.removeItem(ACCESS_TOKEN_KEY);
        localStorage.removeItem(REFRESH_TOKEN_KEY);
        window.dispatchEvent(new Event('auth:logout'));
        return Promise.reject(refreshError);
      });
    }

    window.dispatchEvent(new Event('auth:logout'));
  }
  return Promise.reject(error);
});

export function getApiErrorMessage(error, fallback = 'The request could not be completed.') {
  const data = error?.response?.data;
  const contentType = error?.response?.headers?.get?.('content-type') || error?.response?.headers?.['content-type'] || '';
  if (/text\/html/i.test(contentType)) return 'The server returned an unexpected error page. Check the backend logs for details.';
  if (typeof data === 'string' && data.trim()) {
    if (/<!doctype\s+html|<(?:html|body|table|tr|td|pre)\b|&lt;!doctype|&lt;(?:html|body|table|tr|td|pre)\b|DJANGO_SETTINGS_MODULE|SECRET_KEY|ALLOWED_HOSTS/i.test(data)) {
      return 'The server returned an unexpected error page. Check the backend logs for details.';
    }
    return data;
  }
  if (data && typeof data === 'object' && Object.values(data).some((value) => typeof value === 'string' && /<!doctype\s+html|<(?:html|body|table|tr|td|pre)\b|&lt;!doctype|&lt;(?:html|body|table|tr|td|pre)\b|DJANGO_SETTINGS_MODULE|SECRET_KEY|ALLOWED_HOSTS/i.test(value))) {
    return 'The server returned an unexpected error page. Check the backend logs for details.';
  }
  if (data?.detail) return String(data.detail);
  if (data && typeof data === 'object') {
    const messages = Object.entries(data).flatMap(([field, value]) => {
      const items = Array.isArray(value) ? value : [value];
      return items.filter((item) => typeof item === 'string' || typeof item === 'number')
        .map((item) => field === 'non_field_errors' ? String(item) : `${field}: ${item}`);
    });
    if (messages.length) return messages.join(' · ');
  }
  if (error?.code === 'ERR_NETWORK') return 'Cannot reach the API. Check that the backend is running and the API URL is correct.';
  return fallback;
}

export default axiosInstance;

import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import axiosInstance, { ACCESS_TOKEN_KEY, REFRESH_TOKEN_KEY, getApiErrorMessage } from '../api/axios';

const AuthContext = createContext();

export const AuthProvider = ({ children }) => {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const fetchProfile = useCallback(async () => {
    const response = await axiosInstance.get('/auth/me/');
    setUser(response.data);
    return response.data;
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem(ACCESS_TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
    if (axiosInstance.defaults?.headers?.common) {
      delete axiosInstance.defaults.headers.common['Authorization'];
    }
    setUser(null);
    setIsAuthenticated(false);
  }, []);

  useEffect(() => {
    const handleLogoutEvent = () => logout();
    window.addEventListener('auth:logout', handleLogoutEvent);
    const restoreSession = async () => {
      if (localStorage.getItem(ACCESS_TOKEN_KEY)) {
        try {
          await fetchProfile();
          setIsAuthenticated(true);
        } catch {
          logout();
        }
      }
      setLoading(false);
    };
    restoreSession();
    return () => window.removeEventListener('auth:logout', handleLogoutEvent);
  }, [fetchProfile, logout]);

  const login = async (email, password) => {
    try {
      const response = await axiosInstance.post('/auth/login/', { email, password });
      const { access, refresh } = response.data;
      localStorage.setItem(ACCESS_TOKEN_KEY, access);
      localStorage.setItem(REFRESH_TOKEN_KEY, refresh);
      await fetchProfile();
      setIsAuthenticated(true);
      return { success: true };
    } catch (error) {
      logout();
      return { 
        success: false, 
        error: getApiErrorMessage(error, 'Invalid credentials or server error')
      };
    }
  };

  const register = async (merchantData) => {
    try {
      await axiosInstance.post('/auth/register/', {
        email: merchantData.email,
        password: merchantData.password,
        password_confirm: merchantData.passwordConfirm || merchantData.password,
        first_name: merchantData.firstName || '',
        last_name: merchantData.lastName || '',
        phone_number: merchantData.phoneNumber || ''
      });
      // Automatically sign in with newly registered merchant
      return await login(merchantData.email, merchantData.password);
    } catch (error) {
      return { success: false, error: getApiErrorMessage(error, 'Failed to register merchant account') };
    }
  };

  if (loading) return null;

  return (
    <AuthContext.Provider value={{ isAuthenticated, user, login, register, logout, fetchProfile }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);

import axiosInstance from './axios';

export const notificationService = {
  getNotifications: async (isRead = null, page = 1) => {
    const params = { page };
    if (isRead !== null) params.is_read = isRead;
    const response = await axiosInstance.get('/notifications/', { params });
    return response.data;
  },

  markAsRead: async (id) => {
    const response = await axiosInstance.patch(`/notifications/${id}/`, { is_read: true });
    return response.data;
  },

  markAllAsRead: async () => {
    const response = await axiosInstance.post('/notifications/mark-all-read/');
    return response.data;
  }
};

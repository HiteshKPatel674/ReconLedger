import axiosInstance from './axios';

const API_URL = '/reports';

export const reportsApi = {
    getSummary: (startDate, endDate) => {
        const params = new URLSearchParams();
        if (startDate) params.append('start_date', startDate);
        if (endDate) params.append('end_date', endDate);
        return axiosInstance.get(`${API_URL}/summary/?${params.toString()}`);
    },

    getPaymentTrend: (startDate, endDate) => {
        const params = new URLSearchParams();
        if (startDate) params.append('start_date', startDate);
        if (endDate) params.append('end_date', endDate);
        return axiosInstance.get(`${API_URL}/payments/trend/?${params.toString()}`);
    },

    getTopCustomers: () => {
        return axiosInstance.get(`${API_URL}/customers/top/`);
    },

    getOverdueInvoices: () => {
        return axiosInstance.get(`${API_URL}/overdue/`);
    },

    exportReport: (startDate, endDate) => {
        const params = new URLSearchParams();
        if (startDate) params.append('start_date', startDate);
        if (endDate) params.append('end_date', endDate);
        
        return axiosInstance.get(`${API_URL}/export/?${params.toString()}`, {
            responseType: 'blob', // Important for file download
        });
    }
};

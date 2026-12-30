import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { lazy, Suspense } from 'react';
import { useAuth } from './context/AuthContext';

import Login from './pages/Login';
import DashboardLayout from './layouts/DashboardLayout';
const Landing = lazy(() => import('./pages/Landing'));
const Dashboard = lazy(() => import('./pages/Dashboard'));
const ReviewQueue = lazy(() => import('./pages/ReviewQueue'));
const ReconciliationWorkspace = lazy(() => import('./pages/ReconciliationWorkspace'));
const Invoices = lazy(() => import('./pages/Invoices'));
const Payments = lazy(() => import('./pages/Payments'));
const ReconciliationHistory = lazy(() => import('./pages/ReconciliationHistory'));
const Customers = lazy(() => import('./pages/Customers'));
const CustomerFinancials = lazy(() => import('./pages/CustomerFinancials'));
const Refunds = lazy(() => import('./pages/Refunds'));
const Notifications = lazy(() => import('./pages/Notifications'));
const Reports = lazy(() => import('./pages/Reports'));
const PaymentRequests = lazy(() => import('./pages/PaymentRequests'));
const Bills = lazy(() => import('./pages/Bills'));
const MerchantProfile = lazy(() => import('./pages/MerchantProfile'));

function RouteLoading() {
  return <div className="page-state" role="status">Loading workspace…</div>;
}

const ProtectedRoute = ({ children }) => {
  const { isAuthenticated } = useAuth();
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  return children;
};

function RootEntry() {
  const { isAuthenticated } = useAuth();
  return isAuthenticated ? <Navigate to="/dashboard" replace /> : <Landing />;
}

function App() {
  return (
    <Router>
      <Suspense fallback={<RouteLoading />}><Routes>
        <Route path="/" element={<RootEntry />} />
        <Route path="/welcome" element={<Landing />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Login initialMode="register" />} />

        <Route element={<ProtectedRoute><DashboardLayout /></ProtectedRoute>}>
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/dashboard/reconciliation" element={<ReconciliationWorkspace />} />
          <Route path="/dashboard/reconciliation/review" element={<ReviewQueue />} />
          <Route path="/dashboard/invoices" element={<Invoices />} />
          <Route path="/dashboard/payments" element={<Payments />} />
          <Route path="/dashboard/history" element={<ReconciliationHistory />} />
          <Route path="/dashboard/customers" element={<Customers />} />
          <Route path="/dashboard/customer-financials" element={<CustomerFinancials />} />
          <Route path="/dashboard/refunds" element={<Refunds />} />
          <Route path="/dashboard/payment-requests" element={<PaymentRequests />} />
          <Route path="/dashboard/bills" element={<Bills />} />
          <Route path="/dashboard/merchant" element={<MerchantProfile />} />
          <Route path="/notifications" element={<Notifications />} />
          <Route path="/reports" element={<Reports />} />
        </Route>
      </Routes></Suspense>
    </Router>
  );
}

export default App;

import { useCallback, useState } from 'react';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import { Mic } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { pageVariants } from '../styles/animations';
import Sidebar from './Sidebar';
import Topbar from './Topbar';
import VoiceAssistantModal from '../components/voice/VoiceAssistantModal';
import CustomerDetailModal from '../components/CustomerDetailModal';
import InvoiceDetailModal from '../components/InvoiceDetailModal';
import RegisterMerchantModal from '../components/RegisterMerchantModal';
import { AnimatePresence, motion } from 'framer-motion';

export default function DashboardLayout() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [voiceOpen, setVoiceOpen] = useState(false);
  const [registerOpen, setRegisterOpen] = useState(false);
  const [selectedCustomerId, setSelectedCustomerId] = useState(null);
  const [selectedInvoiceId, setSelectedInvoiceId] = useState(null);

  const openVoice = useCallback(() => setVoiceOpen(true), []);
  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const handleVoiceActionComplete = (action, payload) => {
    if (action === 'REFRESH_DASHBOARD') navigate(0);
    if (action === 'OPEN_CUSTOMER') setSelectedCustomerId(payload);
    if (action === 'OPEN_INVOICE') setSelectedInvoiceId(payload);
  };

  return (
    <div className="app-shell">
      <Sidebar
        collapsed={collapsed}
        onToggle={() => setCollapsed((value) => !value)}
        mobileOpen={mobileNavOpen}
        onCloseMobile={() => setMobileNavOpen(false)}
        onOpenVoice={openVoice}
        onRegister={() => setRegisterOpen(true)}
        onLogout={handleLogout}
      />

      <div className={`app-main ${collapsed ? 'app-main-collapsed' : ''}`}>
        <Topbar
          user={user}
          onOpenMobileNav={() => setMobileNavOpen(true)}
          onOpenVoice={openVoice}
          onLogout={handleLogout}
        />

        <main className="app-content" id="main-content">
          <AnimatePresence mode="wait" initial={false}>
            <motion.div
              key={location.pathname}
              initial="initial"
              animate="animate"
              exit="exit"
              variants={pageVariants}
              className="page-frame"
            >
              <Outlet />
            </motion.div>
          </AnimatePresence>
        </main>
      </div>

      <button className="voice-fab" onClick={openVoice} aria-label="Open AI voice assistant">
        <Mic size={19} aria-hidden="true" />
        <span>AI assistant</span>
      </button>

      <VoiceAssistantModal
        isOpen={voiceOpen}
        onClose={() => setVoiceOpen(false)}
        onActionComplete={handleVoiceActionComplete}
      />
      <RegisterMerchantModal isOpen={registerOpen} onClose={() => setRegisterOpen(false)} />
      {selectedCustomerId && (
        <CustomerDetailModal customerId={selectedCustomerId} onClose={() => setSelectedCustomerId(null)} />
      )}
      {selectedInvoiceId && (
        <InvoiceDetailModal invoiceId={selectedInvoiceId} onClose={() => setSelectedInvoiceId(null)} />
      )}
    </div>
  );
}

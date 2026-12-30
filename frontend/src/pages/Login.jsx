import React, { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  AlertCircle,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Clock,
  Eye,
  EyeOff,
  FileSearch,
  GitCompareArrows,
  History,
  Loader2,
  Lock,
  LogIn,
  ShieldCheck,
  SlidersHorizontal,
  Target,
  UserPlus,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { EASE_PREMIUM } from '../styles/animations';

const FEATURE_CARDS = [
  {
    icon: GitCompareArrows,
    accent: 'text-cyan-300 border-cyan-400/30 bg-cyan-500/12',
    title: 'Automated Reconciliation',
    description: 'Match incoming payments with invoices and identify discrepancies.',
  },
  {
    icon: FileSearch,
    accent: 'text-blue-300 border-blue-400/30 bg-blue-500/12',
    title: 'Clear Financial Visibility',
    description: 'Understand receivables, outstanding balances, unapplied payments and refunds.',
  },
  {
    icon: History,
    accent: 'text-violet-300 border-violet-400/30 bg-violet-500/12',
    title: 'Complete Audit Trail',
    description: 'Review transaction history, reconciliation decisions and financial changes.',
  },
];

const TRUST_ITEMS = [
  'Merchant-scoped access',
  'Decimal-accurate financial calculations',
  'Traceable transaction history',
];

const BENEFITS = [
  { icon: Clock, title: 'Faster Closing', detail: 'Reconcile payments with less manual effort.' },
  { icon: Target, title: 'Better Accuracy', detail: 'Reduce errors and identify mismatches.' },
  { icon: SlidersHorizontal, title: 'Greater Control', detail: 'Track outstanding and unapplied amounts.' },
  { icon: BarChart3, title: 'Financial Visibility', detail: 'Understand every transaction.' },
];

export default function Login({ initialMode = 'login' }) {
  const [searchParams] = useSearchParams();
  const [isRegistering, setIsRegistering] = useState(
    initialMode === 'register' || searchParams.get('mode') === 'register',
  );
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [passwordConfirm, setPasswordConfirm] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [phoneNumber, setPhoneNumber] = useState('');

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [successMsg, setSuccessMsg] = useState(null);
  const [shake, setShake] = useState(false);

  const navigate = useNavigate();
  const { login, register } = useAuth();

  const triggerError = (msg) => {
    setLoading(false);
    setError(msg);
    setShake(true);
    setTimeout(() => setShake(false), 450);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setSuccessMsg(null);
    setShake(false);

    if (isRegistering) {
      if (password !== passwordConfirm) {
        triggerError('Passwords do not match.');
        return;
      }
      const { success, error: apiError } = await register({
        email,
        password,
        passwordConfirm,
        firstName,
        lastName,
        phoneNumber,
      });
      if (success) {
        setSuccessMsg('Merchant account created! Redirecting to workspace…');
        setTimeout(() => navigate('/dashboard'), 550);
      } else {
        triggerError(apiError || 'Failed to create merchant account.');
      }
    } else {
      const { success, error: apiError } = await login(email, password);
      if (success) {
        setTimeout(() => navigate('/dashboard'), 350);
      } else {
        triggerError(apiError || 'Invalid email or password.');
      }
    }
  };

  const toggleMode = (registerMode) => {
    setIsRegistering(registerMode);
    setError(null);
    setSuccessMsg(null);
    setShowPassword(false);
    setShowConfirmPassword(false);
    setPassword('');
    setPasswordConfirm('');
  };

  return (
    <div className="auth-shell">
      {/* Layered ambient lighting & curved architectural backdrop */}
      <div className="auth-ambient auth-ambient-blue" aria-hidden="true" />
      <div className="auth-ambient auth-ambient-cyan" aria-hidden="true" />
      <div className="auth-ambient auth-ambient-violet" aria-hidden="true" />
      <div className="auth-arc auth-arc-one" aria-hidden="true" />
      <div className="auth-arc auth-arc-two" aria-hidden="true" />
      <div className="auth-grid" aria-hidden="true" />

      <div className="auth-container">
        {/* Top Navigation Row */}
        <header className="auth-topbar">
          <Link to="/welcome" className="brand-lockup" aria-label="PaytmReconcile overview">
            <span className="brand-mark" aria-hidden="true">
              <ShieldCheck size={19} strokeWidth={2.2} />
            </span>
            <span className="brand-name">
              PaytmReconcile
              <span>Financial OS</span>
            </span>
          </Link>
          <nav className="auth-topbar-links" aria-label="Authentication navigation">
            <Link to="/welcome#docs">Documentation</Link>
            <Link to="/welcome#features">Features</Link>
          </nav>
        </header>

        {/* Main Split Grid */}
        <div className="auth-split">
          {/* LEFT: Rich Product Identity & Messaging */}
          <motion.section
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.42, ease: EASE_PREMIUM }}
            className="auth-hero-col"
            aria-label="About PaytmReconcile"
          >
            <span className="auth-eyebrow">
              <Lock size={11} aria-hidden="true" />
              Financial operations platform
            </span>
            <h1 className="auth-hero-title">
              Complete payment reconciliation,{' '}
              <span className="auth-hero-highlight">with confidence.</span>
            </h1>
            <p className="auth-hero-desc">
              Bring invoices, payments and bank statements together. Match transactions, track exceptions and maintain a clear, trustworthy financial record.
            </p>

            {/* Visually Rich Feature Panel */}
            <div className="auth-feature-panel">
              <div className="auth-feature-panel-label">
                Built for financial accuracy &amp; control
              </div>
              <div className="auth-feature-grid">
                {FEATURE_CARDS.map(({ icon: Icon, accent, title, description }) => (
                  <article key={title} className="auth-feature-card">
                    <span className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border ${accent}`}>
                      <Icon size={17} aria-hidden="true" />
                    </span>
                    <div className="min-w-0">
                      <h2 className="text-[13px] font-semibold text-[#f5f7ff]">{title}</h2>
                      <p className="mt-1 text-[11.5px] leading-relaxed text-[#9aa8c2]">{description}</p>
                    </div>
                  </article>
                ))}
              </div>
            </div>

            {/* Trust Indicators */}
            <ul className="auth-trust-row" aria-label="Platform principles">
              {TRUST_ITEMS.map((item) => (
                <li key={item}>
                  <CheckCircle2 size={14} className="shrink-0 text-emerald-400" aria-hidden="true" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </motion.section>

          {/* RIGHT: Glassmorphic Authentication Panel */}
          <motion.section
            initial={{ opacity: 0, y: 18, scale: 0.99 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            transition={{ duration: 0.44, delay: 0.08, ease: EASE_PREMIUM }}
            className="auth-card-col"
            aria-label={isRegistering ? 'Register merchant account' : 'Sign in'}
          >
            <div className="auth-glass-card">
              {/* Mode Switcher */}
              <div className="auth-mode-tabs" role="tablist" aria-label="Authentication mode">
                <button
                  type="button"
                  role="tab"
                  aria-selected={!isRegistering}
                  onClick={() => toggleMode(false)}
                  className={`auth-mode-tab ${!isRegistering ? 'auth-mode-tab-active' : ''}`}
                >
                  <LogIn size={14} aria-hidden="true" />
                  Sign In
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={isRegistering}
                  onClick={() => toggleMode(true)}
                  className={`auth-mode-tab ${isRegistering ? 'auth-mode-tab-active' : ''}`}
                >
                  <UserPlus size={14} aria-hidden="true" />
                  Register Merchant
                </button>
              </div>

              <div className="mb-5">
                <h2 className="auth-title">
                  {isRegistering ? 'Register Merchant' : 'Welcome back'}
                </h2>
                <p className="mt-1.5 text-[12.5px] text-[#9aa8c2]">
                  {isRegistering
                    ? 'Create your merchant profile to access PaytmReconcile.'
                    : 'Access your financial operations workspace.'}
                </p>
              </div>

              <motion.form
                onSubmit={handleSubmit}
                className="auth-form"
                animate={shake ? { x: [-8, 8, -6, 6, 0] } : {}}
                transition={{ duration: 0.36 }}
              >
                <AnimatePresence>
                  {error && (
                    <motion.div
                      initial={{ opacity: 0, height: 0 }}
                      animate={{ opacity: 1, height: 'auto' }}
                      exit={{ opacity: 0, height: 0 }}
                      className="auth-alert"
                      role="alert"
                    >
                      <AlertCircle size={15} className="shrink-0 mt-0.5" aria-hidden="true" />
                      <span>{error}</span>
                    </motion.div>
                  )}
                  {successMsg && (
                    <motion.div
                      initial={{ opacity: 0, height: 0 }}
                      animate={{ opacity: 1, height: 'auto' }}
                      exit={{ opacity: 0, height: 0 }}
                      className="auth-alert auth-success"
                      role="status"
                    >
                      <CheckCircle2 size={15} className="shrink-0 mt-0.5" aria-hidden="true" />
                      <span>{successMsg}</span>
                    </motion.div>
                  )}
                </AnimatePresence>

                {isRegistering && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label htmlFor="firstName">First Name</label>
                      <input
                        id="firstName"
                        type="text"
                        value={firstName}
                        onChange={(e) => setFirstName(e.target.value)}
                        required
                        className="auth-input"
                        placeholder="e.g. Ramesh"
                      />
                    </div>
                    <div>
                      <label htmlFor="lastName">Last Name</label>
                      <input
                        id="lastName"
                        type="text"
                        value={lastName}
                        onChange={(e) => setLastName(e.target.value)}
                        className="auth-input"
                        placeholder="e.g. Sharma"
                      />
                    </div>
                  </div>
                )}

                <div>
                  <label htmlFor="email">Email address</label>
                  <input
                    id="email"
                    type="email"
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                    className="auth-input"
                    placeholder="merchant@example.com"
                  />
                </div>

                {isRegistering && (
                  <div>
                    <label htmlFor="phone">Phone Number (Optional)</label>
                    <input
                      id="phone"
                      type="tel"
                      autoComplete="tel"
                      value={phoneNumber}
                      onChange={(e) => setPhoneNumber(e.target.value)}
                      className="auth-input"
                      placeholder="+91 98765 43210"
                    />
                  </div>
                )}

                <div>
                  <label htmlFor="password">Password</label>
                  <div className="relative">
                    <input
                      id="password"
                      type={showPassword ? 'text' : 'password'}
                      autoComplete={isRegistering ? 'new-password' : 'current-password'}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      required
                      className="auth-input pr-11"
                      placeholder="••••••••"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((v) => !v)}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      className="auth-pw-toggle"
                    >
                      {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                    </button>
                  </div>
                </div>

                {isRegistering && (
                  <div>
                    <label htmlFor="passwordConfirm">Confirm Password</label>
                    <div className="relative">
                      <input
                        id="passwordConfirm"
                        type={showConfirmPassword ? 'text' : 'password'}
                        autoComplete="new-password"
                        value={passwordConfirm}
                        onChange={(e) => setPasswordConfirm(e.target.value)}
                        required
                        className="auth-input pr-11"
                        placeholder="••••••••"
                      />
                      <button
                        type="button"
                        onClick={() => setShowConfirmPassword((v) => !v)}
                        aria-label={showConfirmPassword ? 'Hide confirm password' : 'Show confirm password'}
                        className="auth-pw-toggle"
                      >
                        {showConfirmPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                      </button>
                    </div>
                  </div>
                )}

                {!isRegistering && (
                  <div className="flex items-center justify-between gap-3 pt-0.5">
                    <label className="auth-checkbox-label cursor-pointer">
                      <input
                        type="checkbox"
                        defaultChecked
                        className="h-3.5 w-3.5 rounded border-slate-500 bg-transparent text-blue-500 focus:ring-blue-500"
                      />
                      <span>Remember me</span>
                    </label>
                  </div>
                )}

                <motion.button
                  type="submit"
                  disabled={loading}
                  whileHover={{ y: -1 }}
                  whileTap={{ scale: 0.99 }}
                  className="auth-submit"
                >
                  {loading ? (
                    <>
                      <Loader2 size={16} className="animate-spin" />
                      <span>{isRegistering ? 'Creating account…' : 'Signing in…'}</span>
                    </>
                  ) : (
                    <>
                      <span>{isRegistering ? 'Create Merchant Account' : 'Sign In'}</span>
                      <ArrowRight size={16} aria-hidden="true" />
                    </>
                  )}
                </motion.button>
              </motion.form>

              <p className="mt-5 text-center text-[11px] leading-relaxed text-[#7183a6]">
                Local development environment · Simulated payments &amp; refunds do not establish real bank settlement.
              </p>
            </div>
          </motion.section>
        </div>

        {/* Bottom Horizontal 4-Benefit Bar */}
        <footer className="auth-benefits" aria-label="Platform benefits">
          {BENEFITS.map(({ icon: Icon, title, detail }) => (
            <div key={title} className="auth-benefit-item">
              <span className="auth-benefit-icon" aria-hidden="true">
                <Icon size={16} />
              </span>
              <div>
                <h3 className="text-xs font-semibold text-[#f5f7ff]">{title}</h3>
                <p className="mt-0.5 text-[11px] leading-snug text-[#8b9cbf]">{detail}</p>
              </div>
            </div>
          ))}
        </footer>
      </div>
    </div>
  );
}

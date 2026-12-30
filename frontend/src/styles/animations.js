// Shared motion primitives for PaytmReconcile.
// All transitions are short, purposeful, and automatically disabled via CSS
// when the user enables prefers-reduced-motion: reduce.

export const EASE_PREMIUM = [0.22, 1, 0.36, 1];

export const pageVariants = {
  initial: { opacity: 0, y: 8 },
  animate: { opacity: 1, y: 0, transition: { duration: 0.24, ease: EASE_PREMIUM } },
  exit: { opacity: 0, y: -6, transition: { duration: 0.16, ease: 'easeIn' } },
};

export const staggerContainer = {
  hidden: { opacity: 0 },
  show: {
    opacity: 1,
    transition: {
      staggerChildren: 0.04,
      delayChildren: 0.02,
    },
  },
};

export const listItemVariants = {
  hidden: { opacity: 0, y: 10 },
  show: { opacity: 1, y: 0, transition: { duration: 0.22, ease: EASE_PREMIUM } },
};

export const cardHover = {
  hover: { y: -2, boxShadow: '0 10px 26px -6px rgba(15, 23, 42, 0.10), 0 4px 10px -4px rgba(15, 23, 42, 0.05)' },
  tap: { y: 0, boxShadow: '0 2px 6px rgba(15, 23, 42, 0.05)' },
};

export const modalOverlayVariants = {
  hidden: { opacity: 0 },
  visible: { opacity: 1, transition: { duration: 0.18, ease: 'easeOut' } },
};

export const modalContentVariants = {
  hidden: { opacity: 0, scale: 0.96, y: 14 },
  visible: { opacity: 1, scale: 1, y: 0, transition: { duration: 0.22, ease: EASE_PREMIUM } },
  exit: { opacity: 0, scale: 0.97, y: 10, transition: { duration: 0.15, ease: 'easeIn' } },
};

export const badgeStatusVariants = {
  initial: { scale: 0.9, opacity: 0 },
  animate: { scale: 1, opacity: 1, transition: { duration: 0.18, ease: EASE_PREMIUM } },
  layout: true,
};

// PHASE 1 MOCK DATA — Demo user profile, preferences, and notification state.
// Replaceable with Supabase Auth + Flask `/api/v1/profile` in Phase 3.

export const INITIAL_MOCK_USER = {
  id: 'demo-user-001',
  name: 'Aarav Mehta',
  email: 'aarav.mehta@fintrace.demo',
  initials: 'AM',
  roleLabel: 'Demo Workspace',
  avatarColor: '#0F766E',
};

export const INITIAL_MOCK_PREFERENCES = {
  currency: 'INR',
  dateFormat: 'DD MMM YYYY',
  theme: 'light',
};

export const INITIAL_MOCK_EMAIL_REPORTS = {
  enabled: true,
  frequency: 'monthly',
  preferredDay: 1,
  preferredTime: '09:00',
  email: 'aarav.mehta@fintrace.demo',
  format: 'pdf',
};

export const INITIAL_MOCK_NOTIFICATIONS = [
  {
    id: 'notif-1',
    title: 'Demo Mode Active',
    message: 'You are viewing Phase 1 interactive mock data. Changes persist in browser session memory.',
    time: 'Just now',
    read: false,
  },
  {
    id: 'notif-2',
    title: 'December Rent Logged',
    message: '₹22,000.00 via Net Banking (Online) recorded under Rent.',
    time: '2 days ago',
    read: false,
  },
  {
    id: 'notif-3',
    title: 'Monthly Digest Preview',
    message: 'Automated email delivery via Resend will activate in Phase 8.',
    time: '5 days ago',
    read: true,
  },
];

// PHASE 1 MOCK DATA — Representative default & custom categories.
// In Phase 2/4, these will be persisted in Supabase PostgreSQL (`categories` table).

export const INITIAL_MOCK_CATEGORIES = [
  { id: 'cat-food', name: 'Food', type: 'expense', icon: 'utensils', color: '#EA580C', isSystem: true },
  { id: 'cat-shopping', name: 'Shopping', type: 'expense', icon: 'shopping-bag', color: '#DB2777', isSystem: true },
  { id: 'cat-transport', name: 'Transportation', type: 'expense', icon: 'car', color: '#2563EB', isSystem: true },
  { id: 'cat-health', name: 'Healthcare', type: 'expense', icon: 'heart-pulse', color: '#DC2626', isSystem: true },
  { id: 'cat-edu', name: 'Education', type: 'expense', icon: 'graduation-cap', color: '#7C3AED', isSystem: true },
  { id: 'cat-ent', name: 'Entertainment', type: 'expense', icon: 'film', color: '#9333EA', isSystem: true },
  { id: 'cat-bills', name: 'Bills', type: 'expense', icon: 'receipt', color: '#D97706', isSystem: true },
  { id: 'cat-rent', name: 'Rent', type: 'expense', icon: 'home', color: '#0D9488', isSystem: true },
  { id: 'cat-travel', name: 'Travel', type: 'expense', icon: 'plane', color: '#0284C7', isSystem: true },
  { id: 'cat-salary', name: 'Salary', type: 'income', icon: 'briefcase', color: '#16A34A', isSystem: true },
  { id: 'cat-freelance', name: 'Freelancing', type: 'income', icon: 'laptop', color: '#059669', isSystem: true },
  { id: 'cat-invest', name: 'Investments', type: 'both', icon: 'trending-up', color: '#0F766E', isSystem: true },
  { id: 'cat-other', name: 'Other', type: 'both', icon: 'circle-dot', color: '#64748B', isSystem: true },
  { id: 'cat-coffee', name: 'Coffee & Cafes', type: 'expense', icon: 'coffee', color: '#B45309', isSystem: false },
];

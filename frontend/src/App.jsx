import React from 'react';
import { ToastProvider } from './context/ToastContext';
import { AuthProvider } from './context/AuthContext';
import { FinanceProvider } from './context/FinanceContext';
import { AppRouter } from './routes/AppRouter';

export function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <FinanceProvider>
          <AppRouter />
        </FinanceProvider>
      </AuthProvider>
    </ToastProvider>
  );
}

export default App;

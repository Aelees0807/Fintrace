import React from 'react';
import { ToastProvider } from './context/ToastContext';
import { FinanceProvider } from './context/FinanceContext';
import { AppRouter } from './routes/AppRouter';

export function App() {
  return (
    <ToastProvider>
      <FinanceProvider>
        <AppRouter />
      </FinanceProvider>
    </ToastProvider>
  );
}

export default App;

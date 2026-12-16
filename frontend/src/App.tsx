import React from 'react';
import { ErrorBoundary } from './components/common/ErrorBoundary';
import { AuthProvider } from './hooks/useAuth';
import { ToastProvider } from './hooks/useToast';
import { AppRouter } from './routes/AppRouter';

export const App: React.FC = () => (
  <ErrorBoundary>
    <ToastProvider>
      <AuthProvider>
        <AppRouter />
      </AuthProvider>
    </ToastProvider>
  </ErrorBoundary>
);

export default App;

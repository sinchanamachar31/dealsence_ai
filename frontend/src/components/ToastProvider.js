import React, { useEffect, useState } from 'react';
import { Alert, Snackbar } from '@mui/material';

export default function ToastProvider({ children }) {
  const [toast, setToast] = useState(null);

  useEffect(() => {
    const receiveToast = (event) => {
      setToast(event.detail);
    };
    window.addEventListener('dealsense:toast', receiveToast);
    return () => window.removeEventListener('dealsense:toast', receiveToast);
  }, []);

  return (
    <>
      {children}
      <Snackbar
        open={Boolean(toast)}
        autoHideDuration={5000}
        onClose={() => setToast(null)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
      >
        {toast ? (
          <Alert
            severity={toast.severity || 'error'}
            onClose={() => setToast(null)}
            variant="filled"
          >
            {toast.message}
          </Alert>
        ) : undefined}
      </Snackbar>
    </>
  );
}

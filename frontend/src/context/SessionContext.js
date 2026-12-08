import React, { createContext, useContext, useMemo, useState } from 'react';
import { notifyToast } from '../api/client';

const STORAGE_KEY = 'dealsense.demo-session';
const SessionContext = createContext(null);

function readStoredSession() {
  try {
    const value = window.localStorage.getItem(STORAGE_KEY);
    if (!value) {
      return null;
    }
    const session = JSON.parse(value);
    return ['enterprise', 'creator', 'admin'].includes(session?.role) ? session : null;
  } catch (error) {
    notifyToast('Your saved demo session could not be read.', 'warning');
    return null;
  }
}

export function SessionProvider({ children }) {
  const [session, setSession] = useState(readStoredSession);

  const value = useMemo(() => ({
    session,
    signIn(nextSession) {
      setSession(nextSession);
      try {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(nextSession));
      } catch (error) {
        notifyToast('Session is active, but could not be saved in this browser.', 'warning');
      }
    },
    signOut() {
      setSession(null);
      try {
        window.localStorage.removeItem(STORAGE_KEY);
      } catch (error) {
        notifyToast('The saved session could not be removed from this browser.', 'warning');
      }
    },
  }), [session]);

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession() {
  const context = useContext(SessionContext);
  if (!context) {
    throw new Error('useSession must be used within SessionProvider.');
  }
  return context;
}

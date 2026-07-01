const ACCESS_KEY = 'access';
const REFRESH_KEY = 'refresh';

/**
 * Authentication is stored per browser tab.
 * sessionStorage prevents Agent/Cashier/Manager sessions from overwriting
 * each other when the demo is opened in several tabs.
 */
export const authStorage = {
  getAccess(): string | null {
    return sessionStorage.getItem(ACCESS_KEY);
  },
  getRefresh(): string | null {
    return sessionStorage.getItem(REFRESH_KEY);
  },
  setTokens(access: string, refresh: string): void {
    sessionStorage.setItem(ACCESS_KEY, access);
    sessionStorage.setItem(REFRESH_KEY, refresh);
    // Remove tokens from older SmartBiz releases that used shared localStorage.
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
  setAccess(access: string): void {
    sessionStorage.setItem(ACCESS_KEY, access);
  },
  clear(): void {
    sessionStorage.removeItem(ACCESS_KEY);
    sessionStorage.removeItem(REFRESH_KEY);
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

'use client';

import { createContext, useContext, useEffect, useSyncExternalStore, type ReactNode } from 'react';
import { siteDescription, siteTitle, translate, translateValue, type Locale, type MessageKey, type MessageValues } from '@/lib/i18n';

const STORAGE_KEY = 'eaam_locale';
const DEFAULT_LOCALE: Locale = 'en';
let sessionLocale: Locale | undefined;
const listeners = new Set<() => void>();

function getLocale(): Locale {
  if (sessionLocale) return sessionLocale;
  try {
    return window.localStorage.getItem(STORAGE_KEY) === 'zh-CN' ? 'zh-CN' : DEFAULT_LOCALE;
  } catch {
    return DEFAULT_LOCALE;
  }
}

function notifyListeners() {
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  function onStorage(event: StorageEvent) {
    if (event.key === STORAGE_KEY || event.key === null) {
      sessionLocale = undefined;
      listener();
    }
  }

  listeners.add(listener);
  window.addEventListener('storage', onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener('storage', onStorage);
  };
}

function setLocale(locale: Locale) {
  try {
    window.localStorage.setItem(STORAGE_KEY, locale);
    sessionLocale = undefined;
  } catch {
    sessionLocale = locale;
  }
  notifyListeners();
}

const LocaleContext = createContext<Locale>(DEFAULT_LOCALE);

export function useLocale() {
  const locale = useContext(LocaleContext);
  return {
    locale,
    setLocale,
    t: (key: MessageKey, values?: MessageValues) => translate(locale, key, values),
    label: (value: string) => translateValue(locale, value),
  };
}

export default function LocaleProvider({ children }: { children: ReactNode }) {
  const locale = useSyncExternalStore(subscribe, getLocale, () => DEFAULT_LOCALE);

  useEffect(() => {
    document.documentElement.lang = locale;
    document.title = translate(locale, siteTitle);
    document.querySelector('meta[name="description"]')?.setAttribute('content', translate(locale, siteDescription));
  }, [locale]);

  return <LocaleContext.Provider value={locale}>{children}</LocaleContext.Provider>;
}

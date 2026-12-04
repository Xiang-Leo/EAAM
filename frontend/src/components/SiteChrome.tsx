'use client';

import Link from 'next/link';
import { Languages } from 'lucide-react';
import { useLocale } from '@/components/LocaleProvider';

const NAV = [
  { href: '/', label: 'Dashboard' },
  { href: '/samples', label: 'Samples' },
  { href: '/taxa', label: 'Taxa' },
  { href: '/taxa/distribution', label: 'Distribution' },
  { href: '/ai-query', label: 'AI Query' },
  { href: '/admin', label: 'Admin' },
] as const;

export function SiteNavigation() {
  const { locale, setLocale, t } = useLocale();
  const nextLocale = locale === 'en' ? 'zh-CN' : 'en';

  return (
    <nav aria-label={t('Main navigation')} className="bg-white border-b border-gray-200 sticky top-0 z-50 shadow-sm">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex items-center h-14 gap-2 sm:gap-6">
        <Link href="/" className="font-bold text-lg text-indigo-700 tracking-tight shrink-0">
          EAAM
        </Link>
        <div className="flex min-w-0 flex-1 gap-1 overflow-x-auto">
          {NAV.map(({ href, label }) => (
            <Link
              key={href}
              href={href}
              className="px-3 py-1.5 rounded-md text-sm text-gray-600 hover:text-indigo-700 hover:bg-indigo-50 transition-colors whitespace-nowrap"
            >
              {t(label)}
            </Link>
          ))}
        </div>
        <button
          type="button"
          lang={nextLocale}
          title={nextLocale === 'zh-CN' ? '切换为中文' : 'Switch to English'}
          onClick={() => setLocale(nextLocale)}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-md border border-gray-200 px-2.5 py-1.5 text-sm font-medium text-gray-700 hover:border-indigo-200 hover:bg-indigo-50 hover:text-indigo-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
        >
          <Languages aria-hidden="true" className="h-4 w-4" />
          {nextLocale === 'zh-CN' ? '中文' : 'English'}
        </button>
      </div>
    </nav>
  );
}

export function SiteFooter({ year }: { year: number }) {
  const { t } = useLocale();

  return (
    <footer className="border-t border-gray-200 mt-16 py-6 text-center text-xs text-gray-400">
      © {year} {t('EAAM Project')}
    </footer>
  );
}

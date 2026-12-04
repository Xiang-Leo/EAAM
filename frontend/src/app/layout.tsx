import type { Metadata } from 'next';
import LocaleProvider from '@/components/LocaleProvider';
import { SiteFooter, SiteNavigation } from '@/components/SiteChrome';
import { siteDescription, siteTitle } from '@/lib/i18n';
import './globals.css';

export const metadata: Metadata = {
  title: siteTitle,
  description: siteDescription,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-gray-50 text-gray-900">
        <LocaleProvider>
          <SiteNavigation />
          <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
            {children}
          </main>
          <SiteFooter year={new Date().getFullYear()} />
        </LocaleProvider>
      </body>
    </html>
  );
}

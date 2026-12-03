'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import dynamic from 'next/dynamic';
import SamplingMap from '@/components/SamplingMap';
import { getSummary } from '@/lib/api';
import type { SummaryResponse } from '@/types/api';

const ReactECharts = dynamic(() => import('echarts-for-react'), { ssr: false });
function StatCard({ label, value }: { label: string; value: number | string }) {
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-4 xl:p-6 flex flex-col gap-1 shadow-sm transition-shadow hover:shadow-md">
      <span className="text-2xl xl:text-3xl font-bold text-indigo-700">
        {typeof value === 'number' ? value.toLocaleString() : value}
      </span>
      <span className="text-sm text-gray-500">{label}</span>
    </div>
  );
}

const QUICK_LINKS = [
  { href: '/samples',          label: '→ Browse all samples',          desc: 'Open a sample to view its Kraken profile, counts, and relative abundance' },
  { href: '/taxa',             label: '→ Search & explore taxa',       desc: 'Compare top Kraken taxa across filtered sample groups' },
  { href: '/taxa/distribution',label: '→ Taxon distribution charts',   desc: 'View Kraken taxon abundances by dynasty, region, or subsistence' },
  { href: '/ai-query',         label: '→ AI query assistant',          desc: 'Ask questions in natural language' },
];

export default function DashboardPage() {
  const [data, setData] = useState<SummaryResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    setLoading(true);
    getSummary()
      .then(setData)
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const getBarChartOption = (title: string, groups: { group: string; count: number }[], labelAngle = 30) => {
    return {
      title: { text: title, textStyle: { fontSize: 14, color: '#374151' } },
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
      xAxis: {
        type: 'category',
        data: groups.map(d => d.group),
        axisLabel: { rotate: labelAngle, interval: 0, textStyle: { fontSize: 11 } }
      },
      yAxis: { type: 'value', name: 'Samples' },
      series: [
        {
          name: 'Samples',
          type: 'bar',
          data: groups.map(d => d.count),
          itemStyle: { color: '#6366f1', borderRadius: [4, 4, 0, 0] },
          label: { show: true, position: 'top', color: '#6b7280', fontSize: 10 }
        }
      ]
    };
  };

  return (
    <div className="space-y-10">
      {/* Header */}
      <div>
        <h1 className="text-3xl font-bold text-gray-900">EAAM Database</h1>
        <p className="mt-2 text-gray-500 max-w-2xl">
          East Asian Ancient Microbiome — explore microbial composition across
          periods, regions, archaeological contexts, and subsistence patterns.
        </p>
      </div>

      {/* States */}
      {error && (
        <div className="bg-red-50 text-red-700 border border-red-200 rounded-lg px-4 py-3 text-sm">
          Failed to load summary: {error}
        </div>
      )}

      {loading && !error && (
        <div className="space-y-8 animate-pulse">
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-[repeat(5,minmax(0,1fr))_minmax(12rem,1.3fr)] gap-4">
            {[1, 2, 3, 4, 5, 6].map((i) => (
              <div key={i} className="h-44 bg-gray-100 rounded-xl" />
            ))}
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="h-80 bg-gray-100 rounded-xl" />
            <div className="h-80 bg-gray-100 rounded-xl" />
          </div>
        </div>
      )}

      {data && !loading && (
        <>
          {/* Stats Cards */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-[repeat(5,minmax(0,1fr))_minmax(12rem,1.3fr)] gap-4">
            <StatCard label="Total Samples" value={data.sample_count} />
            <StatCard label="Total Taxa" value={data.taxon_count} />
            <StatCard label="Abundance Rows" value={data.abundance_count} />
            <StatCard label="Dynasties" value={data.dynasty_count} />
            <StatCard label="Provinces" value={data.province_count} />
            <section aria-labelledby="kraken-results-heading" className="bg-white rounded-xl border border-gray-200 p-4 xl:p-6 shadow-sm transition-shadow hover:shadow-md">
              <h2 id="kraken-results-heading" className="text-sm font-semibold text-gray-700">View Kraken results</h2>
              <nav aria-label="Kraken results" className="mt-3 flex flex-col gap-2 text-sm">
                <Link href="/samples" className="font-medium text-indigo-700 hover:text-indigo-800 hover:underline underline-offset-4">Sample profiles →</Link>
                <Link href="/taxa" className="font-medium text-indigo-700 hover:text-indigo-800 hover:underline underline-offset-4">Top taxa →</Link>
                <Link href="/taxa/distribution" className="font-medium text-indigo-700 hover:text-indigo-800 hover:underline underline-offset-4">Taxon distributions →</Link>
              </nav>
            </section>
          </div>

          {/* Charts */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <section aria-labelledby="bp-chart-title" className="min-w-0 rounded-xl border border-gray-200 bg-white p-6 shadow-sm">
              <h2 id="bp-chart-title" className="text-sm font-semibold text-gray-700">Samples by Estimated Year BP</h2>
              <p className="mt-1 text-xs text-gray-600">
                Older to younger · {data.sample_count - data.missing_estimated_year_bp_count} dated · {data.missing_estimated_year_bp_count} without a BP estimate
              </p>
              {data.estimated_year_bp_distribution.length > 0 ? (
                <>
                  <div className="overflow-x-auto" role="region" aria-label="Sample counts by BP value" tabIndex={0}>
                    <div style={{ minWidth: data.estimated_year_bp_distribution.length * 21 }}>
                      <ReactECharts option={getBarChartOption('', data.estimated_year_bp_distribution.map(row => ({
                        group: String(row.estimated_year_bp), count: row.count,
                      })), 55)} style={{ height: 280 }} opts={{ renderer: 'svg' }} />
                    </div>
                  </div>
                  <table className="sr-only">
                    <caption>Sample counts by estimated year BP</caption>
                    <thead><tr><th>Estimated year BP</th><th>Samples</th></tr></thead>
                    <tbody>{data.estimated_year_bp_distribution.map(row => (
                      <tr key={row.estimated_year_bp}><td>{row.estimated_year_bp}</td><td>{row.count}</td></tr>
                    ))}</tbody>
                  </table>
                </>
              ) : <p className="mt-4 text-sm text-gray-600">No BP estimates available.</p>}
            </section>
            <div className="bg-white rounded-xl border border-gray-200 p-6 shadow-sm">
              <ReactECharts 
                option={getBarChartOption('Samples by Province', data.province_distribution)} 
                style={{ height: 320 }} 
              />
            </div>
          </div>

          <SamplingMap locations={data.sample_locations} total={data.sample_count} />

          {/* Quick links */}
          <section aria-labelledby="explore-heading">
              <h2 id="explore-heading" className="text-base font-semibold text-gray-700 mb-3">Explore</h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {QUICK_LINKS.map(({ href, label, desc }) => (
                  <Link
                    key={href}
                    href={href}
                    className="block bg-white rounded-xl border border-gray-200 p-5 hover:border-indigo-300 hover:shadow-md transition-all group h-full"
                  >
                    <p className="text-sm font-medium text-indigo-700 group-hover:text-indigo-800">{label}</p>
                    <p className="text-xs text-gray-500 mt-1">{desc}</p>
                  </Link>
                ))}
              </div>
          </section>
        </>
      )}
    </div>
  );
}

'use client';

import { useLocale } from '@/components/LocaleProvider';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import dynamic from 'next/dynamic';
import { getSample, getSampleTaxa } from '@/lib/api';
import type { Sample, SampleTaxonProfileResult } from '@/types/api';
import AbundanceNote from '@/components/AbundanceNote';

const ReactECharts = dynamic(() => import('echarts-for-react'), { ssr: false });

const RANKS = ['', 'phylum', 'class', 'order', 'family', 'genus', 'species'];
const TOP_NS = [10, 20, 50];

function MetaRow({ label, value }: { label: string; value: string | number | null | undefined }) {
  return (
    <div className="flex gap-2 py-2 border-b border-gray-100 last:border-0 items-center hover:bg-gray-50 transition-colors px-2 -mx-2 rounded">
      <span className="w-1/3 text-xs font-medium text-gray-500 shrink-0">{label}</span>
      <span className="text-sm text-gray-900">{value ?? '—'}</span>
    </div>
  );
}

export default function SampleDetailPage() {
  const { locale, label, t } = useLocale();
  const { sample_id } = useParams<{ sample_id: string }>();
  const sampleId = decodeURIComponent(sample_id);

  const [sample, setSample]   = useState<Sample | null>(null);
  const [taxa, setTaxa]       = useState<SampleTaxonProfileResult[]>([]);
  const [rank, setRank]       = useState('genus'); // Default to genus for meaningful bar charts
  const [topN, setTopN]       = useState(20);
  
  const [loadingSample, setLoadingSample] = useState(true);
  const [loadingTaxa, setLoadingTaxa]     = useState(false);
  const [error, setError]                 = useState<string | null>(null);
  const [taxaError, setTaxaError] = useState<string | null>(null);

  // Load sample metadata
  useEffect(() => {
    setLoadingSample(true);
    setError(null);
    getSample(sampleId)
      .then(setSample)
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoadingSample(false));
  }, [sampleId]);

  // Load taxa
  useEffect(() => {
    // Only load taxa if sample loaded successfully (no error)
    if (error && !sample) return;
    
    setLoadingTaxa(true);
    setTaxaError(null);
    getSampleTaxa(sampleId, { rank: rank || undefined, top_n: topN })
      .then(setTaxa)
      .catch((e: Error) => { setTaxa([]); setTaxaError(e.message); })
      .finally(() => setLoadingTaxa(false));
  }, [sampleId, rank, topN, error, sample]);

  const chartOption = {
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      formatter: (params: { name: string; value: number }[]) => {
        const p = params[0];
        return `${p.name}<br/>${t('Abundance')}: ${(p.value * 100).toFixed(4)}%`;
      },
    },
    grid: { left: '3%', right: '4%', bottom: '15%', containLabel: true },
    xAxis: {
      type: 'category',
      data: taxa.map((t) => t.name),
      axisLabel: { rotate: 45, fontSize: 11, fontStyle: 'italic', interval: 0 },
    },
    yAxis: {
      type: 'value',
      name: t('Relative Abundance'),
      axisLabel: { formatter: (v: number) => `${(v * 100).toFixed(1)}%` },
    },
    series: [{
      type: 'bar',
      data: taxa.map((t) => t.relative_abundance_all),
      itemStyle: { color: '#6366f1', borderRadius: [4, 4, 0, 0] },
    }],
  };

  if (loadingSample) return (
    <div className="space-y-6">
      <div className="flex gap-4 items-center">
        <div className="h-6 w-24 bg-gray-200 rounded animate-pulse"></div>
        <div className="h-8 w-48 bg-gray-200 rounded animate-pulse"></div>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="h-96 bg-gray-100 rounded-xl animate-pulse lg:col-span-1" />
        <div className="h-96 bg-gray-100 rounded-xl animate-pulse lg:col-span-2" />
      </div>
    </div>
  );

  if (error || !sample) return (
    <div className="max-w-2xl mx-auto mt-12 bg-white rounded-xl border border-red-200 shadow-sm overflow-hidden text-center">
      <div className="bg-red-50 p-6 border-b border-red-200">
        <h2 className="text-xl font-bold text-red-800">{t('Sample Not Found')}</h2>
        <p className="text-sm text-red-600 mt-2">
          {error || t("Could not find any data for sample ID '{sampleId}'.", { sampleId })}
        </p>
      </div>
      <div className="p-6">
        <Link 
          href="/samples" 
          className="inline-flex items-center justify-center px-6 py-2.5 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition-colors font-medium shadow-sm"
        >
          {t('← Back to Samples List')}
        </Link>
      </div>
    </div>
  );

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex items-center gap-3 border-b border-gray-200 pb-4">
        <Link 
          href="/samples" 
          className="text-sm font-medium text-gray-500 hover:text-indigo-600 transition-colors flex items-center gap-1 bg-gray-50 hover:bg-gray-100 px-3 py-1.5 rounded-lg border border-gray-200"
        >
          {t('← Back')}
        </Link>
        <div className="h-6 w-px bg-gray-300 mx-2"></div>
        <h1 className="text-2xl font-bold text-gray-900 font-mono tracking-tight">{sample.sample_id}</h1>
        {sample.dynasty && (
          <span className="px-3 py-1 bg-indigo-100 text-indigo-800 text-xs font-semibold rounded-full border border-indigo-200 shadow-sm ml-2">
            {label(sample.dynasty)}
          </span>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Metadata Sidebar */}
        <div className="bg-white border border-gray-200 rounded-xl p-6 shadow-sm h-fit lg:col-span-1 sticky top-20">
          <h2 className="text-sm font-bold text-gray-800 mb-4 uppercase tracking-wider flex items-center gap-2">
            <span className="w-1.5 h-4 bg-indigo-500 rounded-full"></span>
            {t('Sample Metadata')}
          </h2>
          <div className="space-y-1">
            <MetaRow label={t('Dynasty')}        value={sample.dynasty && label(sample.dynasty)} />
            <MetaRow label={t('Period')}         value={sample.period} />
            <MetaRow label={t('Dynasty / context (BP)')} value={sample.dynasty_bp} />
            <MetaRow label={t('Sample date')} value={sample.date_raw} />
            <MetaRow label={t('Estimate (BP, 1950)')} value={sample.estimated_year_bp} />
            <MetaRow label={t('Range (BP)')} value={sample.older_bp != null && sample.younger_bp != null ? `${sample.older_bp}–${sample.younger_bp}` : null} />
            <MetaRow label={t('Uncertainty (± years)')} value={sample.error_bp} />
            <MetaRow label={t('Dating basis')} value={sample.date_basis} />
            <MetaRow label={t('Calendar estimate')} value={sample.estimated_year == null ? null : t(sample.estimated_year < 0 ? '{year} BCE' : '{year} CE', { year: Math.abs(sample.estimated_year) })} />
            <MetaRow label={t('Province')}       value={sample.province && label(sample.province)} />
            <MetaRow label={t('Region')}         value={sample.region && label(sample.region)} />
            <MetaRow label={t('Site')}           value={sample.site_name} />
            <MetaRow label={t('Lat / Lon')}      value={sample.latitude != null ? `${sample.latitude.toFixed(4)}, ${sample.longitude?.toFixed(4)}` : null} />
            <MetaRow label={t('Sex')}            value={sample.sex && label(sample.sex)} />
            <MetaRow label={t('Subsistence')}    value={sample.subsistence_pattern && label(sample.subsistence_pattern)} />
            <MetaRow label={t('Source / material')} value={sample.source} />
            <MetaRow label={t('Data accession')} value={sample.data_availability} />
            {sample.source_url && /^https?:\/\//i.test(sample.source_url) && <a href={sample.source_url} className="text-sm text-indigo-700 underline">{t('Source link')}</a>}
          </div>
        </div>

        {/* Chart and Table Area */}
        <div className="lg:col-span-2 space-y-6">
          <AbundanceNote />
          {sample.evidence && (
            <section className="rounded-xl border border-teal-200 bg-teal-50 p-5 text-sm text-teal-950 space-y-3">
              <h2 className="font-semibold">{t('Source evidence & quality')}</h2>
              <p>{t('Fragments: {total} · Classified: {percent}%', {
                total: sample.evidence.total_fragments.toLocaleString(locale),
                percent: (100 * sample.evidence.classified_fragments / sample.evidence.total_fragments).toFixed(3),
              })}</p>
              <p>{t('Coordinates follow the reviewed workbook mapping. Location precision is unverified. BP estimates use 1950 as the reference year.')}</p>
              {sample.evidence.date_status === 'individual_date_unverified' && <p className="font-semibold">{t('M224 has no verified individual date. The two site reference dates belong to M17 and M55.')}</p>}
              {sample.evidence.date_status === 'conflict_excluded' && <p className="font-semibold text-amber-900">{t('Date conflict: original BP value disagrees with the archaeological description. Excluded from normalized time statistics.')}</p>}
              {sample.evidence.flags.includes('duplicate_sheet1_reference_sheet2_primary') && <p className="font-semibold text-amber-900">{t('Duplicate Sheet1 ID with conflicting labels/sex. Sheet2 is primary; both original records are preserved below.')}</p>}
              <details>
                <summary className="cursor-pointer font-medium">{t('Original metadata and provenance')}</summary>
                <p className="mt-3 break-all text-xs">{t('Dataset: {id}', { id: sample.evidence.dataset_id })}</p>
                {sample.evidence.sheet1.map((row, index) => (
                  <div key={index} className="mt-3 rounded bg-white p-3">
                    <p className="font-semibold">{t('Sheet1 · row {row}', { row: String(row.excel_row) })}</p>
                    {Object.entries(row).filter(([key]) => key !== 'excel_row').map(([key, value]) => <MetaRow key={key} label={key} value={value} />)}
                  </div>
                ))}
                <div className="mt-3 rounded bg-white p-3">
                  <p className="font-semibold">{t('Sheet2 · original values before normalization')}</p>
                  {Object.entries(sample.evidence.sheet2).map(([key, value]) => <MetaRow key={key} label={key} value={value} />)}
                </div>
              </details>
            </section>
          )}
          {taxaError && <p role="alert" className="text-sm text-red-700">{t('Taxonomy could not load: {error}', { error: taxaError })}</p>}
          
          {/* Controls */}
          <div className="bg-white border border-gray-200 rounded-xl p-5 shadow-sm flex flex-wrap items-center justify-between gap-4">
            <h2 className="text-sm font-bold text-gray-800 uppercase tracking-wider flex items-center gap-2">
               <span className="w-1.5 h-4 bg-indigo-500 rounded-full"></span>
               {t('Microbiome Profile')}
            </h2>
            <div className="flex gap-4">
              <label className="flex items-center gap-2 text-sm text-gray-600">
                <span className="font-medium">{t('Rank')}</span>
                <select
                  value={rank}
                  onChange={(e) => setRank(e.target.value)}
                  className="border border-gray-200 rounded-lg px-3 py-1.5 text-sm bg-white focus:ring-2 focus:ring-indigo-300 outline-none w-32"
                >
                  {RANKS.map((r) => (
                    <option key={r} value={r}>{r ? label(r) : t('All ranks')}</option>
                  ))}
                </select>
              </label>
              <label className="flex items-center gap-2 text-sm text-gray-600">
                <span className="font-medium">{t('Show')}</span>
                <select
                  value={topN}
                  onChange={(e) => setTopN(Number(e.target.value))}
                  className="border border-gray-200 rounded-lg px-3 py-1.5 text-sm bg-white focus:ring-2 focus:ring-indigo-300 outline-none w-24"
                >
                  {TOP_NS.map((n) => <option key={n} value={n}>{t('Top {count}', { count: n })}</option>)}
                </select>
              </label>
            </div>
          </div>

          {/* Bar chart */}
          <div className="bg-white border border-gray-200 rounded-xl p-6 shadow-sm">
            {loadingTaxa ? (
              <div className="h-80 flex items-center justify-center">
                 <div className="text-indigo-500 flex flex-col items-center gap-3">
                   <div className="w-8 h-8 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin"></div>
                   <span className="text-sm font-medium">{t('Loading composition...')}</span>
                 </div>
              </div>
            ) : taxa.length > 0 ? (
              <ReactECharts option={chartOption} style={{ height: 350 }} />
            ) : (
              <div className="h-80 flex items-center justify-center flex-col gap-2">
                <span className="text-4xl">🧫</span>
                <span className="text-sm text-gray-400 font-medium">{t('No taxonomic records found for this rank.')}</span>
              </div>
            )}
          </div>

          {/* Taxa table */}
          <div className="bg-white border border-gray-200 rounded-xl shadow-sm overflow-hidden">
            <div className="px-6 py-4 border-b border-gray-100 flex justify-between items-center bg-gray-50">
              <h3 className="text-sm font-semibold text-gray-700">{t('Detailed Abundance ({count} taxa)', { count: taxa.length })}</h3>
            </div>
            <div className="overflow-x-auto max-h-[500px] overflow-y-auto">
              <table className="w-full text-left text-sm whitespace-nowrap">
                <thead className="bg-white border-b border-gray-200 sticky top-0 z-10 shadow-sm">
                  <tr>
                    {(['Taxon Name', 'Rank', 'Tax ID', 'Reads (Clade)', 'Rel. Abundance'] as const).map((h, i) => (
                      <th key={h} className={`px-4 py-3 text-xs font-bold text-gray-500 uppercase tracking-wider ${i > 2 ? 'text-right' : ''}`}>
                        {t(h)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {taxa.map((t) => (
                    <tr key={`${t.taxid}-${t.name}`} className="hover:bg-indigo-50/50 transition-colors">
                      <td className="px-4 py-2.5 italic text-gray-900 font-medium">{t.name}</td>
                      <td className="px-4 py-2.5">
                        <span className="px-2 py-0.5 bg-gray-100 text-gray-600 rounded text-xs font-medium border border-gray-200/60">
                          {label(t.rank)}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 font-mono text-xs text-gray-400">{t.taxid}</td>
                      <td className="px-4 py-2.5 text-right font-mono text-gray-600">{t.reads_all.toLocaleString(locale)}</td>
                      <td className="px-4 py-2.5 text-right font-mono font-medium text-indigo-700">
                        {(t.relative_abundance_all * 100).toFixed(4)}%
                      </td>
                    </tr>
                  ))}
                  {!loadingTaxa && taxa.length === 0 && (
                    <tr>
                      <td colSpan={5} className="px-4 py-8 text-center text-gray-400 text-sm">
                        {t('No records available to display in table.')}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

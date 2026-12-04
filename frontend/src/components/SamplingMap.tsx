'use client';

import { useState } from 'react';
import { useLocale } from '@/components/LocaleProvider';
import type { SampleLocation } from '@/types/api';

// Plate carrée with a standard parallel of about 34°N, matching the local basemap.
const WEST = 78, EAST = 132, SOUTH = 19, NORTH = 48;
const WIDTH = 864, HEIGHT = 560;
const LAND_LABELS = [
  { x: 88, y: 183.4, name: 'Tarim Basin' },
  { x: 384, y: 73.4, name: 'Gobi Desert' },
  { x: 192, y: 309, name: 'Tibetan Plateau' },
  { x: 432, y: 334.1, name: 'Sichuan Basin' },
] as const;
const SEA_LABELS = [
  { x: 728, y: 241.4, name: 'Yellow Sea' },
  { x: 772.8, y: 397.8, name: 'East China Sea' },
] as const;

interface Point {
  key: string;
  latitude: number;
  longitude: number;
  count: number;
  estimated: number;
  sites: Map<string, number>;
}

function groupLocations(locations: SampleLocation[]) {
  const points = new Map<string, Point>();
  for (const row of locations) {
    const key = [row.latitude, row.longitude].join(',');
    const point = points.get(key) ?? {
      key, latitude: row.latitude, longitude: row.longitude, count: 0, estimated: 0, sites: new Map<string, number>(),
    };
    const site = row.site_name || row.province || row.region || 'Unknown location';
    point.sites.set(site, (point.sites.get(site) ?? 0) + row.count);
    point.count += row.count;
    if (row.estimated) point.estimated += row.count;
    points.set(key, point);
  }
  return Array.from(points.values()).sort((a, b) => b.count - a.count || a.key.localeCompare(b.key));
}

function withinMap(point: Point) {
  return point.latitude >= SOUTH && point.latitude <= NORTH && point.longitude >= WEST && point.longitude <= EAST;
}

export default function SamplingMap({ locations, total }: { locations: SampleLocation[]; total: number }) {
  const { locale, label, t } = useLocale();
  const points = groupLocations(locations);
  const names = (point: Point) => [...point.sites.keys()].sort().map(label).join(locale === 'zh-CN' ? '、' : ', ');
  const [selection, setSelection] = useState('');
  const selected = points.find(p => p.key === selection) ?? points[0];
  const mapped = points.reduce((sum, p) => sum + p.count, 0);
  const estimated = points.reduce((sum, p) => sum + p.estimated, 0);
  const visible = points.filter(withinMap);
  // Paint small circles last so neighbouring larger circles cannot hide them completely.
  return (
    <section aria-labelledby="sampling-map-title" className="rounded-xl border border-gray-200 bg-white p-4 shadow-sm sm:p-6">
      <h2 id="sampling-map-title" className="text-base font-semibold text-gray-800">{t('Sampling Map')}</h2>
      <p className="mt-1 text-xs text-gray-600">{t('{reported} samples with reported coordinates · {estimated} estimated · {missing} without a location', { reported: mapped - estimated, estimated, missing: total - mapped })}</p>
      <div className="mt-4 grid gap-5 lg:grid-cols-[minmax(0,1fr)_16rem]">
        <div>
          <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} aria-label={t('East Asia sampling locations')} className="block w-full rounded-lg border border-slate-200">
            <image href="/maps/east-asia-physical.svg?v=2" width={WIDTH} height={HEIGHT} />
            <g textAnchor="middle" fontFamily="Georgia, serif" fontStyle="italic" fontSize={16} aria-hidden="true">
              <g fill="#60746f" stroke="#f2f0e7" strokeWidth={3} paintOrder="stroke">
                {LAND_LABELS.map(({ x, y, name }) => <text key={name} x={x} y={y}>{t(name)}</text>)}
              </g>
              <g fill="#577a87">
                {SEA_LABELS.map(({ x, y, name }) => <text key={name} x={x} y={y}>{t(name)}</text>)}
              </g>
            </g>
            {visible.map(point => {
              const x = (point.longitude - WEST) / (EAST - WEST) * WIDTH;
              const y = (NORTH - point.latitude) / (NORTH - SOUTH) * HEIGHT;
              const radius = 3 + Math.sqrt(point.count) * 1.8;
              const active = point === selected;
              return (
                <g key={point.key} transform={`translate(${x} ${y})`} role="button" tabIndex={0}
                  aria-label={t('{location}, {count} samples', { location: names(point), count: point.count })} aria-pressed={active}
                  className="cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-700"
                  onClick={() => setSelection(point.key)}
                  onKeyDown={event => {
                    if (event.key === 'Enter' || event.key === ' ') {
                      event.preventDefault();
                      setSelection(point.key);
                    }
                  }}>
                  <title>{names(point)} · {point.count}</title>
                  {active && <circle r={radius + 3} fill="none" stroke="#183c52" strokeWidth="2" />}
                  <circle r={radius} fill={point.estimated ? '#b86b19' : '#0b756e'} fillOpacity=".88" stroke="white" strokeWidth="1.6" />
                </g>
              );
            })}
          </svg>
          <div className="mt-2 flex flex-wrap justify-between gap-1 text-xs text-gray-600">
            <span>{t('{count} coordinate groups in view · Circle area increases with sample count', { count: visible.length })}</span>
            <a href="https://www.naturalearthdata.com/" className="underline">Natural Earth</a>
          </div>
        </div>
        <div className="min-w-0" aria-live="polite">
          {selected ? (
            <>
              <label htmlFor="map-location" className="text-sm font-semibold text-slate-800">{t('Location')}</label>
              <select id="map-location" value={selected.key} onChange={e => setSelection(e.target.value)}
                className="mt-2 block w-full rounded-md border border-gray-300 bg-white p-2 text-sm">
                {points.map(point => <option key={point.key} value={point.key}>{names(point)} ({point.count})</option>)}
              </select>
              <p className="mt-4 font-mono text-sm text-slate-700">{selected.latitude.toFixed(4)}° N · {selected.longitude.toFixed(4)}° E</p>
              <p className="mt-1 text-xs text-gray-600">{t(selected.sites.size === 1 ? '{count} samples · {sites} site at this coordinate' : '{count} samples · {sites} sites at this coordinate', { count: selected.count, sites: selected.sites.size })}</p>
              {selected.estimated > 0 && <p className="mt-1 text-xs text-amber-800">{t('{count} estimated from province or region', { count: selected.estimated })}</p>}
              {!withinMap(selected) && <p className="mt-1 text-xs text-gray-600">{t('Outside the map extent')}</p>}
              <ul className="mt-3 divide-y divide-gray-100 border-y border-gray-200 text-sm">
                {[...selected.sites].sort(([a], [b]) => a.localeCompare(b)).map(([site, count]) => (
                  <li key={site} className="flex justify-between gap-2 py-1.5"><span>{label(site)}</span><span className="tabular-nums">{count}</span></li>
                ))}
              </ul>
              <p className="mt-3 text-xs text-gray-500">{t('Reported coordinates may be shared by several sites. Site-level precision is unverified.')}</p>
            </>
          ) : <p className="text-sm text-gray-600">{t('No sample coordinates available.')}</p>}
        </div>
      </div>
    </section>
  );
}

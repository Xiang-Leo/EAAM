'use client';

import { useState } from 'react';
import type { SampleLocation } from '@/types/api';

// Plate carrée with a standard parallel of about 34°N, matching the local basemap.
const WEST = 78, EAST = 132, SOUTH = 19, NORTH = 48;
const WIDTH = 864, HEIGHT = 560;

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

function names(point: Point) {
  return [...point.sites.keys()].sort().join(', ');
}

export default function SamplingMap({ locations, total }: { locations: SampleLocation[]; total: number }) {
  const points = groupLocations(locations);
  const [selection, setSelection] = useState('');
  const selected = points.find(p => p.key === selection) ?? points[0];
  const mapped = points.reduce((sum, p) => sum + p.count, 0);
  const estimated = points.reduce((sum, p) => sum + p.estimated, 0);
  const visible = points.filter(withinMap);
  // Paint small circles last so neighbouring larger circles cannot hide them completely.
  return (
    <section aria-labelledby="sampling-map-title" className="rounded-xl border border-gray-200 bg-white p-4 shadow-sm sm:p-6">
      <h2 id="sampling-map-title" className="text-base font-semibold text-gray-800">Sampling Map</h2>
      <p className="mt-1 text-xs text-gray-600">{mapped - estimated} samples with reported coordinates · {estimated} estimated · {total - mapped} without a location</p>
      <div className="mt-4 grid gap-5 lg:grid-cols-[minmax(0,1fr)_16rem]">
        <div>
          <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} aria-label="East Asia sampling locations" className="block w-full rounded-lg border border-slate-200">
            <image href="/maps/east-asia-physical.svg" width={WIDTH} height={HEIGHT} />
            {visible.map(point => {
              const x = (point.longitude - WEST) / (EAST - WEST) * WIDTH;
              const y = (NORTH - point.latitude) / (NORTH - SOUTH) * HEIGHT;
              const radius = 3 + Math.sqrt(point.count) * 1.8;
              const active = point === selected;
              return (
                <g key={point.key} transform={`translate(${x} ${y})`} role="button" tabIndex={0}
                  aria-label={`${names(point)}, ${point.count} samples`} aria-pressed={active}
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
            <span>{visible.length} coordinate groups in view · Circle area increases with sample count</span>
            <a href="https://www.naturalearthdata.com/" className="underline">Natural Earth</a>
          </div>
        </div>
        <div className="min-w-0" aria-live="polite">
          {selected ? (
            <>
              <label htmlFor="map-location" className="text-sm font-semibold text-slate-800">Location</label>
              <select id="map-location" value={selected.key} onChange={e => setSelection(e.target.value)}
                className="mt-2 block w-full rounded-md border border-gray-300 bg-white p-2 text-sm">
                {points.map(point => <option key={point.key} value={point.key}>{names(point)} ({point.count})</option>)}
              </select>
              <p className="mt-4 font-mono text-sm text-slate-700">{selected.latitude.toFixed(4)}° N · {selected.longitude.toFixed(4)}° E</p>
              <p className="mt-1 text-xs text-gray-600">{selected.count} samples · {selected.sites.size} {selected.sites.size === 1 ? 'site' : 'sites'} at this coordinate</p>
              {selected.estimated > 0 && <p className="mt-1 text-xs text-amber-800">{selected.estimated} estimated from province or region</p>}
              {!withinMap(selected) && <p className="mt-1 text-xs text-gray-600">Outside the map extent</p>}
              <ul className="mt-3 divide-y divide-gray-100 border-y border-gray-200 text-sm">
                {[...selected.sites].sort(([a], [b]) => a.localeCompare(b)).map(([site, count]) => (
                  <li key={site} className="flex justify-between gap-2 py-1.5"><span>{site}</span><span className="tabular-nums">{count}</span></li>
                ))}
              </ul>
              <p className="mt-3 text-xs text-gray-500">Reported coordinates may be shared by several sites. Site-level precision is unverified.</p>
            </>
          ) : <p className="text-sm text-gray-600">No sample coordinates available.</p>}
        </div>
      </div>
    </section>
  );
}

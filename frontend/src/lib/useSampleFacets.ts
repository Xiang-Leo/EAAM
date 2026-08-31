'use client';

import { useEffect, useState } from 'react';
import { getSampleFacets } from './api';
import type { SampleFacets } from '@/types/api';

const empty: SampleFacets = { dynasty: [''], province: [''], region: [''], sex: [''], subsistence_pattern: [''] };

export function useSampleFacets() {
  const [options, setOptions] = useState<SampleFacets>(empty);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    getSampleFacets().then((data) => {
      if (active) setOptions({
        dynasty: ['', ...data.dynasty], province: ['', ...data.province],
        region: ['', ...data.region], sex: ['', ...data.sex],
        subsistence_pattern: ['', ...data.subsistence_pattern],
      });
    }).catch((reason: Error) => { if (active) setError(reason.message); });
    return () => { active = false; };
  }, []);
  return { options, error };
}

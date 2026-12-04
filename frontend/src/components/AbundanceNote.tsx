'use client';

import { useLocale } from '@/components/LocaleProvider';

export default function AbundanceNote() {
  const { t } = useLocale();

  return (
    <p className="rounded-lg border border-teal-100 bg-teal-50 px-4 py-3 text-xs leading-5 text-teal-900">
      {t('Relative abundance = taxon fragments / all sample fragments (classified + unclassified). Group statistics include zero detections in measured samples; samples without taxonomy data are excluded. Different ranks overlap and must not be added together. Detection alone does not establish ancient origin or disease.')}
    </p>
  );
}

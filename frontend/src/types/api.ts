// frontend/src/types/api.ts
// TypeScript 类型定义，与后端 Pydantic schemas 完全对应。

// ---------------------------------------------------------------------------
// Sample
// ---------------------------------------------------------------------------

export interface Sample {
  id: number;
  sample_id: string;
  province: string | null;
  region: string | null;
  dynasty: string | null;
  period: string | null;
  estimated_year: number | null;
  sex: string | null;
  subsistence_pattern: string | null;
  site_name: string | null;
  latitude: number | null;
  longitude: number | null;
  source: string | null;
  dynasty_bp: string | null;
  date_raw: string | null;
  date_basis: string | null;
  estimated_year_bp: number | null;
  older_bp: number | null;
  younger_bp: number | null;
  error_bp: number | null;
  source_url: string | null;
  data_availability: string | null;
  evidence: SampleEvidence | null;
}

export interface SampleEvidence {
  dataset_id: string;
  estimated_year_raw: string;
  date_status: string;
  total_fragments: number;
  classified_fragments: number;
  flags: string[];
  sheet2: Record<string, string | number | null>;
  sheet1: Record<string, string | number | null>[];
}

export interface SampleFacets {
  dynasty: string[];
  province: string[];
  region: string[];
  sex: string[];
  subsistence_pattern: string[];
}

/** GET /api/samples 响应体 */
export interface SampleListResponse {
  total: number;
  items: Sample[];
  page: number;
  size: number;
}

/** getSamples() 支持的过滤参数 */
export interface SampleFilterParams {
  dynasty?: string;
  province?: string;
  region?: string;
  sex?: string;
  subsistence_pattern?: string;
  limit?: number;
  offset?: number;
}

// ---------------------------------------------------------------------------
// Taxa
// ---------------------------------------------------------------------------

export interface TaxonSearchResult {
  taxid: string;
  name: string;
  rank: string;
  lvl_type: string;
}

export interface TopTaxonResult {
  taxid: string;
  name: string;
  rank: string;
  mean_abundance: number;
  median_abundance: number;
  sample_count: number;
  detected_sample_count: number;
  total_reads: number;
}

export interface GetTopTaxaParams {
  rank: string;
  dynasty?: string;
  province?: string;
  region?: string;
  sex?: string;
  subsistence_pattern?: string;
  top_n?: number;
  abundance_type?: string;
}

// ---------------------------------------------------------------------------
// Abundance / Distribution
// ---------------------------------------------------------------------------

export interface SampleTaxonProfileResult {
  taxid: string;
  name: string;
  rank: string;
  reads_all: number;
  reads_lvl: number;
  relative_abundance_all: number;
  relative_abundance_lvl: number;
}

export interface GetSampleTaxaParams {
  rank?: string;
  top_n?: number;
  abundance_type?: string;
}

export interface TaxonDistributionGroup {
  group: string;
  mean_abundance: number;
  median_abundance: number;
  min_abundance: number;
  max_abundance: number;
  sample_count: number;
}

export interface TaxonDistributionResponse {
  taxid: string;
  name: string;
  rank: string;
  group_by: string;
  data: TaxonDistributionGroup[];
}

export interface GetTaxonDistributionParams {
  group_by?: string;
  rank?: string;
  dynasty?: string;
  province?: string;
  region?: string;
  sex?: string;
  subsistence_pattern?: string;
  abundance_type?: string;
}

// ---------------------------------------------------------------------------
// Summary
// ---------------------------------------------------------------------------

export interface GroupCount {
  group: string;
  count: number;
}

export interface RankCount {
  rank: string;
  count: number;
}

export interface SampleLocation {
  latitude: number;
  longitude: number;
  province: string | null;
  region: string | null;
  dynasty: string | null;
  count: number;
  estimated?: boolean;
  site_name?: string | null;
}

export interface SummaryResponse {
  dataset: {
    id: string;
    name: string;
    created_at: string;
    metadata_sha256: string;
    policies: Record<string, unknown>;
    summary: {
      sample_count: number;
      total_fragments: number;
      classified_fragments: number;
      site_count: number;
      quality: { date_conflicts: number; duplicate_references: number; coordinates_swapped: number };
    };
  } | null;
  sample_count: number;
  taxon_count: number;
  abundance_count: number;
  dynasty_count: number;
  province_count: number;
  estimated_year_bp_distribution: { estimated_year_bp: number; count: number }[];
  missing_estimated_year_bp_count: number;
  dynasty_distribution: GroupCount[];
  province_distribution: GroupCount[];
  rank_distribution: RankCount[];
  sample_locations: SampleLocation[];
}

// ---------------------------------------------------------------------------
// AI Query
// ---------------------------------------------------------------------------

export interface SuggestedQueryPlan {
  intent: string;
  taxon_name: string | null;
  taxon_query: string | null;
  filters: Record<string, string>;
  group_by: string | null;
  rank: string | null;
  recommended_endpoint: string;
  confidence: number;
  notes: string;
}

export interface AIQueryResponse {
  question: string;
  status: string;
  message: string;
  suggested_query_plan: SuggestedQueryPlan;
}

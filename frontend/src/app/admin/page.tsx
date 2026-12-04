'use client';

import { useLocale } from '@/components/LocaleProvider';
import type { MessageKey, MessageValues } from '@/lib/i18n';
import { useEffect, useMemo, useState } from 'react';
import { Database, Download, Eye, FileUp, LogIn, Play, RefreshCw, Save, Shield, Trash2, UserPlus } from 'lucide-react';

type UploadItem = {
  id: number;
  original_filename: string;
  size_bytes: number;
  data_type: string;
  created_at: string;
};

type ImportJob = {
  id: number;
  upload_id: number;
  data_type: string;
  status: string;
  message: string | null;
  created_at: string;
  completed_at: string | null;
  has_error_report: boolean;
};

type BackupItem = {
  id: number;
  action: string;
  status: string;
  filename: string;
  size_bytes: number;
  message: string | null;
  created_at: string;
};

type AdminStats = {
  sample_count: number;
  taxon_count: number;
  taxonomy_abundance_count: number;
  functional_feature_count: number;
  functional_abundance_count: number;
  upload_count: number;
  import_job_count: number;
  backup_count: number;
  database_size_bytes: number;
  database_path: string;
  import_status_counts: Record<string, number>;
  functional_feature_counts: Record<string, number>;
};

type UploadPreview = {
  upload_id: number;
  filename: string;
  data_type: string;
  columns: string[];
  required_fields: string[];
  sample_columns: string[];
  preview_rows: Record<string, string>[];
  validation: string[];
};

type SampleItem = {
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
};

type AdminUserItem = {
  id: number;
  username: string;
  role: string;
  created_at: string;
};

type AuditLogItem = {
  id: number;
  username: string | null;
  action: string;
  target_type: string | null;
  target_id: string | null;
  status: string;
  detail: string | null;
  created_at: string;
};

const TOKEN_KEY = 'eaam_admin_token';

export default function AdminPage() {
  const { locale, label: localizeValue, t } = useLocale();
  const [token, setToken] = useState('');
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [dataType, setDataType] = useState('auto');
  const [uploads, setUploads] = useState<UploadItem[]>([]);
  const [jobs, setJobs] = useState<ImportJob[]>([]);
  const [backups, setBackups] = useState<BackupItem[]>([]);
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [samples, setSamples] = useState<SampleItem[]>([]);
  const [users, setUsers] = useState<AdminUserItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [preview, setPreview] = useState<UploadPreview | null>(null);
  const [fieldMapping, setFieldMapping] = useState<Record<string, string>>({});
  const [sampleQuery, setSampleQuery] = useState('');
  const [editingSample, setEditingSample] = useState<SampleItem | null>(null);
  const [newAdminUsername, setNewAdminUsername] = useState('');
  const [newAdminPassword, setNewAdminPassword] = useState('');
  const [backupLabel, setBackupLabel] = useState('manual');
  const [notice, setNotice] = useState<string | { key: MessageKey; values?: MessageValues }>('');
  const message = typeof notice === 'string' ? notice : t(notice.key, notice.values);

  function showMessage(key: MessageKey, values?: MessageValues) {
    setNotice({ key, values });
  }
  const [busy, setBusy] = useState(false);

  const authHeaders = useMemo(
    () => ({ Authorization: `Bearer ${token}` }),
    [token]
  );

  useEffect(() => {
    const stored = window.localStorage.getItem(TOKEN_KEY);
    if (stored) setToken(stored);
  }, []);

  useEffect(() => {
    if (token) {
      refresh();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  useEffect(() => {
    if (!token || !jobs.some((job) => job.status === 'running' || job.status === 'pending')) return;
    const timer = window.setInterval(() => {
      refresh(false);
    }, 5000);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, jobs]);

  async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
    const res = await fetch(path, {
      ...init,
      headers: {
        ...(token ? authHeaders : {}),
        ...(init.headers || {}),
      },
    });
    if (!res.ok) {
      let detail = `${res.status} ${res.statusText}`;
      try {
        const body = await res.json();
        detail = body.detail || detail;
      } catch {
        // keep default detail
      }
      throw new Error(detail);
    }
    return res.json() as Promise<T>;
  }

  async function login() {
    setBusy(true);
    setNotice('');
    try {
      const res = await fetch('/api/admin/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        if (body?.detail === 'Invalid username or password.') showMessage('Invalid username or password.');
        else if (typeof body?.detail === 'string') setNotice(body.detail);
        else showMessage('Login failed');
        return;
      }
      const body = await res.json();
      window.localStorage.setItem(TOKEN_KEY, body.token);
      setToken(body.token);
      setPassword('');
      showMessage('Logged in.');
    } catch (error: any) {
      setNotice(error.message);
    } finally {
      setBusy(false);
    }
  }

  async function refresh(showBusy = true) {
    if (showBusy) setBusy(true);
    setNotice('');
    try {
      const results = await Promise.allSettled([
        apiFetch<UploadItem[]>('/api/admin/uploads'),
        apiFetch<ImportJob[]>('/api/admin/imports'),
        apiFetch<BackupItem[]>('/api/admin/backups'),
        apiFetch<AdminStats>('/api/admin/stats'),
        apiFetch<SampleItem[]>(`/api/admin/samples?limit=25${sampleQuery ? `&q=${encodeURIComponent(sampleQuery)}` : ''}`),
        apiFetch<AdminUserItem[]>('/api/admin/users'),
        apiFetch<AuditLogItem[]>('/api/admin/audit-logs?limit=50'),
      ]);
      const [uploadData, jobData, backupData, statsData, sampleData, userData, auditData] = results;
      if (uploadData.status === 'fulfilled') setUploads(uploadData.value);
      if (jobData.status === 'fulfilled') setJobs(jobData.value);
      if (backupData.status === 'fulfilled') setBackups(backupData.value);
      if (statsData.status === 'fulfilled') setStats(statsData.value);
      if (sampleData.status === 'fulfilled') setSamples(sampleData.value);
      if (userData.status === 'fulfilled') setUsers(userData.value);
      if (auditData.status === 'fulfilled') setAuditLogs(auditData.value);

      const failures = results.filter((result) => result.status === 'rejected');
      if (failures.length > 0) {
        showMessage('{count} admin panel request(s) failed. Other sections were refreshed.', { count: failures.length });
      }
    } catch (error: any) {
      setNotice(error.message);
    } finally {
      if (showBusy) setBusy(false);
    }
  }

  async function upload() {
    if (!file) {
      showMessage('Choose a CSV or TSV file first.');
      return;
    }
    setBusy(true);
    setNotice('');
    try {
      const form = new FormData();
      form.append('file', file);
      form.append('data_type', dataType);
      await apiFetch<UploadItem>('/api/admin/uploads', {
        method: 'POST',
        body: form,
      });
      setFile(null);
      showMessage('Upload completed.');
      await refresh();
    } catch (error: any) {
      setNotice(error.message);
    } finally {
      setBusy(false);
    }
  }

  async function runImport(uploadId: number) {
    setBusy(true);
    setNotice('');
    try {
      const job = await apiFetch<ImportJob>(`/api/admin/uploads/${uploadId}/import`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ field_mapping: fieldMapping }),
      });
      showMessage('Import job {id} started. You can continue uploading while it runs.', { id: job.id });
      await refresh();
    } catch (error: any) {
      setNotice(error.message);
    } finally {
      setBusy(false);
    }
  }

  async function downloadReport(jobId: number, kind: 'log' | 'errors') {
    setNotice('');
    try {
      const res = await fetch(`/api/admin/imports/${jobId}/${kind}`, {
        headers: authHeaders,
      });
      if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `import_${jobId}_${kind}.txt`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (error: any) {
      setNotice(error.message);
    }
  }

  async function loadPreview(uploadId: number) {
    setBusy(true);
    setNotice('');
    try {
      const data = await apiFetch<UploadPreview>(`/api/admin/uploads/${uploadId}/preview`);
      setPreview(data);
      const defaults: Record<string, string> = {};
      for (const field of data.required_fields) defaults[field] = field;
      setFieldMapping(defaults);
    } catch (error: any) {
      setNotice(error.message);
    } finally {
      setBusy(false);
    }
  }

  async function deleteUpload(uploadItem: UploadItem) {
    const ok = window.confirm(t('Delete uploaded file {filename}? Any functional abundance records imported from this upload will also be removed.', { filename: uploadItem.original_filename }));
    if (!ok) return;
    setBusy(true);
    setNotice('');
    try {
      await apiFetch(`/api/admin/uploads/${uploadItem.id}`, { method: 'DELETE' });
      if (preview?.upload_id === uploadItem.id) setPreview(null);
      showMessage('Upload deleted.');
      await refresh();
    } catch (error: any) {
      setNotice(error.message);
    } finally {
      setBusy(false);
    }
  }

  async function saveSample() {
    if (!editingSample) return;
    setBusy(true);
    setNotice('');
    try {
      await apiFetch<SampleItem>(`/api/admin/samples/${editingSample.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(editingSample),
      });
      showMessage('Sample {sampleId} saved.', { sampleId: editingSample.sample_id });
      setEditingSample(null);
      await refresh();
    } catch (error: any) {
      setNotice(error.message);
    } finally {
      setBusy(false);
    }
  }

  async function createAdminUser() {
    setBusy(true);
    setNotice('');
    try {
      await apiFetch<AdminUserItem>('/api/admin/users', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: newAdminUsername, password: newAdminPassword, role: 'admin' }),
      });
      setNewAdminUsername('');
      setNewAdminPassword('');
      showMessage('Admin user created.');
      await refresh();
    } catch (error: any) {
      setNotice(error.message);
    } finally {
      setBusy(false);
    }
  }

  async function createBackup() {
    setBusy(true);
    setNotice('');
    try {
      const backup = await apiFetch<BackupItem>('/api/admin/backups', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ label: backupLabel }),
      });
      showMessage('Backup created: {filename}', { filename: backup.filename });
      await refresh();
    } catch (error: any) {
      setNotice(error.message);
    } finally {
      setBusy(false);
    }
  }

  async function downloadBackup(backupId: number) {
    setNotice('');
    try {
      const res = await fetch(`/api/admin/backups/${backupId}/download`, {
        headers: authHeaders,
      });
      if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `eaam_backup_${backupId}.db`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (error: any) {
      setNotice(error.message);
    }
  }

  async function deleteImportData(job: ImportJob) {
    const ok = window.confirm(t('Delete data imported by job {id}? This only removes functional abundance records for that upload.', { id: job.id }));
    if (!ok) return;
    setBusy(true);
    setNotice('');
    try {
      const deleted = await apiFetch<ImportJob>(`/api/admin/imports/${job.id}/data`, {
        method: 'DELETE',
      });
      if (deleted.message) setNotice(deleted.message);
      else showMessage('Imported data deleted.');
      await refresh();
    } catch (error: any) {
      setNotice(error.message);
    } finally {
      setBusy(false);
    }
  }

  function logout() {
    window.localStorage.removeItem(TOKEN_KEY);
    setToken('');
    setUploads([]);
    setJobs([]);
    setBackups([]);
    setStats(null);
    setSamples([]);
    setUsers([]);
    setAuditLogs([]);
    setPreview(null);
    showMessage('Logged out.');
  }

  function formatBytes(value: number): string {
    if (value < 1024) return `${value} B`;
    if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
    if (value < 1024 * 1024 * 1024) return `${(value / 1024 / 1024).toFixed(1)} MB`;
    return `${(value / 1024 / 1024 / 1024).toFixed(1)} GB`;
  }

  if (!token) {
    return (
      <div className="max-w-md mx-auto bg-white border border-gray-200 rounded-lg p-6 shadow-sm">
        <div className="flex items-center gap-2 mb-5">
          <Shield className="h-5 w-5 text-indigo-700" />
          <h1 className="text-xl font-semibold">{t('Admin Login')}</h1>
        </div>
        <div className="space-y-4">
          <label className="block">
            <span className="text-sm text-gray-600">{t('Username')}</span>
            <input
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm"
            />
          </label>
          <label className="block">
            <span className="text-sm text-gray-600">{t('Password')}</span>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm"
            />
          </label>
          <button
            onClick={login}
            disabled={busy}
            className="inline-flex items-center gap-2 rounded-md bg-indigo-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            <LogIn className="h-4 w-4" />
            {t('Login')}
          </button>
          {message && <p className="text-sm text-red-600">{message}</p>}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold">{t('Admin Console')}</h1>
          <p className="text-sm text-gray-500">{t('Upload template files, run imports, and review reports.')}</p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => refresh()}
            disabled={busy}
            className="inline-flex items-center gap-2 rounded-md border border-gray-300 bg-white px-3 py-2 text-sm"
          >
            <RefreshCw className="h-4 w-4" />
            {t('Refresh')}
          </button>
          <button
            onClick={logout}
            className="rounded-md border border-gray-300 bg-white px-3 py-2 text-sm"
          >
            {t('Logout')}
          </button>
        </div>
      </div>

      {message && (
        <div className="rounded-md border border-gray-200 bg-white px-4 py-3 text-sm text-gray-700">
          {message}
        </div>
      )}

      <section className="bg-white border border-gray-200 rounded-lg p-5 shadow-sm">
        <div className="flex items-center gap-2 mb-4">
          <Database className="h-5 w-5 text-indigo-700" />
          <h2 className="text-lg font-semibold">{t('Database Statistics')}</h2>
        </div>
        {stats ? (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {([
              ['Samples', stats.sample_count],
              ['Taxa', stats.taxon_count],
              ['Taxonomy records', stats.taxonomy_abundance_count],
              ['Functional records', stats.functional_abundance_count],
              ['Functional features', stats.functional_feature_count],
              ['Uploads', stats.upload_count],
              ['Import jobs', stats.import_job_count],
              ['Backups', stats.backup_count],
            ] as const).map(([label, value]) => (
              <div key={label} className="rounded-md border border-gray-200 px-3 py-3">
                <div className="text-xs text-gray-500">{t(label)}</div>
                <div className="mt-1 text-xl font-semibold">{value.toLocaleString(locale)}</div>
              </div>
            ))}
            <div className="rounded-md border border-gray-200 px-3 py-3 sm:col-span-2 lg:col-span-4">
              <div className="text-xs text-gray-500">{t('Database')}</div>
              <div className="mt-1 break-all text-sm text-gray-700">{stats.database_path}</div>
              <div className="mt-1 text-sm font-medium">{formatBytes(stats.database_size_bytes)}</div>
            </div>
          </div>
        ) : (
          <p className="text-sm text-gray-500">{t('Statistics are not loaded.')}</p>
        )}
      </section>

      <section className="bg-white border border-gray-200 rounded-lg p-5 shadow-sm">
        <h2 className="text-lg font-semibold mb-4">Database Backups</h2>
        <p className="mb-4 text-sm text-amber-800">
          {t('Backups use verified SQLite snapshots. Online restore is disabled for safety. Restore only in a maintenance window after stopping all writers and validating a separate recovery copy.')}
        </p>
        <div className="grid gap-4 md:grid-cols-[1fr_auto] md:items-end mb-5">
          <label className="block">
            <span className="text-sm text-gray-600">{t('Backup label')}</span>
            <input
              value={backupLabel}
              onChange={(e) => setBackupLabel(e.target.value)}
              className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm"
            />
          </label>
          <button
            onClick={createBackup}
            disabled={busy}
            className="inline-flex items-center justify-center gap-2 rounded-md bg-indigo-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            <Database className="h-4 w-4" />
            {t('Create Backup')}
          </button>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead className="border-b border-gray-200 text-left text-gray-500">
              <tr>
                <th className="py-2 pr-4">{t('ID')}</th>
                <th className="py-2 pr-4">{t('Action')}</th>
                <th className="py-2 pr-4">{t('File')}</th>
                <th className="py-2 pr-4">{t('Size')}</th>
                <th className="py-2 pr-4">{t('Created')}</th>
                <th className="py-2 pr-4">{t('Actions')}</th>
              </tr>
            </thead>
            <tbody>
              {backups.map((backup) => (
                <tr key={backup.id} className="border-b border-gray-100">
                  <td className="py-2 pr-4">{backup.id}</td>
                  <td className="py-2 pr-4">{localizeValue(backup.action)}</td>
                  <td className="py-2 pr-4">{backup.filename}</td>
                  <td className="py-2 pr-4">{formatBytes(backup.size_bytes)}</td>
                  <td className="py-2 pr-4">{new Date(backup.created_at).toLocaleString(locale)}</td>
                  <td className="py-2 pr-4">
                    <div className="flex gap-2">
                      <button
                        onClick={() => downloadBackup(backup.id)}
                        className="inline-flex items-center gap-1 rounded-md border border-gray-300 px-2 py-1 text-xs"
                      >
                        <Download className="h-3.5 w-3.5" />
                        {t('Download')}
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
              {backups.length === 0 && (
                <tr>
                  <td className="py-4 text-gray-500" colSpan={6}>{t('No backups yet.')}</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="bg-white border border-gray-200 rounded-lg p-5 shadow-sm">
        <h2 className="text-lg font-semibold mb-4">{t('Upload CSV / TSV')}</h2>
        <div className="grid gap-4 md:grid-cols-[1fr_220px_auto] md:items-end">
          <label className="block">
            <span className="text-sm text-gray-600">{t('File')}</span>
            <input
              type="file"
              accept=".csv,.tsv,text/csv,text/tab-separated-values"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm"
            />
          </label>
          <label className="block">
            <span className="text-sm text-gray-600">{t('Data type')}</span>
            <select
              value={dataType}
              onChange={(e) => setDataType(e.target.value)}
              className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm"
            >
              <option value="auto">{t('Auto')}</option>
              <option value="samples">{t('Samples metadata')}</option>
              <option value="gene_family">{t('KO gene family')}</option>
              <option value="pathway">{t('Pathway')}</option>
            </select>
          </label>
          <button
            onClick={upload}
            disabled={busy}
            className="inline-flex items-center justify-center gap-2 rounded-md bg-indigo-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            <FileUp className="h-4 w-4" />
            {t('Upload')}
          </button>
        </div>
      </section>

      {preview && (
        <section className="bg-white border border-gray-200 rounded-lg p-5 shadow-sm">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between mb-4">
            <div>
              <h2 className="text-lg font-semibold">{t('Import Preview')}</h2>
              <p className="text-sm text-gray-500">{preview.filename} · {localizeValue(preview.data_type)}</p>
            </div>
            <button
              onClick={() => runImport(preview.upload_id)}
              disabled={busy}
              className="inline-flex items-center justify-center gap-2 rounded-md bg-indigo-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            >
              <Play className="h-4 w-4" />
              {t('Import With Mapping')}
            </button>
          </div>

          {preview.validation.length > 0 && (
            <div className="mb-4 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
              {preview.validation.map((item) => <div key={item}>{item}</div>)}
            </div>
          )}

          <div className="grid gap-3 sm:grid-cols-3 mb-4">
            {preview.required_fields.map((field) => (
              <label key={field} className="block">
                <span className="text-sm text-gray-600">{localizeValue(field)}</span>
                <select
                  value={fieldMapping[field] || field}
                  onChange={(e) => setFieldMapping({ ...fieldMapping, [field]: e.target.value })}
                  className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm"
                >
                  {preview.columns.map((column) => (
                    <option key={column} value={column}>{column || t('(empty column)')}</option>
                  ))}
                </select>
              </label>
            ))}
          </div>

          <div className="overflow-x-auto">
            <table className="min-w-full text-xs">
              <thead className="border-b border-gray-200 text-left text-gray-500">
                <tr>
                  {preview.columns.slice(0, 8).map((column, index) => (
                    <th key={`${column}-${index}`} className="py-2 pr-4">{column || t('(empty)')}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {preview.preview_rows.map((row, index) => (
                  <tr key={index} className="border-b border-gray-100">
                    {preview.columns.slice(0, 8).map((column, colIndex) => (
                      <td key={`${column}-${colIndex}`} className="py-2 pr-4 max-w-[220px] truncate">
                        {row[column]}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <section className="bg-white border border-gray-200 rounded-lg p-5 shadow-sm">
        <h2 className="text-lg font-semibold mb-4">{t('Uploaded Files')}</h2>
        <div className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead className="border-b border-gray-200 text-left text-gray-500">
              <tr>
                <th className="py-2 pr-4">{t('ID')}</th>
                <th className="py-2 pr-4">{t('File')}</th>
                <th className="py-2 pr-4">{t('Type')}</th>
                <th className="py-2 pr-4">{t('Size')}</th>
                <th className="py-2 pr-4">{t('Uploaded')}</th>
                <th className="py-2 pr-4">{t('Action')}</th>
              </tr>
            </thead>
            <tbody>
              {uploads.map((item) => (
                <tr key={item.id} className="border-b border-gray-100">
                  <td className="py-2 pr-4">{item.id}</td>
                  <td className="py-2 pr-4">{item.original_filename}</td>
                  <td className="py-2 pr-4">{localizeValue(item.data_type)}</td>
                  <td className="py-2 pr-4">{item.size_bytes.toLocaleString(locale)}</td>
                  <td className="py-2 pr-4">{new Date(item.created_at).toLocaleString(locale)}</td>
                  <td className="py-2 pr-4">
                    <div className="flex gap-2">
                      <button
                        onClick={() => loadPreview(item.id)}
                        disabled={busy}
                        className="inline-flex items-center gap-1 rounded-md border border-gray-300 px-2 py-1 text-xs"
                      >
                        <Eye className="h-3.5 w-3.5" />
                        {t('Preview')}
                      </button>
                      <button
                        onClick={() => runImport(item.id)}
                        disabled={busy}
                        className="inline-flex items-center gap-1 rounded-md border border-gray-300 px-2 py-1 text-xs"
                      >
                        <Play className="h-3.5 w-3.5" />
                        {t('Import')}
                      </button>
                      <button
                        onClick={() => deleteUpload(item)}
                        disabled={busy}
                        className="inline-flex items-center gap-1 rounded-md border border-red-200 px-2 py-1 text-xs text-red-700 disabled:opacity-50"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        {t('Delete')}
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
              {uploads.length === 0 && (
                <tr>
                  <td className="py-4 text-gray-500" colSpan={6}>{t('No uploads yet.')}</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="bg-white border border-gray-200 rounded-lg p-5 shadow-sm">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between mb-4">
          <div>
            <h2 className="text-lg font-semibold">{t('Sample Metadata')}</h2>
            <p className="text-sm text-gray-500">{t('Edit core sample fields used by filters and visualizations.')}</p>
          </div>
          <div className="flex gap-2">
            <input
              value={sampleQuery}
              onChange={(e) => setSampleQuery(e.target.value)}
              placeholder={t('Search sample_id')}
              className="rounded-md border border-gray-300 px-3 py-2 text-sm"
            />
            <button
              onClick={() => refresh()}
              disabled={busy}
              className="rounded-md border border-gray-300 bg-white px-3 py-2 text-sm disabled:opacity-50"
            >
              {t('Search')}
            </button>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead className="border-b border-gray-200 text-left text-gray-500">
              <tr>
                <th className="py-2 pr-4">{t('Sample')}</th>
                <th className="py-2 pr-4">{t('Dynasty')}</th>
                <th className="py-2 pr-4">{t('Province')}</th>
                <th className="py-2 pr-4">{t('Region')}</th>
                <th className="py-2 pr-4">{t('Sex')}</th>
                <th className="py-2 pr-4">{t('Action')}</th>
              </tr>
            </thead>
            <tbody>
              {samples.map((sample) => (
                <tr key={sample.id} className="border-b border-gray-100">
                  <td className="py-2 pr-4">{sample.sample_id}</td>
                  <td className="py-2 pr-4">{sample.dynasty && localizeValue(sample.dynasty)}</td>
                  <td className="py-2 pr-4">{sample.province && localizeValue(sample.province)}</td>
                  <td className="py-2 pr-4">{sample.region && localizeValue(sample.region)}</td>
                  <td className="py-2 pr-4">{sample.sex && localizeValue(sample.sex)}</td>
                  <td className="py-2 pr-4">
                    <button
                      onClick={() => setEditingSample(sample)}
                      className="rounded-md border border-gray-300 px-2 py-1 text-xs"
                    >
                      {t('Edit')}
                    </button>
                  </td>
                </tr>
              ))}
              {samples.length === 0 && (
                <tr>
                  <td className="py-4 text-gray-500" colSpan={6}>{t('No samples found.')}</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        {editingSample && (
          <div className="mt-5 rounded-md border border-gray-200 p-4">
            <h3 className="text-sm font-semibold mb-3">{t('Editing {sampleId}', { sampleId: editingSample.sample_id })}</h3>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {[
                'sample_id',
                'province',
                'region',
                'dynasty',
                'period',
                'sex',
                'subsistence_pattern',
                'site_name',
                'source',
              ].map((field) => (
                <label key={field} className="block">
                  <span className="text-xs text-gray-500">{localizeValue(field)}</span>
                  <input
                    value={String((editingSample as any)[field] ?? '')}
                    onChange={(e) => setEditingSample({ ...editingSample, [field]: e.target.value } as SampleItem)}
                    className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm"
                  />
                </label>
              ))}
              {(['estimated_year', 'latitude', 'longitude'] as const).map((field) => (
                <label key={field} className="block">
                  <span className="text-xs text-gray-500">{localizeValue(field)}</span>
                  <input
                    type="number"
                    value={(editingSample[field] ?? '') as any}
                    onChange={(e) => setEditingSample({
                      ...editingSample,
                      [field]: e.target.value === '' ? null : Number(e.target.value),
                    })}
                    className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm"
                  />
                </label>
              ))}
            </div>
            <div className="mt-4 flex gap-2">
              <button
                onClick={saveSample}
                disabled={busy}
                className="inline-flex items-center gap-2 rounded-md bg-indigo-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
              >
                <Save className="h-4 w-4" />
                {t('Save')}
              </button>
              <button
                onClick={() => setEditingSample(null)}
                className="rounded-md border border-gray-300 px-4 py-2 text-sm"
              >
                {t('Cancel')}
              </button>
            </div>
          </div>
        )}
      </section>

      <section className="bg-white border border-gray-200 rounded-lg p-5 shadow-sm">
        <h2 className="text-lg font-semibold mb-4">{t('Administrators')}</h2>
        <div className="grid gap-3 md:grid-cols-[1fr_1fr_auto] md:items-end mb-5">
          <label className="block">
            <span className="text-sm text-gray-600">{t('Username')}</span>
            <input
              value={newAdminUsername}
              onChange={(e) => setNewAdminUsername(e.target.value)}
              className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm"
            />
          </label>
          <label className="block">
            <span className="text-sm text-gray-600">{t('Password')}</span>
            <input
              type="password"
              value={newAdminPassword}
              onChange={(e) => setNewAdminPassword(e.target.value)}
              className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm"
            />
          </label>
          <button
            onClick={createAdminUser}
            disabled={busy}
            className="inline-flex items-center justify-center gap-2 rounded-md bg-indigo-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            <UserPlus className="h-4 w-4" />
            {t('Add Admin')}
          </button>
        </div>
        <div className="flex flex-wrap gap-2">
          {users.map((user) => (
            <span key={user.id} className="rounded-md border border-gray-200 px-3 py-2 text-sm">
              {user.username} · {localizeValue(user.role)}
            </span>
          ))}
        </div>
      </section>

      <section className="bg-white border border-gray-200 rounded-lg p-5 shadow-sm">
        <h2 className="text-lg font-semibold mb-4">{t('Import Jobs')}</h2>
        <div className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead className="border-b border-gray-200 text-left text-gray-500">
              <tr>
                <th className="py-2 pr-4">{t('Job')}</th>
                <th className="py-2 pr-4">{t('Upload')}</th>
                <th className="py-2 pr-4">{t('Type')}</th>
                <th className="py-2 pr-4">{t('Status')}</th>
                <th className="py-2 pr-4">{t('Message')}</th>
                <th className="py-2 pr-4">{t('Reports')}</th>
              </tr>
            </thead>
            <tbody>
              {jobs.map((job) => (
                <tr key={job.id} className="border-b border-gray-100">
                  <td className="py-2 pr-4">{job.id}</td>
                  <td className="py-2 pr-4">{job.upload_id}</td>
                  <td className="py-2 pr-4">{localizeValue(job.data_type)}</td>
                  <td className="py-2 pr-4">
                    <span className={`rounded px-2 py-1 text-xs ${
                      job.status === 'success'
                        ? 'bg-emerald-50 text-emerald-700'
                        : job.status === 'failed'
                          ? 'bg-red-50 text-red-700'
                          : 'bg-amber-50 text-amber-700'
                    }`}>
                      {localizeValue(job.status)}
                    </span>
                  </td>
                  <td className="py-2 pr-4 max-w-md">{job.message}</td>
                  <td className="py-2 pr-4">
                    <div className="flex gap-2">
                      <button
                        onClick={() => downloadReport(job.id, 'log')}
                        className="inline-flex items-center gap-1 rounded-md border border-gray-300 px-2 py-1 text-xs"
                      >
                        <Download className="h-3.5 w-3.5" />
                        {t('Log')}
                      </button>
                      {job.has_error_report && (
                        <button
                          onClick={() => downloadReport(job.id, 'errors')}
                          className="inline-flex items-center gap-1 rounded-md border border-red-200 px-2 py-1 text-xs text-red-700"
                        >
                          <Download className="h-3.5 w-3.5" />
                          {t('Errors')}
                        </button>
                      )}
                      {['gene_family', 'pathway'].includes(job.data_type) && job.status !== 'deleted' && (
                        <button
                          onClick={() => deleteImportData(job)}
                          disabled={busy}
                          className="inline-flex items-center gap-1 rounded-md border border-red-200 px-2 py-1 text-xs text-red-700 disabled:opacity-50"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          {t('Delete Data')}
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
              {jobs.length === 0 && (
                <tr>
                  <td className="py-4 text-gray-500" colSpan={6}>{t('No import jobs yet.')}</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="bg-white border border-gray-200 rounded-lg p-5 shadow-sm">
        <h2 className="text-lg font-semibold mb-4">{t('Audit Logs')}</h2>
        <div className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead className="border-b border-gray-200 text-left text-gray-500">
              <tr>
                <th className="py-2 pr-4">{t('Time')}</th>
                <th className="py-2 pr-4">{t('User')}</th>
                <th className="py-2 pr-4">{t('Action')}</th>
                <th className="py-2 pr-4">{t('Target')}</th>
                <th className="py-2 pr-4">{t('Status')}</th>
                <th className="py-2 pr-4">{t('Detail')}</th>
              </tr>
            </thead>
            <tbody>
              {auditLogs.map((log) => (
                <tr key={log.id} className="border-b border-gray-100">
                  <td className="py-2 pr-4">{new Date(log.created_at).toLocaleString(locale)}</td>
                  <td className="py-2 pr-4">{log.username}</td>
                  <td className="py-2 pr-4">{localizeValue(log.action)}</td>
                  <td className="py-2 pr-4">{log.target_type && localizeValue(log.target_type)}:{log.target_id}</td>
                  <td className="py-2 pr-4">{localizeValue(log.status)}</td>
                  <td className="py-2 pr-4 max-w-md truncate">{log.detail}</td>
                </tr>
              ))}
              {auditLogs.length === 0 && (
                <tr>
                  <td className="py-4 text-gray-500" colSpan={6}>{t('No audit logs yet.')}</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

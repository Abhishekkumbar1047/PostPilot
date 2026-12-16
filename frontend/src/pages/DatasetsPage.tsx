import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Database,
  FileSpreadsheet,
  Search,
  UploadCloud,
  X,
} from 'lucide-react';
import { Button } from '../components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import { EmptyState, LoadingSpinner } from '../components/ui/Feedback';
import { Badge, Input, Select } from '../components/ui/FormControls';
import { useToast } from '../hooks/useToast';
import { datasetService } from '../services/stageServices';
import { ApiClientError } from '../types/api';
import type { DatasetItem, LocalFilePreview } from '../types/dataset';

const MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024; // 10 MB

async function readFileText(file: File): Promise<string> {
  if (typeof file.text === 'function') {
    return file.text();
  }
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(typeof reader.result === 'string' ? reader.result : '');
    reader.onerror = () => reject(new Error('Unable to read the selected file.'));
    reader.readAsText(file);
  });
}

function parseCsvPreview(text: string): { headers: string[]; rows: Array<Record<string, string>>; totalRows: number } {
  const lines = text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  if (lines.length === 0) {
    throw new Error('CSV file is empty.');
  }
  const headers = (lines[0] ?? '').split(',').map((h) => h.trim().replace(/^"|"$/g, ''));
  const dataLines = lines.slice(1);
  const rows = dataLines.slice(0, 5).map((line) => {
    const values = line.split(',').map((v) => v.trim().replace(/^"|"$/g, ''));
    const record: Record<string, string> = {};
    headers.forEach((header, idx) => {
      record[header || `col_${idx + 1}`] = values[idx] ?? '';
    });
    return record;
  });
  return { headers, rows, totalRows: dataLines.length };
}

function parseJsonPreview(text: string): { headers: string[]; rows: Array<Record<string, string>>; totalRows: number } {
  const parsed: unknown = JSON.parse(text);
  const arrayData = Array.isArray(parsed)
    ? parsed
    : typeof parsed === 'object' && parsed !== null
      ? [parsed]
      : null;

  if (!arrayData || arrayData.length === 0) {
    throw new Error('JSON file contains no records.');
  }

  const firstObj = arrayData[0];
  const headers =
    typeof firstObj === 'object' && firstObj !== null ? Object.keys(firstObj) : ['value'];

  const rows = arrayData.slice(0, 5).map((entry) => {
    if (typeof entry !== 'object' || entry === null) {
      return { value: String(entry) };
    }
    const row: Record<string, string> = {};
    headers.forEach((h) => {
      const val = (entry as Record<string, unknown>)[h];
      row[h] = typeof val === 'string' ? val : JSON.stringify(val ?? '');
    });
    return row;
  });

  return { headers, rows, totalRows: arrayData.length };
}

export const DatasetsPage: React.FC = () => {
  const { showToast } = useToast();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [totalDatasets, setTotalDatasets] = useState(0);
  const [loadingList, setLoadingList] = useState(true);
  const [unavailableReason, setUnavailableReason] = useState<string | null>(null);

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');

  const [isDragging, setIsDragging] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [filePreview, setFilePreview] = useState<LocalFilePreview | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [uploadProgress, setUploadProgress] = useState<number>(0);
  const [isUploading, setIsUploading] = useState(false);

  const loadDatasets = useCallback(
    async (signal?: AbortSignal) => {
      setLoadingList(true);
      try {
        const res = await datasetService.listDatasets(search.trim() || undefined, signal);
        if (!signal?.aborted) {
          setDatasets(res.items);
          setTotalDatasets(res.total);
          setUnavailableReason(null);
        }
      } catch (err) {
        if (err instanceof ApiClientError && err.isAborted) return;
        setDatasets([]);
        setTotalDatasets(0);
        setUnavailableReason(
          err instanceof ApiClientError && err.status !== 404 && err.status !== 0
            ? err.detail
            : 'Dataset & Exemplar API (/api/v1/exemplars) is scheduled for Stage 7.',
        );
      } finally {
        if (!signal?.aborted) {
          setLoadingList(false);
        }
      }
    },
    [search],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadDatasets(controller.signal);
    return () => controller.abort();
  }, [loadDatasets]);

  const inspectSelectedFile = async (file: File) => {
    setFileError(null);
    setFilePreview(null);
    setUploadProgress(0);

    const lowerName = file.name.toLowerCase();
    const isCsv = lowerName.endsWith('.csv');
    const isJson = lowerName.endsWith('.json');
    if (!isCsv && !isJson) {
      setSelectedFile(null);
      setFileError('Only .csv and .json dataset files are supported.');
      return;
    }

    if (file.size === 0) {
      setSelectedFile(null);
      setFileError('The selected file is empty.');
      return;
    }

    if (file.size > MAX_FILE_SIZE_BYTES) {
      setSelectedFile(null);
      setFileError('File exceeds the 10 MB maximum upload size.');
      return;
    }

    try {
      const text = await readFileText(file);
      const parsed = isCsv ? parseCsvPreview(text) : parseJsonPreview(text);
      setSelectedFile(file);
      setFilePreview({
        fileName: file.name,
        fileSizeBytes: file.size,
        fileType: isCsv ? 'csv' : 'json',
        rowCount: parsed.totalRows,
        headers: parsed.headers,
        sampleRows: parsed.rows,
      });
    } catch (err) {
      setSelectedFile(null);
      setFileError(err instanceof Error ? err.message : 'Unable to parse selected file.');
    }
  };

  const handleDrop = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    const dropped = event.dataTransfer.files[0];
    if (dropped) {
      void inspectSelectedFile(dropped);
    }
  };

  const handleUpload = async () => {
    if (!selectedFile) return;
    setIsUploading(true);
    setUploadProgress(25);
    try {
      await datasetService.uploadDataset(selectedFile);
      setUploadProgress(100);
      showToast({
        title: 'Dataset uploaded',
        description: `${selectedFile.name} submitted for processing.`,
        variant: 'success',
      });
      setSelectedFile(null);
      setFilePreview(null);
      await loadDatasets();
    } catch (err) {
      setUploadProgress(0);
      const detail =
        err instanceof ApiClientError && (err.status === 404 || err.status === 0)
          ? 'Dataset upload endpoint (/api/v1/exemplars/upload) is not yet active (scheduled for Stage 7).'
          : err instanceof ApiClientError
            ? err.detail
            : 'Upload failed.';
      setFileError(detail);
      showToast({ title: 'Upload unavailable', description: detail, variant: 'warning' });
    } finally {
      setIsUploading(false);
    }
  };

  const filteredDatasets = useMemo(() => {
    return datasets.filter((d) => {
      const matchesSearch =
        !search.trim() ||
        d.name.toLowerCase().includes(search.toLowerCase()) ||
        d.topic_category.toLowerCase().includes(search.toLowerCase());
      const matchesStatus = statusFilter === 'all' || d.status === statusFilter;
      return matchesSearch && matchesStatus;
    });
  }, [datasets, search, statusFilter]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Dataset Management</h1>
        <p className="mt-1 text-sm text-slate-600">
          Validate and preview CSV/JSON datasets locally and connect to Stage 7 exemplar ingestion.
        </p>
      </div>

      {/* Upload & Local Preview */}
      <Card>
        <CardHeader>
          <CardTitle>Upload Dataset (CSV / JSON)</CardTitle>
          <CardDescription>
            Drag and drop a `.csv` or `.json` file (max 10 MB) to inspect its structure before
            upload.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={handleDrop}
            className={`flex flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition-colors ${
              isDragging
                ? 'border-brand-600 bg-brand-50/70'
                : 'border-slate-300 bg-surface-50 hover:border-slate-400'
            }`}
          >
            <UploadCloud className="h-8 w-8 text-brand-600" aria-hidden="true" />
            <p className="mt-3 text-sm font-medium text-slate-900">
              Drag and drop your dataset file here, or browse from disk
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Accepted formats: CSV, JSON • Zero LinkedIn scraping policy enforced
            </p>
            <input
              ref={fileInputRef}
              type="file"
              accept=".csv,.json,text/csv,application/json"
              aria-label="Select dataset file"
              className="hidden"
              onChange={(e) => {
                const chosen = e.target.files?.[0];
                if (chosen) void inspectSelectedFile(chosen);
              }}
            />
            <Button
              variant="outline"
              size="sm"
              className="mt-4"
              onClick={() => fileInputRef.current?.click()}
            >
              Choose File
            </Button>
          </div>

          {fileError && (
            <div
              role="alert"
              className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
            >
              {fileError}
            </div>
          )}

          {filePreview && (
            <div className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <FileSpreadsheet className="h-5 w-5 text-brand-600" />
                  <div>
                    <p className="text-sm font-semibold text-slate-900">{filePreview.fileName}</p>
                    <p className="text-xs text-slate-500">
                      {filePreview.fileType.toUpperCase()} • {filePreview.rowCount} rows •{' '}
                      {(filePreview.fileSizeBytes / 1024).toFixed(1)} KB
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    isLoading={isUploading}
                    onClick={() => void handleUpload()}
                  >
                    Upload to Backend
                  </Button>
                  <button
                    type="button"
                    aria-label="Clear selected file"
                    onClick={() => {
                      setSelectedFile(null);
                      setFilePreview(null);
                      setUploadProgress(0);
                    }}
                    className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
              </div>

              {uploadProgress > 0 && (
                <div className="space-y-1">
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="h-full bg-brand-600 transition-all"
                      style={{ width: `${uploadProgress}%` }}
                    />
                  </div>
                </div>
              )}

              <div className="overflow-x-auto rounded-xl border border-slate-200">
                <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                  <thead className="bg-surface-50 text-slate-600">
                    <tr>
                      {filePreview.headers.map((header) => (
                        <th key={header} className="px-3 py-2 font-semibold">
                          {header}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 bg-white">
                    {filePreview.sampleRows.map((row, idx) => (
                      <tr key={idx}>
                        {filePreview.headers.map((header) => (
                          <td
                            key={header}
                            className="max-w-[200px] truncate px-3 py-2 text-slate-700"
                          >
                            {row[header] ?? ''}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Dataset List & Stats */}
      <Card>
        <CardHeader className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div>
            <CardTitle>Indexed Datasets &amp; Exemplars</CardTitle>
            <CardDescription>Total records reported by backend: {totalDatasets}</CardDescription>
          </div>
          <div className="flex flex-wrap gap-3">
            <Input
              label="Search"
              placeholder="Filter datasets..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              rightElement={<Search className="h-4 w-4 text-slate-400" />}
            />
            <Select
              label="Status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              options={[
                { value: 'all', label: 'All Statuses' },
                { value: 'indexed', label: 'Indexed' },
                { value: 'pending', label: 'Pending' },
                { value: 'failed', label: 'Failed' },
              ]}
            />
          </div>
        </CardHeader>
        <CardContent>
          {loadingList ? (
            <div className="py-12">
              <LoadingSpinner label="Checking indexed datasets..." />
            </div>
          ) : filteredDatasets.length > 0 ? (
            <div className="divide-y divide-slate-100">
              {filteredDatasets.map((item) => (
                <div key={item.id} className="flex items-center justify-between gap-4 py-3">
                  <div>
                    <p className="text-sm font-semibold text-slate-900">{item.name}</p>
                    <p className="text-xs text-slate-500">
                      {item.source_type} • {item.post_format} • {item.record_count} records
                    </p>
                  </div>
                  <Badge variant={item.status === 'indexed' ? 'success' : 'warning'}>
                    {item.status}
                  </Badge>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState
              icon={<Database className="h-6 w-6" />}
              badgeText={unavailableReason ? 'Pending Stage 7' : 'Empty'}
              title="No dataset records available yet"
              description={
                unavailableReason ??
                'Upload and index your first curated dataset in Stage 7 to see statistics and previews.'
              }
            />
          )}
        </CardContent>
      </Card>
    </div>
  );
};

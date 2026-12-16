import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Database,
  Eye,
  FileSpreadsheet,
  Layers,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  UploadCloud,
  X,
} from 'lucide-react';
import { Button } from '../components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import { EmptyState, LoadingSpinner, Modal } from '../components/ui/Feedback';
import { Badge, Input, Select } from '../components/ui/FormControls';
import { useToast } from '../hooks/useToast';
import { datasetsApiService } from '../services/datasetService';
import { ragService } from '../services/ragService';
import { ApiClientError } from '../types/api';
import type {
  LocalFilePreview,
  Stage7DatasetRecord,
  Stage7DatasetSummary,
} from '../types/dataset';
import type { DatasetIndexResponse } from '../types/rag';
import { formatDateTime } from '../utils/validation';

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

function parseCsvPreview(
  text: string,
): { headers: string[]; rows: Array<Record<string, string>>; totalRows: number } {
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

function parseJsonPreview(
  text: string,
): { headers: string[]; rows: Array<Record<string, string>>; totalRows: number } {
  const parsed: unknown = JSON.parse(text);
  let arrayData: unknown[] | null = null;
  if (Array.isArray(parsed)) {
    arrayData = parsed;
  } else if (typeof parsed === 'object' && parsed !== null) {
    const recordObj = parsed as Record<string, unknown>;
    for (const key of ['records', 'posts', 'data', 'items', 'dataset']) {
      if (Array.isArray(recordObj[key])) {
        arrayData = recordObj[key] as unknown[];
        break;
      }
    }
  }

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

function statusBadgeVariant(status: string): 'success' | 'warning' | 'danger' | 'default' {
  if (status === 'completed') return 'success';
  if (status === 'partial_success') return 'warning';
  if (status === 'failed') return 'danger';
  return 'default';
}

function formatErrorMessage(err: unknown, fallback: string): string {
  if (!(err instanceof ApiClientError)) return fallback;
  if (err.errorCode === 'SESSION_EXPIRED') return 'Your session has expired. Please sign in again.';
  if (err.errorCode === 'REQUEST_TIMEOUT') return 'Request timed out before finishing processing.';
  if (err.errorCode === 'NETWORK_ERROR') {
    return 'Unable to reach the PostPilot backend API. Verify the server is running.';
  }
  return err.detail;
}

export const DatasetsPage: React.FC = () => {
  const { showToast } = useToast();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const uploadAbortRef = useRef<AbortController | null>(null);
  const detailAbortRef = useRef<AbortController | null>(null);

  const [datasets, setDatasets] = useState<Stage7DatasetSummary[]>([]);
  const [totalDatasets, setTotalDatasets] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 10;
  const [loadingList, setLoadingList] = useState(true);
  const [listError, setListError] = useState<string | null>(null);

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [sortBy, setSortBy] = useState<'created_at' | 'name' | 'total_records'>('created_at');

  const [isDragging, setIsDragging] = useState(false);
  const [customName, setCustomName] = useState('');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [filePreview, setFilePreview] = useState<LocalFilePreview | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [isUploading, setIsUploading] = useState(false);

  const [selectedDataset, setSelectedDataset] = useState<Stage7DatasetSummary | null>(null);
  const [records, setRecords] = useState<Stage7DatasetRecord[]>([]);
  const [recordsTotal, setRecordsTotal] = useState(0);
  const [recordsPage, setRecordsPage] = useState(1);
  const recordsPageSize = 10;
  const [loadingDetails, setLoadingDetails] = useState(false);
  const [reprocessingId, setReprocessingId] = useState<string | null>(null);

  const [deleteTarget, setDeleteTarget] = useState<Stage7DatasetSummary | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const [indexMap, setIndexMap] = useState<Record<string, DatasetIndexResponse>>({});
  const [indexingId, setIndexingId] = useState<string | null>(null);

  const loadDatasets = useCallback(
    async (signal?: AbortSignal) => {
      setLoadingList(true);
      try {
        const [res, indexes] = await Promise.all([
          datasetsApiService.listDatasets(
            {
              page,
              page_size: pageSize,
              sort_by: sortBy,
              sort_order: sortBy === 'name' ? 'asc' : 'desc',
              status: statusFilter,
              search: search.trim() || undefined,
            },
            signal,
          ),
          ragService.listIndexes(signal).catch(() => [] as DatasetIndexResponse[]),
        ]);
        if (!signal?.aborted) {
          setDatasets(res.items);
          setTotalDatasets(res.total);
          const nextMap: Record<string, DatasetIndexResponse> = {};
          for (const idx of indexes) {
            nextMap[idx.dataset_id] = idx;
          }
          setIndexMap(nextMap);
          setListError(null);
        }
      } catch (err) {
        if (err instanceof ApiClientError && err.isAborted) return;
        if (!signal?.aborted) {
          setDatasets([]);
          setTotalDatasets(0);
          setListError(formatErrorMessage(err, 'Unable to load datasets.'));
        }
      } finally {
        if (!signal?.aborted) {
          setLoadingList(false);
        }
      }
    },
    [page, sortBy, statusFilter, search],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadDatasets(controller.signal);
    return () => {
      controller.abort();
      uploadAbortRef.current?.abort();
      detailAbortRef.current?.abort();
    };
  }, [loadDatasets]);

  const loadDatasetDetailsAndRecords = async (datasetId: string, nextRecordPage = 1) => {
    detailAbortRef.current?.abort();
    const controller = new AbortController();
    detailAbortRef.current = controller;

    setLoadingDetails(true);
    try {
      const [detail, recs] = await Promise.all([
        datasetsApiService.getDatasetDetails(datasetId, controller.signal),
        datasetsApiService.getDatasetRecords(
          datasetId,
          { page: nextRecordPage, page_size: recordsPageSize },
          controller.signal,
        ),
      ]);
      if (!controller.signal.aborted) {
        setSelectedDataset(detail);
        setRecords(recs.items);
        setRecordsTotal(recs.total);
        setRecordsPage(recs.page);
      }
    } catch (err) {
      if (err instanceof ApiClientError && err.isAborted) return;
      const msg = formatErrorMessage(err, 'Unable to load dataset records.');
      showToast({ title: 'Load failed', description: msg, variant: 'error' });
    } finally {
      if (!controller.signal.aborted) {
        setLoadingDetails(false);
      }
    }
  };

  const inspectSelectedFile = async (file: File) => {
    setFileError(null);
    setFilePreview(null);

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
    if (!selectedFile || isUploading) return;
    uploadAbortRef.current?.abort();
    const controller = new AbortController();
    uploadAbortRef.current = controller;

    setIsUploading(true);
    setFileError(null);
    try {
      const uploaded = await datasetsApiService.uploadDataset(
        selectedFile,
        customName.trim() || undefined,
        controller.signal,
      );
      if (controller.signal.aborted) return;

      showToast({
        title:
          uploaded.status === 'failed'
            ? 'Processed with errors'
            : uploaded.status === 'partial_success'
              ? 'Processed with warnings/duplicates'
              : 'Dataset processed',
        description: `${uploaded.name}: ${uploaded.processed_records} accepted of ${uploaded.total_records} total records.`,
        variant: uploaded.status === 'failed' ? 'warning' : 'success',
      });
      setSelectedFile(null);
      setFilePreview(null);
      setCustomName('');
      setSelectedDataset(uploaded);
      await loadDatasetDetailsAndRecords(uploaded.id, 1);
      await loadDatasets();
    } catch (err) {
      if (err instanceof ApiClientError && err.isAborted) return;
      const detail = formatErrorMessage(err, 'Dataset upload failed.');
      setFileError(detail);
      showToast({ title: 'Upload failed', description: detail, variant: 'error' });
    } finally {
      if (!controller.signal.aborted) {
        setIsUploading(false);
      }
    }
  };

  const handleReprocess = async (dataset: Stage7DatasetSummary) => {
    if (reprocessingId) return;
    setReprocessingId(dataset.id);
    try {
      const updated = await datasetsApiService.reprocessDataset(dataset.id);
      showToast({
        title: 'Dataset reprocessed',
        description: `${updated.name}: ${updated.processed_records} accepted records.`,
        variant: 'success',
      });
      await loadDatasets();
      if (selectedDataset?.id === dataset.id) {
        await loadDatasetDetailsAndRecords(dataset.id, 1);
      }
    } catch (err) {
      const detail = formatErrorMessage(err, 'Reprocessing failed.');
      showToast({ title: 'Reprocess failed', description: detail, variant: 'error' });
    } finally {
      setReprocessingId(null);
    }
  };

  const handleBuildIndex = async (dataset: Stage7DatasetSummary) => {
    if (indexingId) return;
    setIndexingId(dataset.id);
    try {
      const idx = await ragService.buildDatasetIndex(dataset.id);
      setIndexMap((prev) => ({ ...prev, [dataset.id]: idx }));
      showToast({
        title: 'Semantic index built',
        description: `Indexed ${idx.vector_count} vectors with ${idx.embedding_model} (${idx.embedding_dimension}d).`,
        variant: 'success',
      });
    } catch (err) {
      const detail = formatErrorMessage(err, 'Semantic indexing failed.');
      showToast({ title: 'Indexing failed', description: detail, variant: 'error' });
      try {
        const refreshed = await ragService.getDatasetIndexStatus(dataset.id);
        setIndexMap((prev) => ({ ...prev, [dataset.id]: refreshed }));
      } catch {
        // Non-blocking refresh
      }
    } finally {
      setIndexingId(null);
    }
  };

  const handleDeleteIndex = async (dataset: Stage7DatasetSummary) => {
    if (indexingId) return;
    setIndexingId(dataset.id);
    try {
      await ragService.deleteDatasetIndex(dataset.id);
      setIndexMap((prev) => {
        const copy = { ...prev };
        delete copy[dataset.id];
        return copy;
      });
      showToast({
        title: 'Semantic index removed',
        description: `Removed FAISS index for ${dataset.name}.`,
        variant: 'success',
      });
    } catch (err) {
      const detail = formatErrorMessage(err, 'Failed deleting semantic index.');
      showToast({ title: 'Remove index failed', description: detail, variant: 'error' });
    } finally {
      setIndexingId(null);
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget || isDeleting) return;
    setIsDeleting(true);
    try {
      await datasetsApiService.deleteDataset(deleteTarget.id);
      showToast({
        title: 'Dataset deleted',
        description: `${deleteTarget.name} and its processed records were removed.`,
        variant: 'success',
      });
      if (selectedDataset?.id === deleteTarget.id) {
        setSelectedDataset(null);
        setRecords([]);
        setRecordsTotal(0);
      }
      setDeleteTarget(null);
      await loadDatasets();
    } catch (err) {
      const detail = formatErrorMessage(err, 'Delete failed.');
      showToast({ title: 'Delete failed', description: detail, variant: 'error' });
    } finally {
      setIsDeleting(false);
    }
  };

  const totalPages = Math.max(1, Math.ceil(totalDatasets / pageSize));
  const totalRecordsPages = Math.max(1, Math.ceil(recordsTotal / recordsPageSize));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Dataset Management</h1>
        <p className="mt-1 text-sm text-slate-600">
          Upload, clean, deduplicate, and normalize CSV or JSON LinkedIn datasets cleanly in
          Stage 7.
        </p>
      </div>

      {/* Upload & Local Preview */}
      <Card>
        <CardHeader>
          <CardTitle>Upload Dataset (CSV / JSON)</CardTitle>
          <CardDescription>
            Accepted formats: `.csv` and `.json` up to 10 MB. Ensure you have rights to process uploaded
            content; files stay private to your account.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <Input
            label="Dataset Name (Optional)"
            name="datasetName"
            placeholder="e.g. Engineering Leadership Q4 Samples"
            value={customName}
            onChange={(e) => setCustomName(e.target.value)}
          />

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
              CSV or JSON • Server-side cleaning, SHA-256 deduplication &amp; normalization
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
                      {filePreview.fileType.toUpperCase()} • {filePreview.rowCount} rows detected •{' '}
                      {(filePreview.fileSizeBytes / 1024).toFixed(1)} KB
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    isLoading={isUploading}
                    disabled={isUploading}
                    onClick={() => void handleUpload()}
                  >
                    {isUploading ? 'Processing...' : 'Upload & Process'}
                  </Button>
                  <button
                    type="button"
                    aria-label="Clear selected file"
                    disabled={isUploading}
                    onClick={() => {
                      setSelectedFile(null);
                      setFilePreview(null);
                    }}
                    className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
              </div>

              {isUploading && (
                <div role="status" className="py-2 text-xs font-medium text-brand-700">
                  Uploading &amp; running cleaning, deduplication, and normalization pipeline...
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
            <CardTitle>Uploaded Datasets</CardTitle>
            <CardDescription>Total datasets owned by you: {totalDatasets}</CardDescription>
          </div>
          <div className="flex flex-wrap gap-3">
            <Input
              label="Search"
              placeholder="Filter by name..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              rightElement={<Search className="h-4 w-4 text-slate-400" />}
            />
            <Select
              label="Status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              options={[
                { value: 'all', label: 'All Statuses' },
                { value: 'completed', label: 'Completed' },
                { value: 'partial_success', label: 'Partial Success' },
                { value: 'failed', label: 'Failed' },
              ]}
            />
            <Select
              label="Sort By"
              value={sortBy}
              onChange={(e) =>
                setSortBy(e.target.value as 'created_at' | 'name' | 'total_records')
              }
              options={[
                { value: 'created_at', label: 'Newest First' },
                { value: 'name', label: 'Name (A-Z)' },
                { value: 'total_records', label: 'Record Count' },
              ]}
            />
          </div>
        </CardHeader>
        <CardContent>
          {listError && (
            <div
              role="alert"
              className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
            >
              {listError}
            </div>
          )}

          {loadingList ? (
            <div className="py-12">
              <LoadingSpinner label="Loading your datasets..." />
            </div>
          ) : datasets.length > 0 ? (
            <div className="space-y-4">
              <div className="divide-y divide-slate-100">
                {datasets.map((item) => {
                  const idx = indexMap[item.id];
                  const isIndexed = idx?.status === 'indexed';
                  const isIndexFailed = idx?.status === 'failed';
                  return (
                    <div
                      key={item.id}
                      className="flex flex-col justify-between gap-3 py-3.5 sm:flex-row sm:items-center"
                    >
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <p className="truncate text-sm font-semibold text-slate-900">{item.name}</p>
                          <Badge variant={statusBadgeVariant(item.status)}>{item.status}</Badge>
                          <Badge variant="default">{item.file_format.toUpperCase()}</Badge>
                          {isIndexed ? (
                            <Badge variant="success">
                              FAISS Indexed ({idx.vector_count} vectors)
                            </Badge>
                          ) : isIndexFailed ? (
                            <Badge variant="danger">Index Failed</Badge>
                          ) : (
                            <Badge variant="default">Not Indexed</Badge>
                          )}
                        </div>
                        <p className="mt-1 text-xs text-slate-500">
                          Total: {item.total_records} • Valid: {item.valid_records} • Accepted:{' '}
                          {item.processed_records} • Duplicates removed: {item.duplicate_records} •
                          Invalid: {item.invalid_records} • Uploaded {formatDateTime(item.created_at)}
                        </p>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <Button
                          variant={isIndexed ? 'outline' : 'primary'}
                          size="sm"
                          isLoading={indexingId === item.id}
                          disabled={indexingId !== null || item.processed_records <= 0}
                          onClick={() => void handleBuildIndex(item)}
                          leftIcon={<Sparkles className="h-3.5 w-3.5" />}
                        >
                          {isIndexed ? 'Rebuild Index' : 'Build Index'}
                        </Button>
                        {isIndexed && (
                          <Button
                            variant="ghost"
                            size="sm"
                            disabled={indexingId !== null}
                            onClick={() => void handleDeleteIndex(item)}
                            leftIcon={<Layers className="h-3.5 w-3.5 text-slate-600" />}
                          >
                            Remove Index
                          </Button>
                        )}
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => void loadDatasetDetailsAndRecords(item.id, 1)}
                          leftIcon={<Eye className="h-3.5 w-3.5" />}
                        >
                          Inspect
                        </Button>
                        {item.can_reprocess && (
                          <Button
                            variant="outline"
                            size="sm"
                            isLoading={reprocessingId === item.id}
                            disabled={reprocessingId !== null}
                            onClick={() => void handleReprocess(item)}
                            leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
                          >
                            Reprocess
                          </Button>
                        )}
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={`Delete ${item.name}`}
                          onClick={() => setDeleteTarget(item)}
                          leftIcon={<Trash2 className="h-3.5 w-3.5 text-rose-600" />}
                        >
                          Delete
                        </Button>
                      </div>
                    </div>
                  );
                })}
              </div>

              {totalPages > 1 && (
                <div className="flex items-center justify-between border-t border-slate-100 pt-3 text-xs text-slate-600">
                  <span>
                    Page {page} of {totalPages}
                  </span>
                  <div className="flex gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={page <= 1}
                      onClick={() => setPage((p) => p - 1)}
                    >
                      Previous
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={page >= totalPages}
                      onClick={() => setPage((p) => p + 1)}
                    >
                      Next
                    </Button>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <EmptyState
              icon={<Database className="h-6 w-6" />}
              badgeText="Empty"
              title="No dataset records available yet"
              description="Upload your first CSV or JSON dataset above to clean, deduplicate, normalize, and inspect real processing results."
            />
          )}
        </CardContent>
      </Card>

      {/* Processing Report & Records Preview */}
      {selectedDataset && (
        <Card>
          <CardHeader className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <CardTitle>Processing Report: {selectedDataset.name}</CardTitle>
                <Badge variant={statusBadgeVariant(selectedDataset.status)}>
                  {selectedDataset.status}
                </Badge>
              </div>
              <CardDescription>
                File: {selectedDataset.original_filename} • Processed in{' '}
                {selectedDataset.processing_duration_ms} ms
              </CardDescription>
            </div>
            <button
              type="button"
              aria-label="Close dataset report"
              onClick={() => {
                setSelectedDataset(null);
                setRecords([]);
              }}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            >
              <X className="h-4 w-4" />
            </button>
          </CardHeader>

          <CardContent className="space-y-5">
            {loadingDetails ? (
              <LoadingSpinner label="Loading dataset details and normalized records..." />
            ) : (
              <>
                <div className="grid gap-3 sm:grid-cols-5">
                  <div className="rounded-xl border border-slate-200 bg-surface-50 p-3">
                    <p className="text-xs text-slate-500">Total Records</p>
                    <p className="mt-1 text-lg font-bold text-slate-900">
                      {selectedDataset.total_records}
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-surface-50 p-3">
                    <p className="text-xs text-slate-500">Valid Records</p>
                    <p className="mt-1 text-lg font-bold text-slate-900">
                      {selectedDataset.valid_records}
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-surface-50 p-3">
                    <p className="text-xs text-slate-500">Accepted Records</p>
                    <p className="mt-1 text-lg font-bold text-emerald-700">
                      {selectedDataset.processed_records}
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-surface-50 p-3">
                    <p className="text-xs text-slate-500">Duplicates Removed</p>
                    <p className="mt-1 text-lg font-bold text-amber-700">
                      {selectedDataset.duplicate_records}
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-surface-50 p-3">
                    <p className="text-xs text-slate-500">Invalid Records</p>
                    <p className="mt-1 text-lg font-bold text-rose-700">
                      {selectedDataset.invalid_records}
                    </p>
                  </div>
                </div>

                {/* Metadata summary */}
                <div className="rounded-xl border border-slate-200 bg-surface-50 p-3.5 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="font-semibold text-slate-800">
                      Stage 8 FAISS Semantic Index Status
                    </p>
                    {indexMap[selectedDataset.id] ? (
                      <Badge
                        variant={
                          indexMap[selectedDataset.id]?.status === 'indexed'
                            ? 'success'
                            : indexMap[selectedDataset.id]?.status === 'failed'
                              ? 'danger'
                              : 'warning'
                        }
                      >
                        {indexMap[selectedDataset.id]?.status}
                      </Badge>
                    ) : (
                      <Badge variant="default">not_indexed</Badge>
                    )}
                  </div>
                  {indexMap[selectedDataset.id] ? (
                    <div className="mt-2 grid gap-2 sm:grid-cols-4 text-slate-600">
                      <span>
                        Model: <strong>{indexMap[selectedDataset.id]?.embedding_model}</strong>
                      </span>
                      <span>
                        Dimension: <strong>{indexMap[selectedDataset.id]?.embedding_dimension}d</strong>
                      </span>
                      <span>
                        Vectors: <strong>{indexMap[selectedDataset.id]?.vector_count}</strong> (skipped{' '}
                        {indexMap[selectedDataset.id]?.skipped_records})
                      </span>
                      <span>
                        Metric: <strong>{indexMap[selectedDataset.id]?.similarity_metric}</strong>
                      </span>
                      {indexMap[selectedDataset.id]?.last_error && (
                        <p className="sm:col-span-4 text-rose-700">
                          Last error: {indexMap[selectedDataset.id]?.last_error}
                        </p>
                      )}
                    </div>
                  ) : (
                    <p className="mt-1.5 text-slate-600">
                      This dataset has not been embedded into a FAISS index yet. Click Build Index to
                      enable RAG + Few-Shot generation over its records.
                    </p>
                  )}
                </div>

                <div className="grid gap-4 text-xs md:grid-cols-2">
                  <div className="rounded-xl border border-slate-200 p-3.5">
                    <p className="font-semibold text-slate-800">Columns &amp; Cleaning Summary</p>
                    <p className="mt-1.5 text-slate-600">
                      Available columns:{' '}
                      {(selectedDataset.metadata.available_columns ?? []).join(', ') || 'None'}
                    </p>
                    <p className="mt-1 text-slate-600">
                      Normalized fields:{' '}
                      {(selectedDataset.metadata.normalized_columns ?? []).join(', ') || 'None'}
                    </p>
                    <p className="mt-1 text-slate-600">
                      Missing optional fields across accepted rows:{' '}
                      {selectedDataset.metadata.missing_optional_fields ?? 0}
                    </p>
                    {selectedDataset.metadata.cleaning_operations &&
                      Object.keys(selectedDataset.metadata.cleaning_operations).length > 0 && (
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {Object.entries(selectedDataset.metadata.cleaning_operations).map(
                            ([op, count]) => (
                              <Badge key={op} variant="default">
                                {op}: {count}
                              </Badge>
                            ),
                          )}
                        </div>
                      )}
                  </div>

                  <div className="rounded-xl border border-slate-200 p-3.5">
                    <p className="font-semibold text-slate-800">Distributions &amp; Metrics</p>
                    <p className="mt-1.5 text-slate-600">
                      Topics:{' '}
                      {selectedDataset.metadata.topic_distribution
                        ? Object.entries(selectedDataset.metadata.topic_distribution)
                            .map(([k, v]) => `${k} (${v})`)
                            .join(', ')
                        : 'Unavailable (no topic column values)'}
                    </p>
                    <p className="mt-1 text-slate-600">
                      Date Range:{' '}
                      {selectedDataset.metadata.date_range
                        ? `${selectedDataset.metadata.date_range.min} → ${selectedDataset.metadata.date_range.max}`
                        : 'Unavailable (no valid dates)'}
                    </p>
                    <p className="mt-1 text-slate-600">
                      Engagement Stats:{' '}
                      {selectedDataset.metadata.engagement_statistics
                        ? Object.entries(selectedDataset.metadata.engagement_statistics)
                            .map(([metric, stat]) => `${metric}: avg ${stat.avg} (${stat.min}–${stat.max})`)
                            .join(' | ')
                        : 'Unavailable (no valid engagement metrics)'}
                    </p>
                  </div>
                </div>

                {/* Row Issues / Warnings */}
                {(selectedDataset.metadata.issues?.length ?? 0) > 0 && (
                  <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-3.5">
                    <div className="flex items-center gap-2 text-xs font-semibold text-amber-900">
                      <AlertTriangle className="h-4 w-4" />
                      <span>
                        Row Warnings &amp; Errors ({selectedDataset.metadata.issues?.length ?? 0})
                      </span>
                    </div>
                    <ul className="mt-2 max-h-40 space-y-1 overflow-y-auto text-xs text-amber-900">
                      {(selectedDataset.metadata.issues ?? []).map((issue, idx) => (
                        <li key={idx}>
                          Row {issue.row_number} [{issue.level.toUpperCase()} • {issue.code}]:{' '}
                          {issue.message}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* Normalized Records Table */}
                {records.length > 0 ? (
                  <div className="space-y-3">
                    <p className="text-sm font-semibold text-slate-900">
                      Normalized Records ({recordsTotal} total accepted)
                    </p>
                    <div className="overflow-x-auto rounded-xl border border-slate-200">
                      <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                        <thead className="bg-surface-50 text-slate-600">
                          <tr>
                            <th className="px-3 py-2 font-semibold">Row</th>
                            <th className="px-3 py-2 font-semibold">Content</th>
                            <th className="px-3 py-2 font-semibold">Topic</th>
                            <th className="px-3 py-2 font-semibold">Hashtags</th>
                            <th className="px-3 py-2 font-semibold">Likes</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 bg-white">
                          {records.map((rec) => (
                            <tr key={rec.id}>
                              <td className="px-3 py-2 font-mono text-slate-500">
                                {rec.source_row_number}
                              </td>
                              <td className="max-w-md whitespace-pre-wrap px-3 py-2 text-slate-800">
                                {rec.content}
                              </td>
                              <td className="px-3 py-2 text-slate-600">{rec.topic ?? '—'}</td>
                              <td className="px-3 py-2 text-slate-600">
                                {rec.hashtags.length > 0 ? rec.hashtags.join(' ') : '—'}
                              </td>
                              <td className="px-3 py-2 text-slate-600">
                                {rec.likes !== null && rec.likes !== undefined ? rec.likes : '—'}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    {totalRecordsPages > 1 && (
                      <div className="flex items-center justify-between text-xs text-slate-600">
                        <span>
                          Records Page {recordsPage} of {totalRecordsPages}
                        </span>
                        <div className="flex gap-2">
                          <Button
                            variant="outline"
                            size="sm"
                            disabled={recordsPage <= 1}
                            onClick={() =>
                              void loadDatasetDetailsAndRecords(selectedDataset.id, recordsPage - 1)
                            }
                          >
                            Previous Records
                          </Button>
                          <Button
                            variant="outline"
                            size="sm"
                            disabled={recordsPage >= totalRecordsPages}
                            onClick={() =>
                              void loadDatasetDetailsAndRecords(selectedDataset.id, recordsPage + 1)
                            }
                          >
                            Next Records
                          </Button>
                        </div>
                      </div>
                    )}
                  </div>
                ) : (
                  <p className="text-xs text-slate-500">
                    No accepted records stored for this dataset.
                  </p>
                )}
              </>
            )}
          </CardContent>
        </Card>
      )}

      {/* Delete Confirmation Modal */}
      <Modal
        isOpen={Boolean(deleteTarget)}
        onClose={() => !isDeleting && setDeleteTarget(null)}
        title="Delete Dataset"
        footer={
          <>
            <Button variant="ghost" disabled={isDeleting} onClick={() => setDeleteTarget(null)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              isLoading={isDeleting}
              onClick={() => void confirmDelete()}
            >
              Delete Dataset
            </Button>
          </>
        }
      >
        <p className="text-sm text-slate-600">
          Are you sure you want to permanently delete{' '}
          <strong className="text-slate-900">{deleteTarget?.name}</strong> and all{' '}
          {deleteTarget?.processed_records ?? 0} associated normalized records?
        </p>
      </Modal>
    </div>
  );
};

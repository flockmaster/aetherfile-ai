/**
 * 统一后端 API 客户端
 *
 * 替代 geminiService.ts + storageService.ts，
 * 所有与后端的通信通过此模块完成。
 */

// ---- 配置 ----

const BACKEND_URL_KEY = 'aether_backend_url';
const DEFAULT_BACKEND_URL = 'http://127.0.0.1:8788';

function getBackendUrl(): string {
  try {
    const stored = window.localStorage.getItem(BACKEND_URL_KEY) || '';
    return stored.trim().replace(/\/+$/, '') || DEFAULT_BACKEND_URL;
  } catch {
    return DEFAULT_BACKEND_URL;
  }
}

function getLLMConfig(): { api_key: string; base_url: string; model: string } {
  try {
    return {
      api_key: window.localStorage.getItem('aether_api_key') || '',
      base_url: window.localStorage.getItem('aether_base_url') || '',
      model: window.localStorage.getItem('aether_model') || '',
    };
  } catch {
    return { api_key: '', base_url: '', model: '' };
  }
}

// ---- API 响应类型 ----

export interface UploadResult {
  file_id: string;
  filename: string;
  chunk_count: number;
  category: string;
  summary: string;
  keywords: string[];
  status: string;
}

export interface ApiFileMetaData {
  id: string;
  name: string;
  type: string;
  size: number;
  category: string;
  summary: string;
  keywords: string[];
  embedding: number[];
  created_at: number;
}

export interface ApiFileDetail extends ApiFileMetaData {
  content: string;
  chunks: ApiChunk[];
}

export interface ApiChunk {
  id: string;
  file_id: string;
  heading: string;
  content: string;
  level: number;
  parent_id: string | null;
  child_ids: string[];
  summary: string;
  position: number;
}

export interface ChatResult {
  answer: string;
  sources: string[];
}

export interface ApiChatMessage {
  id: string;
  role: string;
  content: string;
  related_file_ids: string[];
  timestamp: number;
}

// ---- 映射函数（snake_case → camelCase）----

import { FileMetaData, ChatMessage } from '../types';

export function mapApiFileToFrontend(apiFile: ApiFileMetaData): FileMetaData {
  return {
    id: apiFile.id,
    name: apiFile.name,
    type: apiFile.type,
    size: apiFile.size,
    category: apiFile.category,
    summary: apiFile.summary,
    keywords: apiFile.keywords || [],
    createdAt: apiFile.created_at,
  };
}

export function mapApiMessageToFrontend(apiMsg: ApiChatMessage): ChatMessage {
  return {
    id: apiMsg.id,
    role: apiMsg.role === 'user' ? 'user' : 'model',
    content: apiMsg.content,
    relatedFileIds: apiMsg.related_file_ids || [],
    timestamp: apiMsg.timestamp,
  };
}

// ---- 文件 API ----

export async function uploadFile(file: File): Promise<UploadResult> {
  const formData = new FormData();
  formData.append('file', file);
  const config = getLLMConfig();
  if (config.api_key) formData.append('api_key', config.api_key);
  if (config.base_url) formData.append('base_url', config.base_url);
  if (config.model) formData.append('model', config.model);

  const res = await fetch(`${getBackendUrl()}/upload`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => res.statusText);
    throw new Error(`上传失败 (${res.status}): ${detail}`);
  }
  return res.json();
}

export async function listFiles(): Promise<ApiFileMetaData[]> {
  const res = await fetch(`${getBackendUrl()}/files`);
  if (!res.ok) throw new Error(`获取文件列表失败 (${res.status})`);
  return res.json();
}

export async function getFileDetail(fileId: string): Promise<ApiFileDetail> {
  const res = await fetch(`${getBackendUrl()}/file/${encodeURIComponent(fileId)}`);
  if (!res.ok) throw new Error(`获取文件详情失败 (${res.status})`);
  return res.json();
}

export async function downloadFile(fileId: string): Promise<Blob> {
  const res = await fetch(`${getBackendUrl()}/file/${encodeURIComponent(fileId)}/download`);
  if (!res.ok) throw new Error(`下载文件失败 (${res.status})`);
  return res.blob();
}

export async function deleteFile(fileId: string): Promise<void> {
  const res = await fetch(`${getBackendUrl()}/file/${encodeURIComponent(fileId)}`, {
    method: 'DELETE',
  });
  if (!res.ok) throw new Error(`删除文件失败 (${res.status})`);
}

// ---- RAG API ----

export async function chat(query: string, fileIds?: string[]): Promise<ChatResult> {
  const config = getLLMConfig();
  const res = await fetch(`${getBackendUrl()}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      query,
      file_ids: fileIds,
      api_key: config.api_key,
      base_url: config.base_url,
      model: config.model,
    }),
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => res.statusText);
    throw new Error(`聊天请求失败 (${res.status}): ${detail}`);
  }
  return res.json();
}

// ---- 消息 API ----

export async function getMessages(limit = 200): Promise<ApiChatMessage[]> {
  const res = await fetch(`${getBackendUrl()}/messages?limit=${limit}`);
  if (!res.ok) throw new Error(`获取消息失败 (${res.status})`);
  return res.json();
}

export async function postMessage(msg: {
  id: string;
  role: string;
  content: string;
  related_file_ids?: string[];
}): Promise<void> {
  const res = await fetch(`${getBackendUrl()}/messages`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(msg),
  });
  if (!res.ok) throw new Error(`保存消息失败 (${res.status})`);
}

export async function clearMessages(): Promise<void> {
  const res = await fetch(`${getBackendUrl()}/messages`, { method: 'DELETE' });
  if (!res.ok) throw new Error(`清空消息失败 (${res.status})`);
}

// ---- 健康检查 ----

export async function healthCheck(): Promise<boolean> {
  try {
    const res = await fetch(`${getBackendUrl()}/health`);
    return res.ok;
  } catch {
    return false;
  }
}

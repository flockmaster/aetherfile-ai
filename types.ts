/**
 * 前端类型定义
 *
 * Phase 3: 精简为纯 API 客户端模型
 * - content/embedding/chunks 等后端专有字段已移除
 * - 按需加载的字段通过 FileMetaDataDetail 扩展
 */

export interface FileMetaData {
  id: string;
  name: string;
  type: string;
  size: number;
  category: string;
  summary: string;
  keywords: string[];
  createdAt: number;
  previewUrl?: string; // 客户端 PDF Blob URL（仅内存中）
}

/** 文件详情（含完整内容，按需从后端加载） */
export interface FileMetaDataDetail extends FileMetaData {
  content: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'model';
  content: string;
  relatedFileIds?: string[];
  timestamp: number;
}

export enum AppState {
  IDLE = 'IDLE',
  PROCESSING = 'PROCESSING',
  ANALYZING = 'ANALYZING',
  ERROR = 'ERROR',
}

export interface ProcessingStatus {
  state: AppState;
  message: string;
}

export interface FileNode {
  name: string;
  path: string;
  isFile: boolean;
  children?: FileNode[];
  fileData?: FileMetaData;
}

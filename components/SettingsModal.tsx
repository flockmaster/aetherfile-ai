import React, { useState, useEffect } from 'react';
import { X, Save, RotateCcw, Trash2, Wifi, WifiOff } from 'lucide-react';
import { healthCheck } from '../services/apiService';

interface SettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  onClearArchiveData: () => void;
}

const normalizeUrl = (value: string | null | undefined) => {
  return (value || "").trim().replace(/\/+$/, "");
};

const DEFAULT_CONFIG = {
  backendUrl: "http://127.0.0.1:8788",
  baseUrl: "https://generativelanguage.googleapis.com/v1beta",
  apiKey: "",
  model: "gemini-3-flash-preview",
};

const SettingsModal: React.FC<SettingsModalProps> = ({ isOpen, onClose, onClearArchiveData }) => {
  const [backendUrl, setBackendUrl] = useState(DEFAULT_CONFIG.backendUrl);
  const [baseUrl, setBaseUrl] = useState(DEFAULT_CONFIG.baseUrl);
  const [apiKey, setApiKey] = useState(DEFAULT_CONFIG.apiKey);
  const [model, setModel] = useState(DEFAULT_CONFIG.model);
  const [backendOnline, setBackendOnline] = useState<boolean | null>(null);

  useEffect(() => {
    if (isOpen) {
      setBackendUrl(normalizeUrl(localStorage.getItem('aether_backend_url')) || DEFAULT_CONFIG.backendUrl);
      setBaseUrl(normalizeUrl(localStorage.getItem('aether_base_url')) || DEFAULT_CONFIG.baseUrl);
      setApiKey((localStorage.getItem('aether_api_key') || "").trim());
      setModel((localStorage.getItem('aether_model') || "").trim() || DEFAULT_CONFIG.model);

      // 检查后端连接状态
      healthCheck().then(setBackendOnline);
    }
  }, [isOpen]);

  const handleSave = () => {
    localStorage.setItem('aether_backend_url', normalizeUrl(backendUrl));
    localStorage.setItem('aether_base_url', normalizeUrl(baseUrl));
    localStorage.setItem('aether_api_key', apiKey);
    localStorage.setItem('aether_model', model);
    onClose();
  };

  const handleReset = () => {
    setBackendUrl(DEFAULT_CONFIG.backendUrl);
    setBaseUrl(DEFAULT_CONFIG.baseUrl);
    setApiKey(DEFAULT_CONFIG.apiKey);
    setModel(DEFAULT_CONFIG.model);
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/60 backdrop-blur-sm animate-in fade-in duration-200">
      <div className="w-[500px] bg-[#16161a] border border-gray-700 rounded-2xl shadow-2xl overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b border-gray-800 bg-gray-900/50">
          <h2 className="text-lg font-medium text-gray-200">连接设置</h2>
          <button onClick={onClose} className="text-gray-500 hover:text-white transition-colors">
            <X size={20} />
          </button>
        </div>

        {/* Body */}
        <div className="p-6 space-y-5">
          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1.5 uppercase tracking-wider">后端地址</label>
            <div className="relative">
              <input
                type="text"
                value={backendUrl}
                onChange={(e) => setBackendUrl(e.target.value)}
                className="w-full bg-gray-950 border border-gray-700 rounded-lg px-3 py-2 text-sm text-gray-200 focus:outline-none focus:border-blue-500 transition-colors font-mono pr-8"
                placeholder="http://127.0.0.1:8788"
              />
              <span className="absolute right-2.5 top-2.5" title={backendOnline === null ? '检测中...' : backendOnline ? '已连接' : '未连接'}>
                {backendOnline ? (
                  <Wifi size={14} className="text-green-400" />
                ) : (
                  <WifiOff size={14} className="text-red-400" />
                )}
              </span>
            </div>
            <p className="text-[10px] text-gray-600 mt-1">
              Python FastAPI 后端服务地址，负责文件解析、RAG 检索和数据存储。
            </p>
          </div>

          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1.5 uppercase tracking-wider">LLM Base URL</label>
            <input
              type="text"
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              className="w-full bg-gray-950 border border-gray-700 rounded-lg px-3 py-2 text-sm text-gray-200 focus:outline-none focus:border-blue-500 transition-colors font-mono"
              placeholder="https://generativelanguage.googleapis.com/v1beta"
            />
            <p className="text-[10px] text-gray-600 mt-1">
              LLM 服务端点，支持 Gemini 原生 API 或 OpenAI 兼容格式。由后端使用。
            </p>
          </div>

          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1.5 uppercase tracking-wider">API Key</label>
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              className="w-full bg-gray-950 border border-gray-700 rounded-lg px-3 py-2 text-sm text-gray-200 focus:outline-none focus:border-blue-500 transition-colors font-mono"
              placeholder="AIza..."
            />
            <p className="text-[10px] text-gray-600 mt-1">
              可选。为空时后端会使用环境变量中的 GEMINI_API_KEY。
            </p>
          </div>

          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1.5 uppercase tracking-wider">Model Name</label>
            <input
              type="text"
              value={model}
              onChange={(e) => setModel(e.target.value)}
              className="w-full bg-gray-950 border border-gray-700 rounded-lg px-3 py-2 text-sm text-gray-200 focus:outline-none focus:border-blue-500 transition-colors font-mono"
              placeholder="gemini-3-flash-preview"
            />
          </div>
        </div>

        {/* Footer */}
        <div className="p-4 border-t border-gray-800 bg-gray-900/30 flex justify-between items-center">
          <button
            onClick={handleReset}
            className="flex items-center gap-2 text-xs text-gray-500 hover:text-gray-300 transition-colors"
          >
            <RotateCcw size={14} /> 重置默认
          </button>
          <button
            onClick={onClearArchiveData}
            className="flex items-center gap-2 text-xs text-red-400 hover:text-red-300 transition-colors"
          >
            <Trash2 size={14} /> 清空归档数据
          </button>
          <div className="flex gap-3">
             <button
              onClick={onClose}
              className="px-4 py-2 text-sm text-gray-400 hover:text-white transition-colors"
            >
              取消
            </button>
            <button
              onClick={handleSave}
              className="flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white text-sm font-medium rounded-lg transition-colors shadow-lg shadow-blue-900/20"
            >
              <Save size={16} /> 保存配置
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default SettingsModal;

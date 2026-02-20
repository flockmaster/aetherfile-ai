import React, { useEffect, useMemo, useState } from 'react';
import FloatingOrb from './components/FloatingOrb';
import FileExplorer from './components/FileExplorer';
import ChatInterface from './components/ChatInterface';
import SettingsModal from './components/SettingsModal';
import PdfPreview from './components/PdfPreview';
import { FileNode, FileMetaData, AppState, ProcessingStatus, ChatMessage } from './types';
import {
  uploadFile, listFiles, getFileDetail, deleteFile as apiDeleteFile,
  chat, getMessages, postMessage, clearMessages,
  mapApiFileToFrontend, mapApiMessageToFrontend,
} from './services/apiService';
import { putStoredFileBlob } from './utils/fileStore';
import { Layout, Settings, Search } from 'lucide-react';

const generateId = () => Math.random().toString(36).substr(2, 9);
const LOCAL_FILE_DB_NAME = 'aetherfile_local_files';

const clearLocalFileDatabase = async () => {
  if (typeof window === 'undefined' || !('indexedDB' in window)) return;
  await new Promise<void>((resolve) => {
    const request = window.indexedDB.deleteDatabase(LOCAL_FILE_DB_NAME);
    request.onsuccess = () => resolve();
    request.onerror = () => resolve();
    request.onblocked = () => resolve();
  });
};

const computeSearchScore = (file: FileMetaData, terms: string[]) => {
  let score = 0;
  const name = file.name.toLowerCase();
  const category = file.category.toLowerCase();
  const summary = file.summary.toLowerCase();
  const keywords = file.keywords.map((k) => k.toLowerCase());

  terms.forEach((term) => {
    if (name.includes(term)) score += 6;
    if (category.includes(term)) score += 4;
    if (summary.includes(term)) score += 3;
    if (keywords.some((keyword) => keyword.includes(term))) score += 2;
  });

  return score;
};

const buildFileTree = (files: FileMetaData[]): FileNode[] => {
  const root: FileNode[] = [];

  files.forEach(file => {
    const parts = file.category.split('/').filter(p => p);
    let currentLevel = root;

    parts.forEach((part, index) => {
      let existingNode = currentLevel.find(node => node.name === part && !node.isFile);
      if (!existingNode) {
        existingNode = {
          name: part,
          path: parts.slice(0, index + 1).join('/'),
          isFile: false,
          children: []
        };
        currentLevel.push(existingNode);
      }
      currentLevel = existingNode.children || [];
    });

    currentLevel.push({
      name: file.name,
      path: file.category + '/' + file.name,
      isFile: true,
      fileData: file
    });
  });

  return root;
};

const App: React.FC = () => {
  // --- 状态 ---
  const [status, setStatus] = useState<ProcessingStatus>({ state: AppState.IDLE, message: '' });
  const [files, setFiles] = useState<FileMetaData[]>([]);
  const [selectedFileId, setSelectedFileId] = useState<string | undefined>();
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [isChatProcessing, setIsChatProcessing] = useState(false);
  const [isHydrated, setIsHydrated] = useState(false);

  // 按需加载的文件内容缓存
  const [fileContentCache, setFileContentCache] = useState<Map<string, string>>(new Map());

  const filteredFiles = useMemo(() => {
    const terms = searchQuery.trim().toLowerCase().split(/\s+/).filter(Boolean);
    if (terms.length === 0) {
      return [...files].sort((a, b) => b.createdAt - a.createdAt);
    }

    return files
      .map((file) => ({ file, score: computeSearchScore(file, terms) }))
      .filter((item) => item.score > 0)
      .sort((a, b) => b.score - a.score || b.file.createdAt - a.file.createdAt)
      .map((item) => item.file);
  }, [files, searchQuery]);

  const fileTree: FileNode[] = useMemo(() => buildFileTree(filteredFiles), [filteredFiles]);

  // --- 从后端加载数据 ---
  useEffect(() => {
    let isCancelled = false;

    const hydrate = async () => {
      try {
        const [apiFiles, apiMessages] = await Promise.all([
          listFiles().catch(() => []),
          getMessages(200).catch(() => []),
        ]);
        if (isCancelled) return;

        setFiles(apiFiles.map(mapApiFileToFrontend));
        setChatMessages(apiMessages.map(mapApiMessageToFrontend));
      } catch (error) {
        console.warn('后端加载失败:', error);
      } finally {
        if (!isCancelled) setIsHydrated(true);
      }
    };

    void hydrate();
    return () => { isCancelled = true; };
  }, []);

  // 选中文件时按需加载内容
  useEffect(() => {
    if (!selectedFileId || fileContentCache.has(selectedFileId)) return;

    let isCancelled = false;
    const loadContent = async () => {
      try {
        const detail = await getFileDetail(selectedFileId);
        if (!isCancelled) {
          setFileContentCache(prev => new Map(prev).set(selectedFileId, detail.content));
        }
      } catch (e) {
        console.warn('加载文件内容失败:', e);
      }
    };
    void loadContent();
    return () => { isCancelled = true; };
  }, [selectedFileId]);

  // 修正无效的选中文件
  useEffect(() => {
    if (selectedFileId && !files.some((file) => file.id === selectedFileId)) {
      setSelectedFileId(undefined);
    }
  }, [files, selectedFileId]);

  // --- 处理函数 ---

  const handleFileDrop = async (fileList: FileList) => {
    setStatus({ state: AppState.PROCESSING, message: '正在上传并分析文件...' });

    for (let i = 0; i < fileList.length; i++) {
      const file = fileList[i];

      try {
        setStatus({ state: AppState.ANALYZING, message: `AI 正在深度分析: ${file.name}` });

        // 单次 API 调用完成：解析 → 分块 → 嵌入 → 存储
        const result = await uploadFile(file);

        // PDF 预览用 Blob URL
        let previewUrl: string | undefined;
        if (file.type === 'application/pdf') {
          previewUrl = URL.createObjectURL(file);
          void putStoredFileBlob(result.file_id, file).catch(console.warn);
        }

        const newFile: FileMetaData = {
          id: result.file_id,
          name: file.name,
          type: file.type,
          size: file.size,
          category: result.category || '未分类',
          summary: result.summary || '',
          keywords: result.keywords || [],
          createdAt: Date.now(),
          previewUrl,
        };

        setFiles(prev => [...prev, newFile]);

        // 通知消息
        const notifMsg: ChatMessage = {
          id: generateId(),
          role: 'model',
          content: `已成功归档 "${file.name}" 到 [${result.category || '未分类'}]。\n摘要：${result.summary || '无'}`,
          timestamp: Date.now(),
        };
        setChatMessages(prev => [...prev, notifMsg]);
        void postMessage({ id: notifMsg.id, role: 'model', content: notifMsg.content }).catch(console.warn);

      } catch (err: any) {
        console.error('文件处理错误:', err);
        setStatus({ state: AppState.ERROR, message: `无法处理 ${file.name}: ${err.message}` });

        const errorMsg: ChatMessage = {
          id: generateId(),
          role: 'model',
          content: `处理文件 "${file.name}" 时出错。${err.message}`,
          timestamp: Date.now(),
        };
        setChatMessages(prev => [...prev, errorMsg]);
        void postMessage({ id: errorMsg.id, role: 'model', content: errorMsg.content }).catch(console.warn);
      }
    }

    setTimeout(() => setStatus({ state: AppState.IDLE, message: '' }), 2000);
  };

  const handleSendMessage = async (text: string) => {
    const userMsg: ChatMessage = {
      id: generateId(),
      role: 'user',
      content: text,
      timestamp: Date.now(),
    };
    setChatMessages(prev => [...prev, userMsg]);
    setIsChatProcessing(true);

    // 持久化用户消息
    void postMessage({ id: userMsg.id, role: 'user', content: text }).catch(console.warn);

    try {
      const fileIds = selectedFileId ? [selectedFileId] : undefined;
      const result = await chat(text, fileIds);

      const botMsg: ChatMessage = {
        id: generateId(),
        role: 'model',
        content: result.answer,
        relatedFileIds: result.sources,
        timestamp: Date.now(),
      };
      setChatMessages(prev => [...prev, botMsg]);

      // 持久化 bot 消息
      void postMessage({
        id: botMsg.id,
        role: 'model',
        content: result.answer,
        related_file_ids: result.sources,
      }).catch(console.warn);

    } catch (e: any) {
      console.error(e);
      const errorMsg: ChatMessage = {
        id: generateId(),
        role: 'model',
        content: '抱歉，检索文件时出现了问题。请检查后端服务是否运行中。',
        timestamp: Date.now(),
      };
      setChatMessages(prev => [...prev, errorMsg]);
      void postMessage({ id: errorMsg.id, role: 'model', content: errorMsg.content }).catch(console.warn);
    } finally {
      setIsChatProcessing(false);
    }
  };

  const handleClearArchiveData = async () => {
    const confirmed = window.confirm('确认清空所有归档文件和对话记录吗？模型配置会保留。');
    if (!confirmed) return;

    // 逐个删除后端文件
    for (const file of files) {
      try { await apiDeleteFile(file.id); } catch (e) { console.warn('删除文件失败:', e); }
    }
    // 清空后端消息
    await clearMessages().catch(console.warn);

    // 清空本地状态
    setFiles([]);
    setChatMessages([]);
    setSelectedFileId(undefined);
    setFileContentCache(new Map());
    await clearLocalFileDatabase();
  };

  const selectedFile = files.find(f => f.id === selectedFileId);
  const selectedFileContent = selectedFileId ? fileContentCache.get(selectedFileId) : undefined;
  const isPdf = selectedFile?.type === 'application/pdf';

  return (
    <div className="w-screen h-screen bg-[#0f0f12] text-slate-200 flex overflow-hidden">

      <SettingsModal
        isOpen={isSettingsOpen}
        onClose={() => setIsSettingsOpen(false)}
        onClearArchiveData={handleClearArchiveData}
      />

      {/* 侧栏 / 文件浏览器 */}
      <div className="w-72 border-r border-gray-800 bg-[#16161a] flex flex-col shrink-0">
        <div className="p-4 border-b border-gray-800 flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-red-500" />
          <div className="w-3 h-3 rounded-full bg-yellow-500" />
          <div className="w-3 h-3 rounded-full bg-green-500" />
          <span className="ml-4 font-mono text-xs text-gray-500 tracking-widest">AETHER</span>
        </div>

        <div className="p-2">
          <div className="bg-gray-900 rounded-md p-2 flex items-center gap-2 text-sm text-gray-500 border border-gray-800 focus-within:border-blue-700 transition-colors">
            <Search size={14} />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="搜索归档..."
              className="w-full bg-transparent text-gray-300 placeholder:text-gray-500 outline-none"
            />
          </div>
        </div>

        <div className="flex-1 overflow-hidden">
          <FileExplorer
            structure={fileTree}
            onFileSelect={setSelectedFileId}
            selectedFileId={selectedFileId}
            searchQuery={searchQuery}
          />
        </div>

        <div
          onClick={() => setIsSettingsOpen(true)}
          className="p-4 border-t border-gray-800 flex items-center justify-between text-gray-500 hover:text-gray-300 cursor-pointer transition-colors hover:bg-white/5"
        >
          <div className="flex items-center gap-2 text-sm">
            <Settings size={16} />
            <span>设置</span>
          </div>
          <div className="w-2 h-2 rounded-full bg-green-500 shadow-[0_0_5px_lime]" title="系统正常" />
        </div>
      </div>

      {/* 主内容区域 */}
      <div className="flex-1 flex flex-col relative min-w-0">

        {/* 顶栏 */}
        <div className="h-14 border-b border-gray-800 flex items-center px-6 justify-between bg-[#0f0f12]/95 backdrop-blur z-10 shrink-0">
          <h1 className="font-semibold text-gray-300 truncate mr-4">
            {selectedFile ? selectedFile.name : '仪表盘'}
          </h1>
          <div className="flex items-center gap-4 text-sm text-gray-500 shrink-0">
            <span>{files.length} 个文件已归档</span>
          </div>
        </div>

        <div className="flex-1 flex overflow-hidden">
          {/* 文件预览 / 详情视图 */}
          <div className="flex-1 p-6 overflow-y-auto">
            {selectedFile ? (
              <div className={`${isPdf ? 'max-w-full' : 'max-w-3xl'} mx-auto space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500`}>
                <div className="bg-gray-900 rounded-xl p-6 border border-gray-800 shadow-2xl">
                  <div className="flex items-center gap-2 mb-4">
                    <span className="px-2 py-1 rounded bg-blue-900/30 text-blue-400 text-xs border border-blue-800">
                      {selectedFile.category}
                    </span>
                    <span className="text-xs text-gray-600">
                      {new Date(selectedFile.createdAt || 0).toLocaleString('zh-CN')}
                    </span>
                  </div>
                  <h2 className="text-2xl font-light text-white mb-2">{selectedFile.name}</h2>
                  <p className="text-gray-400 text-sm leading-relaxed border-l-2 border-purple-500 pl-4 py-1 bg-purple-900/10 rounded-r-lg">
                    {selectedFile.summary}
                  </p>
                </div>

                {isPdf ? (
                  <div className="rounded-xl overflow-hidden border border-gray-800 shadow-2xl">
                    <PdfPreview
                      fileUrl={selectedFile.previewUrl}
                      fileId={selectedFile.id}
                      fallbackText={selectedFileContent}
                    />
                  </div>
                ) : (
                  <div className="bg-white text-gray-900 rounded-lg p-8 font-mono text-xs shadow-xl min-h-[500px] whitespace-pre-wrap">
                    {selectedFileContent ?? '加载中...'}
                  </div>
                )}
              </div>
            ) : (
              <div className="h-full flex flex-col items-center justify-center text-gray-600">
                <div className="w-32 h-32 rounded-full bg-gray-900/50 flex items-center justify-center mb-6 border border-gray-800">
                  <Layout size={48} className="opacity-20" />
                </div>
                <h3 className="text-xl font-light text-gray-400 mb-2">欢迎使用 AetherFile</h3>
                <p className="text-sm max-w-md text-center">
                  你的 AI 智能归档助手已准备就绪。将文件拖拽到角落的悬浮球上，即可自动分类并生成摘要。
                </p>
                <p className="text-xs text-gray-500 mt-2">支持 PDF, Word, TXT, Markdown, CSV 等格式</p>
              </div>
            )}
          </div>

          {/* 聊天面板 */}
          <div className="w-96 border-l border-gray-800 bg-[#121215] shrink-0">
            <ChatInterface
              messages={chatMessages}
              onSendMessage={handleSendMessage}
              isProcessing={isChatProcessing}
              selectedFile={selectedFile}
              files={files}
              onFileSelect={setSelectedFileId}
            />
          </div>
        </div>

        {/* 悬浮球 */}
        <FloatingOrb
          status={status.state}
          statusMessage={status.message}
          onFileDrop={handleFileDrop}
        />

      </div>
    </div>
  );
};

export default App;

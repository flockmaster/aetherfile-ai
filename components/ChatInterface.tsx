import React, { useState, useRef, useEffect, useCallback } from 'react';
import { ChatMessage, FileMetaData } from '../types';
import { SAMPLE_PROMPTS } from '../constants';
import { getStoredFileBlob } from '../utils/fileStore';
import { downloadFile } from '../services/apiService';
import { Send, Bot, User, FileText, X, Sparkles, BookOpen, Download, Eye } from 'lucide-react';

interface ChatInterfaceProps {
  messages: ChatMessage[];
  onSendMessage: (msg: string) => void;
  isProcessing: boolean;
  selectedFile?: FileMetaData;
  files?: FileMetaData[];
  onFileSelect?: (fileId: string) => void;
}

const ChatInterface: React.FC<ChatInterfaceProps> = ({ messages, onSendMessage, isProcessing, selectedFile, files, onFileSelect }) => {
  const [input, setInput] = useState('');
  const scrollRef = useRef<HTMLDivElement>(null);

  const findFileById = useCallback((id: string) => files?.find(f => f.id === id), [files]);

  const handleDownload = useCallback(async (file: FileMetaData) => {
    try {
      // 优先从 IndexedDB 缓存获取，否则从后端下载
      let blob = await getStoredFileBlob(file.id);
      if (!blob) {
        blob = await downloadFile(file.id);
      }
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = file.name;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error('Download failed:', err);
    }
  }, []);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, selectedFile]);

  const handleSubmit = (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!input.trim() || isProcessing) return;
    onSendMessage(input);
    setInput('');
  };

  return (
    <div className="flex flex-col h-full bg-gray-900/50 backdrop-blur-sm rounded-2xl border border-gray-700/50 overflow-hidden relative">
      {/* Header */}
      <div className="p-4 border-b border-gray-700/50 flex items-center justify-between shrink-0">
        <h2 className="text-sm font-medium text-gray-200 flex items-center gap-2">
          <Bot size={16} className="text-purple-400" />
          Aether 助手
        </h2>
        <span className="text-xs text-gray-500 px-2 py-1 bg-gray-800 rounded-full border border-gray-700">
          RAG 已启用
        </span>
      </div>

      {/* Selected File Context Card */}
      {selectedFile && (
        <div className="mx-4 mt-4 shrink-0 bg-gray-800/60 rounded-xl border border-blue-500/20 shadow-lg backdrop-blur-md overflow-hidden relative group">
          <div className="absolute top-0 left-0 w-1 h-full bg-blue-500/50" />
          <div className="p-3">
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-2 overflow-hidden">
                <FileText size={14} className="text-blue-400 shrink-0" />
                <h3 className="text-sm font-semibold text-blue-100 truncate">{selectedFile.name}</h3>
              </div>
              <span className="text-[10px] uppercase tracking-wider bg-blue-900/40 text-blue-300 px-2 py-0.5 rounded-full border border-blue-800 shrink-0">
                {selectedFile.category.split('/').pop()}
              </span>
            </div>

            <div className="flex items-start gap-2 text-xs text-gray-400 bg-black/20 p-2 rounded-lg">
              <Sparkles size={12} className="text-purple-400 mt-0.5 shrink-0" />
              <p className="line-clamp-2 leading-relaxed italic">
                {selectedFile.summary || "暂无摘要..."}
              </p>
            </div>

            <div className="mt-2 flex items-center gap-2 text-[10px] text-gray-500">
               <BookOpen size={10} />
               <span>当前上下文已激活</span>
            </div>
          </div>
        </div>
      )}

      {/* Messages Area */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4" ref={scrollRef}>
        {messages.length === 0 && !selectedFile && (
          <div className="h-full flex flex-col items-center justify-center space-y-4 text-center opacity-0 animate-in fade-in duration-700">
            <Bot size={48} className="text-gray-700" />
            <div className="max-w-xs">
              <p className="text-gray-400 text-sm mb-4">
                你可以问我任何关于归档文件的问题。我可以总结文档，查找具体数据，或帮助对新项目进行分类。
              </p>
              <div className="grid gap-2">
                {SAMPLE_PROMPTS.map((prompt, i) => (
                  <button
                    key={i}
                    onClick={() => onSendMessage(prompt)}
                    className="text-xs text-left bg-gray-800/50 hover:bg-gray-800 p-2 rounded-lg text-gray-300 transition-colors border border-transparent hover:border-gray-600"
                  >
                    "{prompt}"
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}

        {messages.map((msg) => (
          <div key={msg.id} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <div className={`max-w-[85%] rounded-2xl p-3 text-sm shadow-sm ${
              msg.role === 'user'
                ? 'bg-blue-600 text-white rounded-br-none'
                : 'bg-gray-800 text-gray-200 rounded-bl-none border border-gray-700'
            }`}>
              <div className="whitespace-pre-wrap leading-relaxed">{msg.content}</div>

              {/* Citations/Related Files */}
              {msg.relatedFileIds && msg.relatedFileIds.length > 0 && (
                <div className="mt-3 pt-3 border-t border-gray-700/50">
                  <p className="text-[10px] text-gray-500 mb-2 uppercase tracking-wider font-semibold">参考来源:</p>
                  <div className="space-y-2">
                    {msg.relatedFileIds.map(fid => {
                      const refFile = findFileById(fid);
                      if (!refFile) {
                        return (
                          <span key={fid} className="flex items-center gap-1 text-[10px] bg-gray-950/50 px-2 py-1 rounded border border-gray-700 text-gray-400">
                            <FileText size={8} />
                            ID: {fid.substring(0,4)}
                          </span>
                        );
                      }
                      return (
                        <div key={fid} className="bg-gray-950/60 rounded-lg border border-gray-700 p-2">
                          <div className="flex items-center gap-2 mb-1.5">
                            <FileText size={12} className="text-blue-400 shrink-0" />
                            <span className="text-xs text-gray-200 truncate flex-1">{refFile.name}</span>
                            <span className="text-[9px] bg-blue-900/40 text-blue-300 px-1.5 py-0.5 rounded border border-blue-800 shrink-0">
                              {refFile.category.split('/').pop()}
                            </span>
                          </div>
                          <div className="flex gap-1.5">
                            {onFileSelect && (
                              <button
                                onClick={() => onFileSelect(fid)}
                                className="flex items-center gap-1 text-[10px] px-2 py-1 rounded bg-gray-800 hover:bg-gray-700 text-gray-300 hover:text-white border border-gray-600 transition-colors"
                              >
                                <Eye size={10} />
                                查看
                              </button>
                            )}
                            <button
                              onClick={() => void handleDownload(refFile)}
                              className="flex items-center gap-1 text-[10px] px-2 py-1 rounded bg-gray-800 hover:bg-gray-700 text-gray-300 hover:text-white border border-gray-600 transition-colors"
                            >
                              <Download size={10} />
                              下载
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          </div>
        ))}
        {isProcessing && (
           <div className="flex justify-start">
             <div className="bg-gray-800 rounded-2xl rounded-bl-none p-4 border border-gray-700">
               <div className="flex gap-1">
                 <span className="w-2 h-2 bg-gray-500 rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
                 <span className="w-2 h-2 bg-gray-500 rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
                 <span className="w-2 h-2 bg-gray-500 rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
               </div>
             </div>
           </div>
        )}
      </div>

      {/* Input Area */}
      <div className="p-4 bg-gray-900/30 border-t border-gray-700/50 shrink-0">
        <form onSubmit={handleSubmit} className="relative">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={selectedFile ? `关于 "${selectedFile.name}" 的问题...` : "询问关于文件的问题..."}
            className="w-full bg-gray-950 border border-gray-700 text-gray-200 rounded-xl py-3 pl-4 pr-12 focus:outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 transition-all shadow-inner text-sm placeholder:text-gray-600"
          />
          <button
            type="submit"
            disabled={!input.trim() || isProcessing}
            className="absolute right-2 top-2 p-1.5 bg-blue-600 text-white rounded-lg hover:bg-blue-500 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            <Send size={16} />
          </button>
        </form>
      </div>
    </div>
  );
};

export default ChatInterface;

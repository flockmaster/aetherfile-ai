import React, { useState } from 'react';
import { FileNode } from '../types';
import { CATEGORY_ICONS } from '../constants';
import { ChevronRight, ChevronDown, File } from 'lucide-react';

interface FileExplorerProps {
  structure: FileNode[];
  onFileSelect: (fileId: string) => void;
  selectedFileId?: string;
  searchQuery: string;
}

const escapeRegExp = (value: string) => {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
};

const highlightText = (text: string, query: string) => {
  const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  if (terms.length === 0) return text;

  const pattern = terms.map(escapeRegExp).join('|');
  if (!pattern) return text;

  const regex = new RegExp(`(${pattern})`, 'ig');
  const parts = text.split(regex);

  return parts.map((part, index) => {
    const isMatch = terms.some((term) => part.toLowerCase() === term);
    if (!isMatch) {
      return <span key={`${part}-${index}`}>{part}</span>;
    }
    return (
      <mark key={`${part}-${index}`} className="bg-yellow-300/30 text-yellow-100 rounded px-0.5">
        {part}
      </mark>
    );
  });
};

const FileTreeItem: React.FC<{ 
  node: FileNode; 
  depth: number; 
  onSelect: (id: string) => void;
  selectedId?: string; 
  searchQuery: string;
}> = ({ node, depth, onSelect, selectedId, searchQuery }) => {
  const [isOpen, setIsOpen] = useState(true);

  const toggleOpen = (e: React.MouseEvent) => {
    e.stopPropagation();
    setIsOpen(!isOpen);
  };

  const handleSelect = () => {
    if (node.isFile && node.fileData) {
      onSelect(node.fileData.id);
    } else {
      setIsOpen(!isOpen);
    }
  };

  // Determine Icon
  let Icon = CATEGORY_ICONS.default;
  if (!node.isFile) {
    Icon = isOpen ? CATEGORY_ICONS.open : CATEGORY_ICONS.default;
  } else {
    Icon = CATEGORY_ICONS.document; 
    // Could expand logic based on extension
  }

  return (
    <div className="select-none">
      <div 
        className={`
          flex items-center py-1 px-2 cursor-pointer transition-colors text-sm
          ${node.fileData?.id === selectedId ? 'bg-blue-600/30 text-blue-200' : 'text-gray-400 hover:text-gray-100 hover:bg-white/5'}
        `}
        style={{ paddingLeft: `${depth * 12 + 8}px` }}
        onClick={handleSelect}
      >
        <span className="mr-1 opacity-70" onClick={toggleOpen}>
          {!node.isFile && (
            isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />
          )}
          {node.isFile && <span className="w-[14px] inline-block" />}
        </span>
        
        <Icon size={16} className={`mr-2 ${node.isFile ? 'text-gray-500' : 'text-blue-400'}`} />
        <span className="truncate">{highlightText(node.name, searchQuery)}</span>
      </div>
      
      {isOpen && node.children && (
        <div>
          {node.children.map((child, idx) => (
            <FileTreeItem 
              key={`${child.path}-${idx}`} 
              node={child} 
              depth={depth + 1} 
              onSelect={onSelect}
              selectedId={selectedId}
              searchQuery={searchQuery}
            />
          ))}
        </div>
      )}
    </div>
  );
};

const FileExplorer: React.FC<FileExplorerProps> = ({ structure, onFileSelect, selectedFileId, searchQuery }) => {
  if (structure.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center h-full text-gray-500 text-center p-6">
        <div className="w-16 h-16 rounded-full bg-gray-800 flex items-center justify-center mb-4">
          <File size={24} className="opacity-50" />
        </div>
        <p className="text-sm">{searchQuery.trim() ? "未找到匹配文件" : "暂无归档文件"}</p>
        <p className="text-xs mt-2 opacity-60">
          {searchQuery.trim() ? "尝试更换关键词" : "拖拽文件到悬浮球开始归档"}
        </p>
      </div>
    );
  }

  return (
    <div className="h-full overflow-y-auto">
      <div className="px-4 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wider">
        文件仓库
      </div>
      {structure.map((node, idx) => (
        <FileTreeItem 
          key={idx} 
          node={node} 
          depth={0} 
          onSelect={onFileSelect}
          selectedId={selectedFileId}
          searchQuery={searchQuery}
        />
      ))}
    </div>
  );
};

export default FileExplorer;

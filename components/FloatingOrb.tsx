import React, { useState, useRef } from 'react';
import { AppState } from '../types';
import { Cpu, UploadCloud, CheckCircle, AlertCircle, Loader2 } from 'lucide-react';

interface FloatingOrbProps {
  status: AppState;
  onFileDrop: (files: FileList) => void;
  statusMessage: string;
}

const FloatingOrb: React.FC<FloatingOrbProps> = ({ status, onFileDrop, statusMessage }) => {
  const [isHovering, setIsHovering] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsHovering(true);
  };

  const handleDragLeave = () => {
    setIsHovering(false);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsHovering(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      onFileDrop(e.dataTransfer.files);
    }
  };

  const handleClick = () => {
    inputRef.current?.click();
  };

  // Visual state logic
  const getOrbStyles = () => {
    switch (status) {
      case AppState.PROCESSING:
      case AppState.ANALYZING:
        return "bg-gradient-to-br from-indigo-500 via-purple-500 to-pink-500 animate-pulse shadow-[0_0_30px_rgba(168,85,247,0.6)]";
      case AppState.ERROR:
        return "bg-gradient-to-br from-red-500 to-orange-500 shadow-[0_0_20px_rgba(239,68,68,0.5)]";
      case AppState.IDLE:
      default:
        return isHovering 
          ? "bg-gradient-to-br from-blue-400 to-cyan-400 scale-110 shadow-[0_0_25px_rgba(34,211,238,0.6)]" 
          : "bg-gradient-to-br from-blue-600 to-cyan-600 shadow-[0_0_15px_rgba(34,211,238,0.3)]";
    }
  };

  const renderIcon = () => {
    switch (status) {
      case AppState.PROCESSING:
      case AppState.ANALYZING:
        return <Loader2 className="w-8 h-8 text-white animate-spin" />;
      case AppState.ERROR:
        return <AlertCircle className="w-8 h-8 text-white" />;
      default:
        return isHovering ? <UploadCloud className="w-8 h-8 text-white" /> : <Cpu className="w-8 h-8 text-white" />;
    }
  };

  return (
    <div className="fixed bottom-8 right-8 z-50 flex flex-col items-center gap-3">
      {/* Status Tooltip - macOS style bubble */}
      {(status !== AppState.IDLE || isHovering) && (
        <div className="absolute bottom-24 right-0 w-64 p-3 mb-2 bg-gray-900/80 backdrop-blur-md border border-gray-700 rounded-xl text-sm text-gray-200 shadow-xl transition-all duration-300 animate-in fade-in slide-in-from-bottom-2">
          {status === AppState.IDLE ? "拖拽文件到这里进行分析" : statusMessage}
        </div>
      )}

      {/* The Orb */}
      <div 
        className={`w-20 h-20 rounded-full flex items-center justify-center cursor-pointer transition-all duration-300 ${getOrbStyles()}`}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        onClick={handleClick}
      >
        {renderIcon()}
        
        {/* Hidden File Input for Click */}
        <input 
          type="file" 
          ref={inputRef} 
          className="hidden" 
          multiple 
          onChange={(e) => e.target.files && onFileDrop(e.target.files)} 
        />
      </div>
      
      {/* Reflection effect for 3D look */}
      <div className="absolute bottom-8 right-8 w-20 h-20 rounded-full pointer-events-none bg-gradient-to-t from-transparent to-white/20 rounded-full" />
    </div>
  );
};

export default FloatingOrb;
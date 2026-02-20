import { 
  FileText, 
  Image as ImageIcon, 
  FileCode, 
  FileSpreadsheet, 
  Folder, 
  FolderOpen,
  Home,
  MessageSquare,
  Settings,
  Cpu
} from 'lucide-react';

export const APP_NAME = "AetherFile";

export const CATEGORY_ICONS: Record<string, any> = {
  'default': Folder,
  'open': FolderOpen,
  'document': FileText,
  'image': ImageIcon,
  'code': FileCode,
  'data': FileSpreadsheet,
};

export const SAMPLE_PROMPTS = [
  "我上周的发票存在哪里了？",
  "总结一下这份项目规格说明书。",
  "会议记录里的重点是什么？",
  "查找所有关于“预算”的文件。"
];
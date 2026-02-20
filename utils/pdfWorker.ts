import * as pdfjsLib from 'pdfjs-dist';
import pdfWorkerSrc from 'pdfjs-dist/build/pdf.worker.min.js?url';

export const pdfjs = (pdfjsLib as any).default || pdfjsLib;

let workerConfigured = false;

export const ensurePdfWorker = () => {
  if (workerConfigured) return;
  if (pdfjs.GlobalWorkerOptions) {
    pdfjs.GlobalWorkerOptions.workerSrc = pdfWorkerSrc;
  }
  workerConfigured = true;
};

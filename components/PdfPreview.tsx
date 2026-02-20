import React, { useEffect, useRef, useState } from 'react';
import { ensurePdfWorker, pdfjs } from '../utils/pdfWorker';
import { getStoredFileBlob } from '../utils/fileStore';
import { downloadFile } from '../services/apiService';
import { Loader2 } from 'lucide-react';

interface PdfPreviewProps {
  fileUrl?: string;
  fileId?: string;
  fallbackText?: string;
}

const PdfPreview: React.FC<PdfPreviewProps> = ({ fileUrl, fileId, fallbackText }) => {
  const [pdfDoc, setPdfDoc] = useState<any>(null);
  const [error, setError] = useState<string>('');
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    let isCancelled = false;
    let currentDoc: any = null;

    const loadPdf = async () => {
      try {
        setIsLoading(true);
        setError('');
        setPdfDoc(null);
        ensurePdfWorker();

        const loadingTask = fileUrl
          ? pdfjs.getDocument(fileUrl)
          : await (async () => {
              if (!fileId) {
                throw new Error('缺少 PDF 文件标识，无法恢复预览。');
              }
              const localBlob = await getStoredFileBlob(fileId);
              const storedBlob = localBlob || (await downloadFile(fileId));
              if (!storedBlob) {
                throw new Error('未找到已缓存的 PDF 原文件，请重新上传。');
              }
              const buffer = await storedBlob.arrayBuffer();
              return pdfjs.getDocument({ data: new Uint8Array(buffer) });
            })();

        const doc = await loadingTask.promise;
        currentDoc = doc;
        if (!isCancelled) {
          setPdfDoc(doc);
        }
      } catch (err: any) {
        console.error("Error loading PDF", err);
        if (!isCancelled) {
          setError(err.message || "无法加载 PDF");
        }
      } finally {
        if (!isCancelled) setIsLoading(false);
      }
    };

    loadPdf();
    
    return () => {
      isCancelled = true;
      if (currentDoc) {
          currentDoc.destroy();
      }
    };
  }, [fileId, fileUrl]);

  if (error) {
    return (
      <div className="p-6 bg-gray-900 rounded-lg border border-red-900/50 text-sm">
        <p className="text-red-400">PDF 预览错误: {error}</p>
        {fallbackText && (
          <div className="mt-4 bg-white text-gray-900 rounded-lg p-4 font-mono text-xs whitespace-pre-wrap max-h-[70vh] overflow-auto">
            {fallbackText}
          </div>
        )}
      </div>
    );
  }

  if (isLoading) return (
    <div className="flex items-center justify-center p-12 text-gray-500 bg-gray-900/50 rounded-lg h-96">
      <Loader2 className="w-6 h-6 animate-spin mr-2" />
      <span>正在加载 PDF 预览...</span>
    </div>
  );

  if (!pdfDoc) return null;

  return (
    <div className="flex flex-col items-center gap-4 bg-gray-800/30 p-8 w-full min-h-[500px]">
      {Array.from({ length: pdfDoc.numPages }, (_, i) => (
        <PdfPage key={i + 1} pdfDoc={pdfDoc} pageNumber={i + 1} />
      ))}
    </div>
  );
};

const PdfPage: React.FC<{ pdfDoc: any; pageNumber: number }> = ({ pdfDoc, pageNumber }) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [renderError, setRenderError] = useState<string>('');
  const [containerWidth, setContainerWidth] = useState<number>(0);

  useEffect(() => {
    if (!containerRef.current) return;
    const observer = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect?.width;
      if (typeof width === 'number' && width > 0) {
        setContainerWidth(width);
      }
    });
    observer.observe(containerRef.current);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    let isCancelled = false;
    let renderTask: any = null;

    const renderPage = async () => {
      if (!canvasRef.current || !pdfDoc) return;

      try {
        setRenderError('');
        const page = await pdfDoc.getPage(pageNumber);
        const canvas = canvasRef.current;
        const context = canvas.getContext('2d', { alpha: false });
        if (!context) throw new Error('Canvas 2D context unavailable');

        const unscaledViewport = page.getViewport({ scale: 1 });
        const targetCssWidth = Math.max(1, Math.min(containerWidth || unscaledViewport.width, 1024));
        const scaleForLayout = targetCssWidth / unscaledViewport.width;
        const viewport = page.getViewport({ scale: scaleForLayout });

        const dpr = Math.max(1, Math.min(window.devicePixelRatio || 1, 2));
        let outputScale = dpr;

        // Avoid huge canvases (common cause of "render failed")
        const maxPixels = 16_000_000; // ~16MP
        const proposedPixels = viewport.width * viewport.height * outputScale * outputScale;
        if (proposedPixels > maxPixels) {
          const factor = Math.sqrt(maxPixels / proposedPixels);
          outputScale = outputScale * factor;
        }

        canvas.style.width = `${Math.floor(viewport.width)}px`;
        canvas.style.height = `${Math.floor(viewport.height)}px`;
        canvas.width = Math.max(1, Math.floor(viewport.width * outputScale));
        canvas.height = Math.max(1, Math.floor(viewport.height * outputScale));

        const transform = outputScale !== 1 ? [outputScale, 0, 0, outputScale, 0, 0] : undefined;
        renderTask = page.render({
          canvasContext: context,
          viewport,
          transform,
        });

        await renderTask.promise;
        page.cleanup();
      } catch (error: any) {
        // Ignore cancellations (resize, unmount, strict-mode re-run)
        const name = typeof error?.name === 'string' ? error.name : '';
        if (name === 'RenderingCancelledException') return;
        console.error('Page render error', error);
        if (!isCancelled) {
          setRenderError(error?.message || String(error));
        }
      }
    };

    void renderPage();
    return () => {
      isCancelled = true;
      if (renderTask?.cancel) {
        try {
          renderTask.cancel();
        } catch {
          // ignore
        }
      }
    };
  }, [containerWidth, pdfDoc, pageNumber]);

  if (renderError) {
      return (
          <div className="w-full p-4 flex items-center justify-center bg-gray-900 text-red-300 text-xs border border-red-900/50 rounded">
              Page {pageNumber} render failed: {renderError}
          </div>
      );
  }

  return (
    <div ref={containerRef} className="relative shadow-xl shadow-black/50 rounded-sm overflow-hidden bg-white w-full max-w-4xl">
       <canvas 
        ref={canvasRef} 
        className="block w-full h-auto" 
       />
       <div className="absolute bottom-2 right-2 bg-black/50 px-2 py-0.5 rounded text-[10px] text-white/80 pointer-events-none">
         Page {pageNumber}
       </div>
    </div>
  );
};

export default PdfPreview;

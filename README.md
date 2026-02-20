<div align="center">
<img width="1200" height="475" alt="GHBanner" src="https://github.com/user-attachments/assets/0aa67016-6eaf-458a-adb2-6e31a0763ed6" />
</div>

# Run and deploy your AI Studio app

This contains everything you need to run your app locally.

View your app in AI Studio: https://ai.studio/apps/drive/13UuMR-tB1fQ1-Yz_AaOny_Apz5YT4eYo

## Run Locally

**Prerequisites:**  Node.js


1. Install dependencies:
   `npm install`
2. Set the `GEMINI_API_KEY` in `.env.local` (or configure it in Settings after startup)
3. Run the app:
   `npm run dev`

## Optional Backend Storage

1. Start storage service:
   `npm run storage:dev`
2. In app Settings, set `Storage Backend URL` to `http://127.0.0.1:8787`
3. If browser direct-call to model API fails (CORS), set app `Base URL` to `http://127.0.0.1:8787/v1` to use backend proxy.

## Configuration Priority

- `localStorage` (`aether_api_key`, `aether_base_url`, `aether_model`, `aether_embedding_model`, `aether_storage_url`) has highest priority.
- If `aether_api_key` is empty, the app falls back to `GEMINI_API_KEY` from `.env.local`.

## Notes

- API keys are no longer hardcoded in source.
- If no API key is configured, the app uses offline heuristic mode for categorization and local retrieval responses.
- Retrieval now uses hybrid ranking (keyword + vector similarity when embedding API is available).
- Archived files and chat history are persisted in browser localStorage.
- PDF.js worker is bundled locally via Vite (no runtime dependency on unpkg CDN).
- PDF source blobs are cached in IndexedDB so preview can be restored after refresh.
- If backend storage is configured, metadata and PDF blobs are synchronized to the backend service.
- You can clear all archived files/chat history from Settings via `清空归档数据` (model configs are kept).

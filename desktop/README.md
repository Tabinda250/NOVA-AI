# NOVA AI Desktop (Windows / Tauri v2)

The NOVA AI desktop application wraps the shared `../frontend` Next.js interface inside a native Windows WebView2 shell using **Tauri v2**, and connects to the shared `../backend` FastAPI server (`http://127.0.0.1:8000/api/v1` by default).

## Prerequisites (Windows)

1. **Node.js** 20+ and **npm** 10+
2. **Rust toolchain** (`rustup`):
   - Install from https://rustup.rs/ (includes `rustc` and `cargo`)
3. **Microsoft C++ Build Tools** (Visual Studio Build Tools with *Desktop development with C++*)
4. **Microsoft Edge WebView2 Runtime** (pre-installed on Windows 11; downloadable for Windows 10)

## Setup & Development

1. Start the shared FastAPI backend from `../backend`:
   ```powershell
   cd ..\backend
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
2. Install desktop CLI dependencies:
   ```powershell
   cd ..\desktop
   npm install
   ```
3. Launch the desktop app in development mode (reuses `../frontend` dev server):
   ```powershell
   npm run dev
   ```

## Building the Windows Installer (`.exe` / `.msi`)

```powershell
cd desktop
npm run build
```

This runs `scripts/build-frontend.mjs` (`NOVA_DESKTOP_EXPORT=true` static export into `frontend/out`) and packages the Windows NSIS setup `.exe` and `.msi` installers under `desktop/src-tauri/target/release/bundle/`.

## Persistent Guest Workspace

Tauri WebView2 persists `localStorage` (`nova_guest_id` and theme) in the Windows user data directory across restarts, keeping your NOVA AI guest workspace and conversation history intact between desktop launches.

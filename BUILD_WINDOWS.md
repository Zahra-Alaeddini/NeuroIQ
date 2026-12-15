# Build NeuroIQ Windows installer

## Prerequisites for end users
- Windows 10/11 x64
- Docker Desktop with Linux containers enabled
- Internet for first-run image/model downloads
- Adequate RAM and free disk space for the local Qwen vision model and Docker images

## Build through GitHub Actions
1. Push the repository to GitHub.
2. Go to Actions and select **Build NeuroIQ Windows Installer**.
3. Choose **Run workflow**.
4. The workflow first runs backend smoke tests and builds the Next.js frontend; the Windows installer job starts only if validation passes.
5. Download the `NeuroIQ-Windows-Installer` artifact after the workflow succeeds.
6. For a GitHub Release, push a version tag, e.g. `git tag v0.3.0 && git push origin v0.3.0`.

The generated installer is named `NeuroIQ-Setup-0.3.0-x64.exe`. It contains Electron and the project source. It does not bundle Docker Desktop or model weights. The app starts the Compose stack and downloads model weights on first launch. The backend image installs Tesseract OCR.

## Manual build
```powershell
cd desktop
npm install
npm run stage
npm run dist
```

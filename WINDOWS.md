# NTK Wordstream for Windows

The desktop build is for **64-bit Windows 10 or 11 on Intel or AMD**. Run `NTK-Wordstream-Windows-x64-Setup.exe`, then open NTK Wordstream from the Start menu. It installs for the current user. You don't need to install Python, Node, Rust, Whisper or an API key. The build includes the installer for Microsoft WebView2 and the local multilingual Whisper model, so the download is larger than a simple web app. Use the actual size shown on the download page.

- **Manual** is the starting mode. For automatic local transcription, select **Automatic · offline on your computer**; the setup includes the model. Try the built-in sample first. Manual and Offline modes do not send audio out.
- Direct media links still need internet. Online provider mode is optional and sends audio only after you pick a provider/model, supply its key, and approve that recording. Charges depend on the provider. See [Provider guide](PROVIDERS.md).
- Download text/subtitles before closing. The packaged app keeps audio, keys and drafts out of persistent settings. It uses an internal loopback-only helper, which normally exits when the window closes.
- Initial builds are **unsigned**. Verify the trusted GitHub repository and compare the file against its published SHA-256 first. If Windows flags an unknown publisher under SmartScreen, don't disable protections. On a managed computer, follow your administrator's policy. Use the official source build or verified web edition if the installer is blocked.
- Uninstall from **Settings → Apps → Installed apps**, using **NTK Wordstream → Uninstall**.

## Download / verify a build

When the repository has a GitHub Release for this version, open its **Assets**, download the setup file and checksum, and compare with:

```powershell
Get-FileHash .\NTK-Wordstream-Windows-x64-Setup.exe -Algorithm SHA256
```

If there is no Release yet, a repository maintainer can open **Actions → Windows desktop installer → Run workflow**. From a successful run, download **NTK-Wordstream-Windows-x64** and unzip it. GitHub may require sign-in to access a run artifact, and these artifacts expire after 30 days. The build workflow does not create Releases or publish anything beyond a run artifact. A maintainer can attach a verified installer and its checksum to a Release.

## Build locally (maintainers only)

Use 64-bit Windows with Python 3.12, Node.js, Rust stable, Git, CMake, and MSVC C++ build tools installed. From PowerShell at the repo root:

```powershell
./desktop/prepare-windows.ps1
rustup target add x86_64-pc-windows-msvc
cargo test --manifest-path src-tauri/Cargo.toml --target x86_64-pc-windows-msvc
npx --yes @tauri-apps/cli@2.10.0 build --target x86_64-pc-windows-msvc --bundles nsis
```

The script builds an x64 CPU-only Whisper.cpp executable from pinned source, downloads the model once and verifies SHA-256, and packs the Python sidecar into an executable. The installer bundles the Microsoft WebView2 offline installer through Tauri and packages the shell, helper, speech model, and notices. Build dependency downloads need internet. See [third-party notices](desktop/THIRD-PARTY.md). For a local smoke check set `$env:RUNNER_TEMP = $env:TEMP` and run `./desktop/smoke-installed.ps1 -Installer <setup-path>`. That installs to a temporary location, checks offline speech without network services, confirms the app window and loopback runtime launch, checks helper cleanup, then uninstalls.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
use std::{
    io::{BufRead, BufReader, Read},
    path::{Path, PathBuf},
    process::{Child, ChildStdin, Command, Stdio},
    sync::{mpsc, Mutex},
    thread,
    time::Duration,
};
use tauri::{path::BaseDirectory, Manager, RunEvent, WebviewUrl, WebviewWindowBuilder};
use url::Url;

struct Backend {
    child: Child,
    input: Option<ChildStdin>,
}
impl Drop for Backend {
    fn drop(&mut self) {
        self.input.take(); // EOF asks Python to stop listener and its current native job.
        for _ in 0..75 {
            match self.child.try_wait() {
                Ok(Some(_)) => return,
                Ok(None) => thread::sleep(Duration::from_millis(50)),
                Err(_) => break,
            }
        }
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}
struct Running(Mutex<Option<Backend>>);

fn parse_ready(line: &str) -> Result<(Url, String), String> {
    let fields: Vec<_> = line.split_ascii_whitespace().collect();
    if fields.len() != 3 || fields[0] != "WORDSTREAM_READY" {
        return Err("The installed media helper did not start correctly.".into());
    }
    let port = fields[1].parse::<u16>().ok().filter(|p| *p >= 1024)
        .ok_or("The installed media helper reported an invalid address.")?;
    let token = fields[2];
    if token.len() != 64 || !token.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) {
        return Err("The installed media helper did not create a secure session.".into());
    }
    let url = Url::parse(&format!("http://127.0.0.1:{port}/"))
        .map_err(|_| "The local workspace address is invalid.")?;
    Ok((url, token.to_owned()))
}

fn start_backend(dir: &Path) -> Result<(Backend, Url, String), String> {
    let command_path = dir.join("wordstream-backend.exe");
    let whisper_path = dir.join("engine").join("whisper-cli.exe");
    let model_path = dir.join("engine").join("ggml-base-q5_1.bin");
    if !command_path.is_file() || !whisper_path.is_file() || !model_path.is_file() {
        return Err("Some installation files are missing. Reinstall NTK Wordstream.".into());
    }
    let mut command = Command::new(command_path);
    command.env("WORDSTREAM_WHISPER", whisper_path).env("WORDSTREAM_MODEL", model_path)
        .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000); // CREATE_NO_WINDOW.
    }
    let mut child = command.spawn().map_err(|_| "Could not start the installed NTK Wordstream helper.")?;
    let input = child.stdin.take();
    let mut backend = Backend { child, input };
    let stdout = backend.child.stdout.take().ok_or("Cannot read local helper readiness.")?;
    let (result_tx, result_rx) = mpsc::sync_channel(1);
    thread::spawn(move || {
        let mut message = String::new();
        let result = BufReader::new(stdout).take(512).read_line(&mut message)
            .map(|_| message).map_err(|_| "Cannot read local helper readiness.");
        let _ = result_tx.send(result);
    });
    let line = result_rx.recv_timeout(Duration::from_secs(45))
        .map_err(|_| "The installed media helper had no response within 45 seconds.")??;
    let (url, token) = parse_ready(&line)?;
    Ok((backend, url, token))
}

fn open_workspace(app: &mut tauri::App) -> Result<(), Box<dyn std::error::Error>> {
    let base: PathBuf = app.path().resolve("payload", BaseDirectory::Resource)?;
    let (backend, url, token) = start_backend(&base)?;
    let origin = url.origin();
    let allowed_origin = origin.clone();
    let injection = format!(
        "if (location.origin === '{}') {{ Object.defineProperty(globalThis, '__NTK_WORDSTREAM_DESKTOP_SESSION__', {{value:'{}',writable:false,configurable:false}}); }}",
        origin.ascii_serialization(), token
    );
    app.manage(Running(Mutex::new(Some(backend))));
    WebviewWindowBuilder::new(app, "workspace", WebviewUrl::External(url))
        .title("NTK Wordstream")
        .inner_size(1180.0, 810.0)
        .min_inner_size(420.0, 540.0)
        .on_navigation(move |url| url.origin() == allowed_origin)
        .initialization_script(injection)
        .build()?;
    Ok(())
}

#[cfg(windows)]
#[link(name = "user32")]
extern "system" {
    fn MessageBoxW(window: isize, body: *const u16, caption: *const u16, flags: u32) -> i32;
}
fn show_error(error: &str) {
    #[cfg(windows)]
    {
        let body: Vec<_> = error.encode_utf16().chain(Some(0)).collect();
        let title: Vec<_> = "NTK Wordstream".encode_utf16().chain(Some(0)).collect();
        unsafe { MessageBoxW(0, body.as_ptr(), title.as_ptr(), 0x10); }
    }
    #[cfg(not(windows))]
    eprintln!("{error}");
}
fn main() {
    let app = match tauri::Builder::default().setup(open_workspace).build(tauri::generate_context!()) {
        Ok(app) => app,
        Err(error) => { show_error(&error.to_string()); return; }
    };
    app.run(|handle, event| {
        if matches!(event, RunEvent::Exit) {
            if let Some(state) = handle.try_state::<Running>() {
                if let Ok(mut slot) = state.0.lock() { drop(slot.take()); };
            }
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn trusts_only_local_well_formed_readiness() {
        let good = format!("WORDSTREAM_READY 17841 {}", "a".repeat(64));
        let (url, _) = parse_ready(&good).unwrap();
        assert_eq!(url.as_str(), "http://127.0.0.1:17841/");
        assert!(parse_ready("WORDSTREAM_READY 12 bad").is_err());
        assert!(parse_ready("log line").is_err());
        assert!(parse_ready(&format!("{good} extra")).is_err());
    }
}

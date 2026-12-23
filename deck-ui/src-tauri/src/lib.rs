use serde::{Deserialize, Serialize};
use std::fs::OpenOptions;
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use tauri::{Manager, RunEvent, State};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BridgeInfo {
    pub port: u16,
    pub token: String,
    pub version: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct SystemStatus {
    pub battery_percent: Option<u8>,
    pub charging: bool,
    pub steam_deck: bool,
    pub os: String,
}

struct BridgeState {
    info: Mutex<Option<BridgeInfo>>,
    child: Mutex<Option<Child>>,
}

fn log_bridge(msg: &str) {
    let path = if cfg!(target_os = "windows") {
        std::env::temp_dir().join("deck-library-bridge.log")
    } else {
        PathBuf::from("/tmp/deck-library-bridge.log")
    };
    if let Ok(mut f) = OpenOptions::new().create(true).append(true).open(path) {
        let _ = writeln!(f, "{msg}");
    }
}

/// Set once the interface has run for a moment.
static WINDOW_READY: AtomicBool = AtomicBool::new(false);

/// How the window draws. The graphics card draws and the picture reaches the window through shared memory, which
/// does not depend on the compositor accepting the card's own buffers. When the interface does not start that way,
/// the app opens again drawing with the processor, and keeps doing so until the next version.
#[cfg(target_os = "linux")]
mod drawing {
    use super::*;
    use std::os::unix::process::CommandExt;
    use std::time::Duration;

    const OFF: &str = "WEBKIT_DISABLE_DMABUF_RENDERER";
    const SHARED: &str = "WEBKIT_DMABUF_RENDERER_FORCE_SHM";
    const WAIT: Duration = Duration::from_secs(20);

    fn marker() -> Option<PathBuf> {
        let cache = std::env::var_os("XDG_CACHE_HOME")
            .map(PathBuf::from)
            .filter(|p| p.is_absolute())
            .or_else(|| std::env::var_os("HOME").map(|h| PathBuf::from(h).join(".cache")))?;
        Some(cache.join("deck-library").join("draw-with-processor"))
    }

    /// Choose before the window exists. Returns whether the choice has to be watched.
    pub fn choose() -> bool {
        if std::env::var_os(OFF).is_some() {
            return false;
        }
        let failed = marker()
            .and_then(|p| std::fs::read_to_string(p).ok())
            .is_some_and(|v| v.trim() == env!("CARGO_PKG_VERSION"));
        if failed {
            std::env::set_var(OFF, "1");
            return false;
        }
        std::env::set_var(SHARED, "1");
        true
    }

    pub fn watch(app: tauri::AppHandle) {
        std::thread::spawn(move || {
            std::thread::sleep(WAIT);
            if WINDOW_READY.load(Ordering::SeqCst) {
                return;
            }
            log_bridge("the interface did not start with the graphics card: opening again without it");
            if let Some(path) = marker() {
                if let Some(dir) = path.parent() {
                    let _ = std::fs::create_dir_all(dir);
                }
                let _ = std::fs::write(path, env!("CARGO_PKG_VERSION"));
            }
            stop_bridge(&app);
            if let Ok(exe) = std::env::current_exe() {
                // Set for the new process as well, in case the marker could not be written.
                let error = Command::new(exe)
                    .args(std::env::args_os().skip(1))
                    .env_remove(SHARED)
                    .env(OFF, "1")
                    .exec();
                log_bridge(&format!("could not open again: {error}"));
            }
        });
    }
}

fn stop_bridge(app: &tauri::AppHandle) {
    if let Some(st) = app.try_state::<BridgeState>() {
        if let Ok(mut guard) = st.child.lock() {
            if let Some(mut child) = guard.take() {
                let _ = child.kill();
            }
        }
    }
}

#[tauri::command]
fn window_ready() {
    WINDOW_READY.store(true, Ordering::SeqCst);
}

fn find_app_py() -> Option<PathBuf> {
    if let Ok(explicit) = std::env::var("DECK_LIBRARY_APP") {
        let p = PathBuf::from(&explicit);
        if p.is_file() {
            return Some(p);
        }
        log_bridge(&format!("DECK_LIBRARY_APP not found: {explicit}"));
    }
    let mut candidates = Vec::new();
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            candidates.push(dir.join("app.py"));
            candidates.push(dir.join("../app.py"));
            candidates.push(dir.join("../../app.py"));
            candidates.push(dir.join("../../../app.py"));
            candidates.push(dir.join("../../../../app.py"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join("Applications/DeckLibrary/app.py"));
    }
    if let Ok(cwd) = std::env::current_dir() {
        candidates.push(cwd.join("app.py"));
        candidates.push(cwd.join("../app.py"));
        candidates.push(cwd.join("../../app.py"));
    }
    candidates.into_iter().find(|p| p.is_file())
}

fn spawn_python_bridge() -> Option<(BridgeInfo, Child)> {
    let app_py = match find_app_py() {
        Some(p) => p,
        None => {
            log_bridge("find_app_py returned None");
            return None;
        }
    };
    let python = if cfg!(target_os = "windows") {
        "python"
    } else if PathBuf::from("/usr/bin/python3").is_file() {
        "/usr/bin/python3"
    } else {
        "python3"
    };

    let err_log = if cfg!(target_os = "windows") {
        std::env::temp_dir().join("deck-library-bridge-stderr.log")
    } else {
        PathBuf::from("/tmp/deck-library-bridge-stderr.log")
    };
    let stderr_cfg = OpenOptions::new()
        .create(true)
        .write(true)
        .truncate(true)
        .open(&err_log)
        .map(Stdio::from)
        .unwrap_or_else(|_| Stdio::null());

    let mut cmd = Command::new(python);
    cmd.arg(&app_py)
        .arg("bridge")
        .arg("--updates")
        .stdout(Stdio::piped())
        .stderr(stderr_cfg);

    // Strip AppImage/linuxdeploy GTK env overrides so system Python runs cleanly on SteamOS
    for var in [
        "LD_LIBRARY_PATH",
        "LD_PRELOAD",
        "PYTHONHOME",
        "PYTHONPATH",
        "APPDIR",
        "APPIMAGE",
        "GI_TYPELIB_PATH",
        "GIO_EXTRA_MODULES",
        "GTK_PATH",
        "GTK_EXE_PREFIX",
        "GTK_DATA_PREFIX",
        "GSETTINGS_SCHEMA_DIR",
        "GDK_PIXBUF_MODULE_FILE",
        "GTK_IM_MODULE_FILE",
        "WEBKIT_DISABLE_DMABUF_RENDERER",
        "WEBKIT_DMABUF_RENDERER_FORCE_SHM",
    ] {
        cmd.env_remove(var);
    }

    if let Ok(data_dir) = std::env::var("DECK_LIBRARY_DATA_DIR") {
        if !data_dir.trim().is_empty() {
            cmd.arg("--data-dir").arg(data_dir);
        }
    }
    if std::env::var("DECK_LIBRARY_DEMO").ok().as_deref() == Some("1") {
        cmd.arg("--demo");
    }

    let mut child = match cmd.spawn() {
        Ok(c) => c,
        Err(e) => {
            log_bridge(&format!("failed to spawn {python} {}: {e}", app_py.display()));
            return None;
        }
    };

    let stdout = child.stdout.take()?;
    let mut reader = BufReader::new(stdout);
    // Read up to 20 lines looking for the JSON handshake {"port":...,"token":...}
    for _ in 0..20 {
        let mut line = String::new();
        match reader.read_line(&mut line) {
            Ok(0) => break,
            Ok(_) => {
                let trimmed = line.trim();
                if trimmed.starts_with('{') {
                    if let Ok(info) = serde_json::from_str::<BridgeInfo>(trimmed) {
                        log_bridge(&format!("bridge ready on port {} using {}", info.port, app_py.display()));
                        std::thread::spawn(move || {
                            let mut discard = String::new();
                            while let Ok(n) = reader.read_line(&mut discard) {
                                if n == 0 {
                                    break;
                                }
                                discard.clear();
                            }
                        });
                        return Some((info, child));
                    }
                }
            }
            Err(_) => break,
        }
    }
    log_bridge("bridge exited before handshake");
    let _ = child.kill();
    None
}

fn read_linux_battery() -> (Option<u8>, bool) {
    #[cfg(target_os = "linux")]
    {
        for name in ["BAT1", "BAT0"] {
            let base = format!("/sys/class/power_supply/{name}");
            if let Ok(cap) = std::fs::read_to_string(format!("{base}/capacity")) {
                if let Ok(pct) = cap.trim().parse::<u8>() {
                    let status = std::fs::read_to_string(format!("{base}/status"))
                        .unwrap_or_default()
                        .to_lowercase();
                    return (
                        Some(pct.min(100)),
                        status.contains("charging") && !status.contains("discharging"),
                    );
                }
            }
        }
    }
    (None, false)
}

#[tauri::command]
fn bridge_info(state: State<'_, BridgeState>) -> Option<BridgeInfo> {
    if let Ok(guard) = state.info.lock() {
        if let Some(existing) = guard.clone() {
            return Some(existing);
        }
    }
    if let Some((info, child)) = spawn_python_bridge() {
        if let Ok(mut ig) = state.info.lock() {
            *ig = Some(info.clone());
        }
        if let Ok(mut cg) = state.child.lock() {
            *cg = Some(child);
        }
        return Some(info);
    }
    None
}

#[tauri::command]
fn system_status() -> SystemStatus {
    let (battery_percent, charging) = read_linux_battery();
    let steam_deck = std::env::var("SteamDeck").is_ok()
        || std::env::var("SteamAppId").is_ok()
        || std::path::Path::new("/etc/steamos-release").exists();
    SystemStatus {
        battery_percent,
        charging,
        steam_deck,
        os: std::env::consts::OS.to_string(),
    }
}

#[tauri::command]
fn open_external(url: String) -> Result<(), String> {
    if !url.starts_with("https://") && !url.starts_with("http://") {
        return Err("Only http/https URLs are supported".into());
    }
    #[cfg(target_os = "windows")]
    let status = Command::new("cmd").args(["/C", "start", "", &url]).status();
    #[cfg(target_os = "macos")]
    let status = Command::new("open").arg(&url).status();
    #[cfg(target_os = "linux")]
    let status = Command::new("xdg-open")
        .arg(&url)
        .env_remove("LD_LIBRARY_PATH")
        .status();

    match status {
        Ok(s) if s.success() => Ok(()),
        Ok(s) => Err(format!("Exit code: {:?}", s.code())),
        Err(e) => Err(e.to_string()),
    }
}

#[tauri::command]
fn quit_app(app_handle: tauri::AppHandle) {
    stop_bridge(&app_handle);
    app_handle.exit(0);
}

pub fn run() {
    #[cfg(target_os = "linux")]
    let watched = drawing::choose();

    let (info, child) = match spawn_python_bridge() {
        Some((i, c)) => (Some(i), Some(c)),
        None => (None, None),
    };

    let state = BridgeState {
        info: Mutex::new(info),
        child: Mutex::new(child),
    };

    let app = tauri::Builder::default()
        .manage(state)
        .invoke_handler(tauri::generate_handler![
            bridge_info,
            system_status,
            open_external,
            quit_app,
            window_ready
        ])
        .build(tauri::generate_context!())
        .expect("failed to build Deck Library Tauri application");

    #[cfg(target_os = "linux")]
    if watched {
        drawing::watch(app.handle().clone());
    }

    app.run(|app_handle, event| {
        if let RunEvent::Exit = event {
            stop_bridge(app_handle);
        }
    });
}

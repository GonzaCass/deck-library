use serde::{Deserialize, Serialize};
use std::fs::OpenOptions;
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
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
    if let Some(st) = app_handle.try_state::<BridgeState>() {
        if let Ok(mut guard) = st.child.lock() {
            if let Some(mut child) = guard.take() {
                let _ = child.kill();
            }
        }
    }
    app_handle.exit(0);
}

pub fn run() {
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
            quit_app
        ])
        .build(tauri::generate_context!())
        .expect("failed to build Deck Library Tauri application");

    app.run(|app_handle, event| {
        if let RunEvent::Exit = event {
            if let Some(st) = app_handle.try_state::<BridgeState>() {
                if let Ok(mut guard) = st.child.lock() {
                    if let Some(mut child) = guard.take() {
                        let _ = child.kill();
                    }
                }
            }
        }
    });
}

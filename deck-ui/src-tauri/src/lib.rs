use serde::{Deserialize, Serialize};
use std::io::{BufRead, BufReader};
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

fn find_app_py() -> Option<PathBuf> {
    if let Ok(explicit) = std::env::var("DECK_LIBRARY_APP") {
        let p = PathBuf::from(explicit);
        if p.is_file() {
            return Some(p);
        }
    }
    let mut candidates = Vec::new();
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            candidates.push(dir.join("app.py"));
            candidates.push(dir.join("../app.py"));
            candidates.push(dir.join("../../app.py"));
            candidates.push(dir.join("../../../app.py"));
        }
    }
    if let Ok(cwd) = std::env::current_dir() {
        candidates.push(cwd.join("app.py"));
        candidates.push(cwd.join("../app.py"));
        candidates.push(cwd.join("../../app.py"));
    }
    candidates.into_iter().find(|p| p.is_file())
}

fn spawn_python_bridge() -> Option<(BridgeInfo, Child)> {
    let app_py = find_app_py()?;
    let python = if cfg!(target_os = "windows") {
        "python"
    } else {
        "python3"
    };
    let mut cmd = Command::new(python);
    cmd.arg(&app_py)
        .arg("bridge")
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    if let Ok(data_dir) = std::env::var("DECK_LIBRARY_DATA_DIR") {
        if !data_dir.trim().is_empty() {
            cmd.arg("--data-dir").arg(data_dir);
        }
    }
    if std::env::var("DECK_LIBRARY_DEMO").ok().as_deref() == Some("1") {
        cmd.arg("--demo");
    }
    let mut child = cmd.spawn().ok()?;
    let stdout = child.stdout.take()?;
    let mut reader = BufReader::new(stdout);
    let mut first_line = String::new();
    if reader.read_line(&mut first_line).ok()? == 0 {
        let _ = child.kill();
        return None;
    }
    let info: BridgeInfo = serde_json::from_str(first_line.trim()).ok()?;
    Some((info, child))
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
                    return (Some(pct.min(100)), status.contains("charging") && !status.contains("discharging"));
                }
            }
        }
    }
    (None, false)
}

#[tauri::command]
fn bridge_info(state: State<'_, BridgeState>) -> Option<BridgeInfo> {
    state.info.lock().ok()?.clone()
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
    let status = Command::new("xdg-open").arg(&url).status();

    match status {
        Ok(s) if s.success() => Ok(()),
        Ok(s) => Err(format!("Exit code: {:?}", s.code())),
        Err(e) => Err(e.to_string()),
    }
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
            open_external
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

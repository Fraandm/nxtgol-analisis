#![windows_subsystem = "windows"]

use std::{
    env, fs,
    io::{self, Read, Write},
    net::{Ipv4Addr, TcpStream},
    os::windows::{io::AsRawHandle, process::CommandExt},
    process::{Child, Command, Stdio},
    thread,
    time::{Duration, Instant},
};
use tauri::{Manager, WebviewUrl, WebviewWindowBuilder};
use windows_sys::Win32::{
    Foundation::{CloseHandle, HANDLE},
    System::JobObjects::*,
    UI::WindowsAndMessaging::{MessageBoxW, MB_ICONERROR},
};

const ENGINE: &[u8] = include_bytes!("../../dist/SofaScoreEngine.exe");
const PAUSE: Duration = Duration::from_millis(100);

// El trabajo incluye el proceso de extracción de PyInstaller y sus hijos.
// Si Windows cierra el cliente abruptamente, no queda el puerto ocupado.
struct Job(HANDLE);
impl Drop for Job {
    fn drop(&mut self) {
        unsafe {
            CloseHandle(self.0);
        }
    }
}
impl Job {
    fn new() -> io::Result<Self> {
        unsafe {
            let handle = CreateJobObjectW(std::ptr::null(), std::ptr::null());
            if handle.is_null() {
                return Err(io::Error::last_os_error());
            }
            let job = Self(handle);
            let mut info: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
            info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
            if SetInformationJobObject(
                handle,
                JobObjectExtendedLimitInformation,
                (&info as *const JOBOBJECT_EXTENDED_LIMIT_INFORMATION).cast(),
                std::mem::size_of_val(&info) as u32,
            ) == 0
            {
                return Err(io::Error::last_os_error());
            }
            Ok(job)
        }
    }
    fn attach(&self, child: &mut Child) -> io::Result<()> {
        if unsafe { AssignProcessToJobObject(self.0, child.as_raw_handle()) } == 0 {
            let err = io::Error::last_os_error();
            let _ = child.kill();
            return Err(err);
        }
        Ok(())
    }
}

fn pair(args: &[String], flag: &str, sep: char) -> Option<(f64, f64)> {
    let value = args.iter().enumerate().find_map(|(i, a)| {
        if a == flag {
            args.get(i + 1).map(String::as_str)
        } else {
            a.strip_prefix(&format!("{flag}="))
        }
    })?;
    let (x, y) = value.split_once(sep)?;
    Some((x.parse().ok()?, y.parse().ok()?))
}

fn desktop(port: u16, args: &[String], smoke: bool) -> tauri::Result<i32> {
    let (w, h) = pair(args, "--size", 'x').unwrap_or((1440., 920.));
    let pos = pair(args, "--position", ',');
    let suffix = if cfg!(feature = "preview") && !smoke && env::var_os("NXTGOL_START_RADAR").is_some() {
        "?preview=1&start=radar"
    } else if cfg!(feature = "preview") {
        "?preview=1"
    } else {
        ""
    };
    let url = format!("http://127.0.0.1:{port}/{suffix}");
    let app = tauri::Builder::default()
        .setup(move |app| {
            let base = url.parse::<tauri::Url>()?;
            let origin = base.origin();
            let panel_origin = origin.clone();
            let handle = app.handle().clone();
            let mut window = WebviewWindowBuilder::new(app, "main", WebviewUrl::External(base))
                .title(if cfg!(feature = "preview") {
                    "NxtGol · Vista previa de pronósticos"
                } else {
                    "NxtGol · Análisis de fútbol"
                })
                .inner_size(w.max(800.), h.max(580.))
                .min_inner_size(800., 580.)
                .on_navigation(move |url| url.origin() == origin)
                .on_new_window(move |url, features| {
                    use std::sync::atomic::{AtomicUsize, Ordering};
                    use tauri::webview::NewWindowResponse;
                    static NEXT: AtomicUsize = AtomicUsize::new(1);
                    if url.origin() != panel_origin || !matches!(url.path(), "/" | "/api/health") {
                        return NewWindowResponse::Deny;
                    }
                    let allowed = panel_origin.clone();
                    let label = format!("panel-{}", NEXT.fetch_add(1, Ordering::Relaxed));
                    let child = WebviewWindowBuilder::new(
                        &handle,
                        label,
                        WebviewUrl::External("about:blank".parse().unwrap()),
                    )
                    .window_features(features)
                    .visible(!smoke)
                    .title("NxtGol · Panel independiente")
                    .min_inner_size(800., 580.)
                    .on_navigation(move |dest| {
                        dest.origin() == allowed || dest.as_str() == "about:blank"
                    })
                    .build();
                    match child {
                        Ok(window) => NewWindowResponse::Create { window },
                        Err(_) => NewWindowResponse::Deny,
                    }
                })
                .visible(!smoke);
            window = match pos {
                Some((x, y)) => window.position(x, y),
                None => window.center(),
            };
            if smoke {
                let handle = app.handle().clone();
                thread::spawn(move || {
                    thread::sleep(Duration::from_secs(45));
                    handle.exit(3);
                });
                window = window
                    .initialization_script(include_str!("smoke.js"))
                    .on_document_title_changed(|view, title| match title.as_str() {
                        "SOFA_OK" => view.app_handle().exit(0),
                        "SOFA_ERROR" => view.app_handle().exit(2),
                        _ => {}
                    });
            }
            window.build()?;
            Ok(())
        })
        .build(tauri::generate_context!())?;
    Ok(app.run_return(|_, _| {}))
}

fn run(smoke: bool) -> Result<i32, Box<dyn std::error::Error>> {
    let tmp = tempfile::Builder::new().prefix("SofaScore-").tempdir()?;
    let engine = tmp.path().join("SofaScoreEngine.exe");
    fs::write(&engine, ENGINE)?;
    let args: Vec<_> = env::args()
        .skip(1)
        .filter(|a| a != "--smoke-test")
        .collect();
    let mut cmd = Command::new(&engine);
    cmd.args(&args).creation_flags(0x08000000);
    if args.iter().any(|a| {
        matches!(
            a.as_str(),
            "--classic" | "--no-window" | "--browser" | "--help" | "-h"
        )
    }) {
        return Ok(cmd.status()?.code().unwrap_or(1));
    }
    let ready = tmp.path().join("ready");
    if smoke {
        cmd.env("LOCALAPPDATA", tmp.path())
            .env("NXTGOL_OFFLINE_DAY", "1")
            .args(["--port", "0"]);
        env::set_var("WEBVIEW2_USER_DATA_FOLDER", tmp.path().join("webview"));
    }
    if !smoke {
        if cfg!(feature = "preview") {
            cmd.args(["--port", "0"]);
            if let Some(root) = env::current_exe()?.ancestors().nth(3) {
                cmd.env("NXTGOL_VALIDATION_DB", root.join("training/data/prospective_adaptive.db"));
            }
        } else {
            cmd.env("SOFASCORE_DESKTOP_EXE", env::current_exe()?);
        }
    }
    let job = Job::new()?;
    let mut child = cmd
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .env("SOFASCORE_DESKTOP_READY", &ready)
        .arg("--no-window")
        .spawn()?;
    job.attach(&mut child)?;
    let start = Instant::now();
    let port: u16 = loop {
        if let Some(status) = child.try_wait()? {
            return Err(format!("El motor se cerró al iniciar ({status}).").into());
        }
        if ready.exists() {
            break fs::read_to_string(&ready)?.parse()?;
        }
        if start.elapsed() > Duration::from_secs(60) {
            return Err("El motor no respondió en 60 segundos.".into());
        }
        thread::sleep(PAUSE);
    };
    let result = desktop(port, &args, smoke);
    if child.try_wait()?.is_none() {
        if let Ok(mut stream) = TcpStream::connect((Ipv4Addr::LOCALHOST, port)) {
            stream.set_read_timeout(Some(Duration::from_secs(2)))?;
            let _ = write!(stream,"POST /api/shutdown HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\nContent-Type: application/json\r\nContent-Length: 2\r\n\r\n{{}}");
            let _ = stream.take(4096).read_to_end(&mut Vec::new());
        }
        for _ in 0..50 {
            if child.try_wait()?.is_some() {
                break;
            }
            thread::sleep(PAUSE);
        }
    }
    drop(job);
    child.wait()?;
    let marker = ready.with_extension("update");
    if !smoke && result.is_ok() && marker.is_file() {
        let worker = std::path::PathBuf::from(env::var_os("LOCALAPPDATA").ok_or("LOCALAPPDATA")?)
            .join("sofascore-gui/updates/worker.exe");
        // El instalador debe sobrevivir al Job y a la limpieza del motor temporal.
        let mut file = tempfile::NamedTempFile::new_in(worker.parent().unwrap())?;
        file.write_all(ENGINE)?;
        drop(file.persist(&worker)?);
        Command::new(worker)
            .env("SOFASCORE_UPDATE_TARGET", env::current_exe()?)
            .env("SOFASCORE_UPDATE_TICKET", fs::read_to_string(marker)?)
            .creation_flags(0x08000000)
            .spawn()?;
    }
    if smoke {
        // WebView2 libera los archivos de su perfil unos instantes después.
        let profile = tmp.path().join("webview");
        for _ in 0..30 {
            if !profile.exists() || fs::remove_dir_all(&profile).is_ok() {
                break;
            }
            thread::sleep(PAUSE);
        }
    }
    Ok(result?)
}

fn main() {
    #[cfg(feature = "preview")]
    {
        let data =
            std::path::PathBuf::from(env::var_os("LOCALAPPDATA").unwrap()).join("SofaScorePreview");
        fs::create_dir_all(&data).expect("No se pudo crear el perfil de prueba");
        env::set_var("LOCALAPPDATA", &data);
        env::set_var("SOFASCORE_EXPERIMENTAL_1X2", "1");
        env::set_var("WEBVIEW2_USER_DATA_FOLDER", data.join("webview"));
    }
    let smoke = env::args().any(|a| a == "--smoke-test");
    let code = run(smoke).unwrap_or_else(|err| {
        if !smoke {
            let msg: Vec<u16> = format!("No se pudo abrir NxtGol.\n{err}\0")
                .encode_utf16()
                .collect();
            unsafe {
                MessageBoxW(
                    std::ptr::null_mut(),
                    msg.as_ptr(),
                    windows_sys::w!("NxtGol"),
                    MB_ICONERROR,
                );
            }
        }
        1
    });
    std::process::exit(code)
}

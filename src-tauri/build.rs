fn main() {
    println!("cargo:rerun-if-changed=../dist/SofaScoreEngine.exe");
    tauri_build::build()
}

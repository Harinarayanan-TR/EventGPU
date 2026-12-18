use std::{fs, process::Command};
fn app() -> Command {
    Command::new(env!("CARGO_BIN_EXE_event-horizon"))
}
#[test]
fn reject_invalid() {
    for flags in [
        ["--size", "999999x5"],
        ["--spin", "NaN"],
        ["--step", "0.0"],
        ["--layers", "-1"],
        ["--threads", "9999"],
    ] {
        assert!(!app()
            .args(["render", "bad.png"])
            .args(flags)
            .output()
            .unwrap()
            .status
            .success());
    }
}
#[test]
fn restart_identical_and_detect_damage() {
    let dir = std::env::current_dir()
        .unwrap()
        .join("target")
        .join(format!("check-{}", std::process::id()));
    fs::create_dir_all(&dir).unwrap();
    let run = |name: &str, n: &str, extra: &[&str]| {
        app()
            .current_dir(&dir)
            .args([
                "render",
                name,
                "--backend",
                "cpu",
                "--size",
                "53x31",
                "--samples",
                n,
            ])
            .args(extra)
            .output()
            .unwrap()
            .status
            .success()
    };
    assert!(run("a.png", "1", &[]));
    assert!(!run("a.png", "2", &["--resume", "--spin", "0.7"]));
    assert!(run("a.png", "3", &["--resume"]));
    assert!(run("b.png", "3", &[]));
    assert_eq!(
        fs::read(dir.join("a.png")).unwrap(),
        fs::read(dir.join("b.png")).unwrap()
    );
    let path = dir.join("a.png.ehr");
    let mut bytes = fs::read(&path).unwrap();
    *bytes.last_mut().unwrap() ^= 4;
    fs::write(path, bytes).unwrap();
    assert!(!run("a.png", "4", &["--resume"]));
}
#[test]
fn movie_restart() {
    let dir = std::env::current_dir()
        .unwrap()
        .join("target")
        .join(format!("movie-{}", std::process::id()));
    fs::create_dir_all(&dir).unwrap();
    let keys = std::env::current_dir().unwrap().join("paths/transit.csv");
    let run = |args: &[&str]| {
        app()
            .current_dir(&dir)
            .args([
                "movie",
                "test.mp4",
                "--size",
                "96x54",
                "--seconds",
                "1",
                "--fps",
                "3",
                "--samples",
                "1",
                "--backend",
                "cpu",
                "--keys",
            ])
            .arg(&keys)
            .args(args)
            .output()
            .unwrap()
            .status
            .success()
    };
    assert!(run(&[]));
    let frame = dir.join("test.mp4.frames/000001.png");
    let expected = fs::read(&frame).unwrap();
    fs::rename(&frame, dir.join("held.png")).unwrap();
    assert!(run(&["--resume"]));
    assert_eq!(fs::read(frame).unwrap(), expected);
    assert!(fs::metadata(dir.join("test.mp4")).unwrap().len() > 1000);
}
#[test]
fn desktop_job_recovery() {
    let dir = std::env::current_dir()
        .unwrap()
        .join("target")
        .join(format!("desktop-{}", std::process::id()));
    fs::create_dir_all(&dir).unwrap();
    let options = [
        "--size",
        "51x32",
        "--backend",
        "cpu",
        "--spin",
        "0.8741",
        "--layers",
        "2",
    ];
    assert!(app()
        .current_dir(&dir)
        .args(["render", "saved.png", "--samples", "1"])
        .args(options)
        .output()
        .unwrap()
        .status
        .success());
    fs::rename(dir.join("saved.png"), dir.join("prior.png")).unwrap();
    fs::write(
        dir.join("saved.png.job"),
        format!("{}\n--samples\n2", options.join("\n")),
    )
    .unwrap();
    let run = || {
        app()
            .current_dir(&dir)
            .args(["resume", "saved.png"])
            .output()
            .unwrap()
            .status
            .success()
    };
    assert!(run());
    assert!(!run());
    assert!(app()
        .current_dir(&dir)
        .args(["render", "reference.png", "--samples", "2"])
        .args(options)
        .output()
        .unwrap()
        .status
        .success());
    assert_eq!(
        fs::read(dir.join("saved.png")).unwrap(),
        fs::read(dir.join("reference.png")).unwrap()
    );
}
#[test]
fn job_survives_closed_progress_pipe() {
    let dir = std::env::current_dir()
        .unwrap()
        .join("target")
        .join(format!("pipe-{}", std::process::id()));
    fs::create_dir_all(&dir).unwrap();
    let mut child = app()
        .current_dir(&dir)
        .args([
            "render",
            "silent.png",
            "--backend",
            "cpu",
            "--size",
            "32x18",
            "--samples",
            "2",
        ])
        .stdout(std::process::Stdio::piped())
        .spawn()
        .unwrap();
    drop(child.stdout.take());
    assert!(child.wait().unwrap().success());
    assert!(dir.join("silent.png").is_file());
}

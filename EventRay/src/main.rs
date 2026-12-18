// Progress streams are optional. A closed log reader must not terminate an export.
macro_rules! report {
    ($($args:tt)*) => {{
        use std::io::Write as _;
        let _ = writeln!(std::io::stdout().lock(), $($args)*);
    }};
}
mod cache;
mod camera;
mod compute;
mod desktop;
mod discovery;
mod hdr;
mod imax;
mod job;
mod lab;
mod path;
mod render;
mod scaling;
mod sparse;
mod studio;
mod system;
mod tonemap;
mod worker;
fn main() {
    let args: Vec<_> = std::env::args().skip(1).collect();
    system::signals();
    let result = match args.first().map(String::as_str) {
        Some("discover") => discovery::run(),
        Some("endurance") => discovery::endurance(),
        Some("cache-test") => cache::study(),
        Some("lab-test") => lab::validate(),
        Some("playback-test") => scaling::playback(),
        Some("frame-demo") => scaling::interpolation_demo(),
        Some("sparse-test") => sparse::test(),
        Some("scale-test") => scaling::lab(),
        Some("tune") => compute::tune(),
        Some("reuse-test") => compute::reuse_test(),
        Some(cmd @ ("bench" | "render" | "movie")) => {
            job::Job::parse(&args).and_then(|j| j.run(cmd))
        }
        Some("resume") if args.len() == 2 => job::resume_desktop(&args[1]),
        None => studio::run(false),
        Some("ui-test") => studio::run(true),
        Some("--help" | "-h") => {
            report!("{}", job::HELP);
            Ok(())
        }
        _ => Err(job::HELP.into()),
    };
    if let Err(e) = result {
        eprintln!("EventRay: {e}");
        std::process::exit(1)
    }
}

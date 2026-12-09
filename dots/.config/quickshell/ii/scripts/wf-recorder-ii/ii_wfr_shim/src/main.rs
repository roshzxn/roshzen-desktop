use std::env;
use std::io::{BufRead, Write};
use std::os::fd::OwnedFd;
use std::os::unix::process::CommandExt;
use std::process::{Command, Stdio};
use std::thread;
use std::time::{Duration, Instant};

use libwayshot::WayshotConnection;
use memmap2::MmapMut;
use rustix::fs::{self, SealFlags};
use rustix::shm;
use wayland_client::protocol::wl_shm::Format;

fn mono_us() -> u64 {
    let mut t = libc::timespec { tv_sec: 0, tv_nsec: 0 };
    unsafe { libc::clock_gettime(libc::CLOCK_MONOTONIC, &mut t) };
    t.tv_sec as u64 * 1_000_000 + t.tv_nsec as u64 / 1000
}

fn create_shm(size: usize) -> Option<(OwnedFd, MmapMut)> {
    let name = format!("ii_wfr_{}_{}", std::process::id(), mono_us());
    let fd = shm::open(
        name.as_str(),
        shm::OFlags::CREATE | shm::OFlags::EXCL | shm::OFlags::RDWR,
        fs::Mode::RUSR | fs::Mode::WUSR,
    )
    .ok()?;
    let _ = shm::unlink(name.as_str());
    let _ = fs::fcntl_add_seals(&fd, SealFlags::SHRINK);
    fs::ftruncate(&fd, size as u64).ok()?;
    let mmap = unsafe { MmapMut::map_mut(&fd).ok()? };
    Some((fd, mmap))
}

fn in_pix_fmt(fmt: Format) -> &'static str {
    match fmt {
        Format::Abgr8888 | Format::Xbgr8888 => "rgb0",
        _ => "bgr0",
    }
}

fn push_frame(stdin: &mut impl Write, mmap: &[u8], w: usize, h: usize, stride: usize) -> std::io::Result<()> {
    let row_bytes = w * 4;
    if stride == row_bytes {
        stdin.write_all(&mmap[..row_bytes * h])
    } else {
        for r in 0..h {
            let start = r * stride;
            stdin.write_all(&mmap[start..start + row_bytes])?;
        }
        Ok(())
    }
}

fn main() {
    let mut args = env::args().skip(1);
    let mut ii_control = false;
    let mut output_name: Option<String> = None;
    let mut muxer = String::from("flv");
    let mut codec = String::from("libx264");
    let mut vaapi_dev: Option<String> = None;
    let mut filter: Option<String> = None;
    let mut pix_fmt = String::from("yuv420p");
    let mut fps: u32 = 60;
    let mut params: Vec<(String, String)> = Vec::new();

    while let Some(a) = args.next() {
        match a.as_str() {
            "--ii-control" => ii_control = true,
            "--ii-rate" => {
                if let Some(v) = args.next() {
                    if let Ok(n) = v.parse::<u32>() {
                        fps = n.clamp(5, 240);
                    }
                }
            }
            "-o" => output_name = args.next(),
            "-r" => {
                if let Some(v) = args.next() {
                    if let Ok(n) = v.parse::<u32>() {
                        fps = n.clamp(5, 240);
                    }
                }
            }
            "-m" => {
                if let Some(v) = args.next() {
                    muxer = v;
                }
            }
            "-c" => {
                if let Some(v) = args.next() {
                    codec = v;
                }
            }
            "-d" => vaapi_dev = args.next(),
            "-F" => filter = args.next(),
            "-x" => {
                if let Some(v) = args.next() {
                    pix_fmt = v;
                }
            }
            "-p" => {
                if let Some(v) = args.next() {
                    if let Some((k, val)) = v.split_once('=') {
                        params.push((k.to_string(), val.to_string()));
                    }
                }
            }
            "-b" | "-f" | "-g" | "-a" => {
                let _ = args.next();
            }
            "-y" | "-D" => {}
            _ => {}
        }
    }

    if ii_control {
        thread::spawn(|| {
            let stdin = std::io::stdin();
            for line in stdin.lock().lines() {
                if line.is_err() {
                    break;
                }
            }
        });
    }

    let mut conn = WayshotConnection::new().unwrap_or_else(|e| {
        eprintln!("ii-wf-recorder: wayland connect failed: {e}");
        std::process::exit(1);
    });

    let mut target_out = None;
    for _ in 0..20 {
        let _ = conn.refresh_outputs();
        if let Some(found) = conn
            .get_all_outputs()
            .iter()
            .find(|o| output_name.as_ref().is_none_or(|n| o.name == *n))
            .cloned()
        {
            target_out = Some(found);
            break;
        }
        thread::sleep(Duration::from_millis(100));
    }

    let out = target_out.unwrap_or_else(|| {
        eprintln!("ii-wf-recorder: output {:?} not found", output_name);
        std::process::exit(1);
    });

    // Probe frame format once with an ample sparse shm buffer
    let pw = out.physical_size.width.max(3840) as usize;
    let ph = out.physical_size.height.max(2160) as usize;
    let max_bytes = pw * ph * 4;
    let (fd, mmap) = create_shm(max_bytes).unwrap_or_else(|| {
        eprintln!("ii-wf-recorder: shm alloc failed");
        std::process::exit(1);
    });

    let mut first_fmt = None;
    for _ in 0..15 {
        match conn.capture_output_frame_shm_fd(&out.wl_output, 1, &fd, None) {
            Ok((fmt, _guard)) => {
                first_fmt = Some(fmt);
                break;
            }
            Err(_) => thread::sleep(Duration::from_millis(50)),
        }
    }
    let fmt = first_fmt.unwrap_or_else(|| {
        eprintln!("ii-wf-recorder: initial screencopy failed");
        std::process::exit(1);
    });

    let cap_w = fmt.size.width as usize;
    let cap_h = fmt.size.height as usize;
    let stride = fmt.stride as usize;
    let in_fmt = in_pix_fmt(fmt.format);

    let mut cmd = Command::new("/usr/bin/ffmpeg");
    cmd.args([
        "-y", "-hide_banner", "-nostats", "-loglevel", "error",
        "-fflags", "nobuffer", "-flush_packets", "1",
        "-f", "rawvideo", "-pix_fmt", in_fmt,
        "-s", &format!("{cap_w}x{cap_h}"),
        "-r", &fps.to_string(),
        "-i", "pipe:0",
    ]);

    let is_vaapi = codec.contains("vaapi");
    if is_vaapi {
        if let Some(ref dev) = vaapi_dev {
            cmd.args(["-vaapi_device", dev]);
        }
        let vf = match filter.as_deref() {
            Some(f) if f.contains("scale_vaapi") => format!("format=nv12,hwupload,{f}"),
            _ => "format=nv12,hwupload".to_string(),
        };
        cmd.args(["-vf", &vf]);
    } else {
        cmd.args(["-pix_fmt", &pix_fmt]);
    }

    cmd.args(["-c:v", &codec, "-r", &fps.to_string()]);
    for (k, v) in &params {
        match k.as_str() {
            "b" => { cmd.args(["-b:v", v]); }
            "g" => { cmd.args(["-g", v]); }
            "crf" if codec != "libx264" => {}
            "intra-refresh" if is_vaapi => {}
            other => { cmd.args([&format!("-{other}"), v]); }
        }
    }
    cmd.args(["-f", &muxer, "pipe:1"]);
    cmd.stdin(Stdio::piped())
        .stdout(Stdio::inherit())
        .stderr(Stdio::inherit());
    unsafe {
        cmd.pre_exec(|| {
            libc::prctl(libc::PR_SET_PDEATHSIG, libc::SIGKILL);
            Ok(())
        });
    }

    let mut ff = cmd.spawn().unwrap_or_else(|e| {
        eprintln!("ii-wf-recorder: ffmpeg spawn failed: {e}");
        std::process::exit(1);
    });
    let mut ff_in = ff.stdin.take().unwrap();

    if ii_control {
        eprintln!("ii-base-usec={}", mono_us());
    }
    if push_frame(&mut ff_in, &mmap, cap_w, cap_h, stride).is_err() {
        let _ = ff.kill();
        std::process::exit(1);
    }

    let frame_period = Duration::from_micros(1_000_000 / fps.max(1) as u64);
    loop {
        let tick = Instant::now();
        if let Ok((f, _g)) = conn.capture_output_frame_shm_fd(&out.wl_output, 1, &fd, None) {
            if f.size.width as usize == cap_w && f.size.height as usize == cap_h {
                if push_frame(&mut ff_in, &mmap, cap_w, cap_h, f.stride as usize).is_err() {
                    break;
                }
            }
        }
        let elapsed = tick.elapsed();
        if elapsed < frame_period {
            thread::sleep(frame_period - elapsed);
        }
    }
    let _ = ff.wait();
}

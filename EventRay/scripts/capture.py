"""Drive the original SDL loop in an isolated source snapshot. Run from that snapshot."""
from pathlib import Path
p=Path('src/studio.rs')
s=p.read_text()
i=s.index('                match stage {')
j=s.index('        let present =',i)
s=s[:i]+'''                let f=s.frame.as_ref().unwrap();
                match stage {
                    0 if f.n==6 => {capture=Some("cinema.png"); println!("Cinema {}x{} {} spp {:.2}ms {}",f.internal.0,f.internal.1,f.n,f.ms,s.stats); key(54);stage=1;}
                    1 if s.mode==5 && f.n==8 => {capture=Some("ultra.png");println!("Ultra {}x{} {} spp {:.2}ms {}",f.internal.0,f.internal.1,f.n,f.ms,s.stats);stage=2;stage_at=now;}
                    2 if elapsed>1900 => {println!("idle {}fps {}",s.fps,s.stats);s.path=true;s.playing=true;stage=7;stage_at=now;}
                    7 if elapsed>=15000 => {
                        delays.sort_by(f64::total_cmp);present_delays.sort_by(f64::total_cmp);
                        println!("15s flyby {} frames {} replay {:.3}fps end {}x{} worker {:.2}ms p50/p95 ready {:.2}/{:.2} present {:.2}/{:.2} {}",motion_frames,replay_frames,motion_frames as f64*1000./elapsed as f64,f.internal.0,f.internal.1,f.ms,delays[delays.len()/2],delays[delays.len()*95/100],present_delays[present_delays.len()/2],present_delays[present_delays.len()*95/100],s.stats);
                        stage=10;break;
                    }
                    _=>()
                }
            }
        }
'''+s[j:]
s=s.replace('s.stats = monitor.snapshot();','s.stats = monitor.snapshot();println!("{}ms {}",start.elapsed().as_millis(),s.stats);')
if 'track: usize' in s:
    s=s.replace('s.path=true;s.playing=true;', 's.track=0;s.path=true;s.playing=true;')
p.write_text(s)

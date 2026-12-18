"""Run one dedicated local batch task within a temperature-dependent duty cycle."""
from pathlib import Path
import signal,os,subprocess,sys,time,argparse
def read(path):
    try:return int(path.read_text())
    except (OSError,ValueError):return 0
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--duty',type=float,default=.96)
    ap.add_argument('--adaptive',type=Path,metavar='QUEUE_DIR')
    ap.add_argument('command',nargs=argparse.REMAINDER)
    args=ap.parse_args()
    if not (0<args.duty<=1.) or not args.command:ap.error('Specify a duty in (0,1] and a command')
    sensor=next((f.with_name('temp') for f in Path('/sys/class/thermal').glob('thermal_zone*/type') if f.read_text().strip()=='x86_pkg_temp'),Path('/nonexistent'))
    counter=Path('/sys/devices/system/cpu/cpu0/thermal_throttle/package_throttle_count')
    base=last=read(counter)
    peak=0
    start=time.monotonic()
    level=args.duty
    if args.adaptive:
        import governor
    proc=subprocess.Popen(args.command if args.adaptive else ['nice','-n','12',*args.command],start_new_session=True)
    def send(sig):
        try:os.killpg(proc.pid,sig)
        except ProcessLookupError:pass
    # A lost supervisor can strand a stopped job in its independent session.
    # A pipe owned solely by this parent closes on death, even on SIGKILL.
    rx,tx=os.pipe()
    sentinel=os.fork()
    if sentinel==0:
        os.close(tx)
        os.setsid()
        try:
            if not os.read(rx,1):
                send(signal.SIGTERM)
                send(signal.SIGCONT)
        finally:
            os._exit(0)
    os.close(rx)
    def interrupt(*_):raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    try:
        if args.adaptive:
            return governor.run(proc,send,sensor,counter,args.adaptive)
        while proc.poll() is None:
            t=read(sensor)/1000
            peak=max(peak,t)
            n=read(counter)
            if n>last or t>=84:
                send(signal.SIGSTOP)
                level=max(.48*args.duty,.88*level)
                if n>last:time.sleep(3.)
                while read(sensor)>77500:time.sleep(.35)
                last=n
                send(signal.SIGCONT)
            if t<75:level=min(args.duty,level+.0008)
            duty=level*(1. if t<77 else max(.32,1.-.105*(t-76)))
            period=.029 if duty>.23 else .050
            time.sleep(period*duty)
            if duty<.99 and proc.poll() is None:
                send(signal.SIGSTOP)
                time.sleep(period*(1.-duty))
                send(signal.SIGCONT)
    except KeyboardInterrupt:
        print("Interrupted. Retaining completed checkpoints.",flush=True)
    finally:
        if proc.poll() is None:
            send(signal.SIGTERM)
            send(signal.SIGCONT)
            proc.wait()
        os.write(tx,b'1')
        os.close(tx)
        os.waitpid(sentinel,0)
        peak_info='' if args.adaptive else f', sampled package peak {peak:.1f} C'
        print(f'Elapsed {time.monotonic()-start:.2f}s{peak_info}, throttle delta {read(counter)-base}',flush=True)
    return proc.returncode
if __name__=='__main__':sys.exit(main())

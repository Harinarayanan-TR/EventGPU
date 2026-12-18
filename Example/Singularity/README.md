# The Last Light • Singularity Edition

[Open EventExperience](EventExperience.html) · [Scored first cut](renders/singularity/pilot.mp4) · [Native 8K plate](renders/singularity/plates/gargantua-8k.png) · [Soundtrack](renders/singularity/score.wav) · [5.1](renders/singularity/surround.flac)

![EventExperience on Linux](evidence/v4/experience.png)

The film is a continuous four-minute descent. The first cut is a full-length, early camera and material pass from commit `be82e1e`. The scored MP4 is verified. The second pass has a wider opening, less clipped close approach, per-layer radial shading, a revised angular crossing correction and a new color treatment. The chapter plates and 8K image show that revision. The first cut and the latest trajectory share the radial clock and crossing time. The camera framing readout and stills refer to the revised edition.

| Start | Chapter and native still | Still time |
|---|---|---:|
| 00:00 | [The Silence](renders/singularity/plates/silence.png) | 15 s |
| 00:25 | [The Approach](renders/singularity/plates/approach.png) | 43 s |
| 01:00 | [The Gravitational Abyss](renders/singularity/plates/abyss.png) | 87 s |
| 01:40 | [The Last View](renders/singularity/plates/last-view.png) | 128 s |
| 02:20 | [The Event Horizon](renders/singularity/plates/crossing.png) | 165.203722 s |
| 03:00 | [Beyond Return](renders/singularity/plates/beyond.png) | 206 s |
| 03:40 | [The Last Light](renders/singularity/plates/last-light.png) | 228 s |

The 4K images are native 4096 × 2160, 16-bit display-referred PNG, with four direct samples for the approach and two for the others. The 8K still at 48 seconds is native 8192 × 4320 with two samples using the fine solver. Its detail budget differs from the planned six-sample movie. The 43 second ungraded file is little-endian binary16, row-major RGB, shape (2160,4096,3). The 1.90 preview aspect ratio differs slightly from the native 1.8963 ratio.

## Player and effects

Open `./run.sh experience` or `./run.sh singularity-film`. The offline page prefers the 30 fps cut when present. Missing or unsupported media fall back to an available cut. Check the active label and dimensions, particularly on a browser without 10-bit H.264. Reopen once a queued file is ready. Use the chapter buttons or scrubber. Click the image or press Space in fullscreen to pause, Esc to leave fullscreen. The silent science version uses fixed display mapping. Reduced motion replaces the movie image with a sequence of stills while preserving the playback clock.

[The cue sheet](evidence/v4/cues.csv) contains 2,401 samples at 10 Hz including the endpoint. The first five columns are edit seconds, radius, elapsed proper hours, camera yaw and the largest principal tidal acceleration per metre. The remaining columns are artistic suggestions. Signed seat pitch, roll and yaw and unsigned vibration, bass, air and amber light use normalized fractions. They depend on camera orientation, turn rate, score events and the edit. The player reads these cues from [offline data](evidence/v4/experience.js). The simulator only updates visual meters and starts disabled. No device is discovered or driven. The film makes no physical claim about seat forces. See [audio production](AUDIO_LICENSES.md).

## Optimized 4K master

The running 4K job uses [32-row GPU batches and the native host filter](evidence/v4/speed/README.md) from frame index 178. Its saved manifest pins the implementation and batch setting. Use the normal resume command below. The original Linux preview package predates this optimization. To build this path in a new checkout on an SSE4.1 machine, run `singularity/build-filter.sh` after the normal build. Start a new 4K project with `./run.sh queue start four 32` after preflight. The last argument is optional on subsequent starts. Replacing an existing pinned binary with a different build requires separate validation.

### Adaptive pacing

The 4K and 8K master queues use [a shared power rule](cinematic/render_power.py) at startup, between frames and in the [feedback controller](cinematic/governor.py). AC power permits rendering at any charge. On battery, the queue runs at 50% or higher. It suspends below 50% and resumes automatically when the battery reaches 50% or AC returns. Missing or invalid battery readings while unplugged also suspend the job. The optional 4K group checker waits for AC.

The controller increases duty by three to eight percentage points after three readings with headroom. At 100% duty the worker may submit work continuously. GPU activity can differ from the requested duty because strips already submitted can finish during a rest. GPU windows normally last 95 ms. At low duty the controller spaces launches farther apart. CPU subprocesses such as FFmpeg start at up to 34% duty with 25 ms windows.

The controller reacts to short temperature peaks, competing CPU demand, memory stalls and swap traffic. After repeated heat stops it temporarily caps the ramp, then restores headroom in steps as temperatures stabilize. A temperature of 82 °C or higher, a hardware throttle event or missing thermal telemetry still suspends the worker. Thermal recovery requires a reading of 75 °C or lower and completion of the cooldown. A hardware throttle event requires at least four seconds of rest and resumes at up to 24% duty.

On this laptop the 4K queue runs [a Power Profiles helper](cinematic/thermal_relief.py). Three distinct cooling stops or an increase of at least three hardware throttle counts in 60 seconds can trigger a temporary, laptop-wide Power Saver request. The helper only requests it from Balanced with no other profile holds. Other apps may slow down. The request ends after 20 seconds at or below 73 °C with a minimum hold of 30 seconds, after two minutes at most, or when the queue pauses or ends. A manual override that cancels the hold disables further requests for that run. The helper checks every three seconds and waits at least 30 seconds before requesting another hold. The dashboard shows the power source, charge and active EventRay power request. The queue records transitions in `relief.log`.

The power change updated the 4K producer pin only. The previous manifest is archived as `before-battery-policy.json` in the 4K queue directory. The render settings, shader, input fields, native binaries and encoder settings remain unchanged. Test the controller with `python3 cinematic/test_governor.py` and the profile rules with `python3 cinematic/test_relief.py`.

The single GPU queue owns the output files. Its low-priority monitor runs [additional checks](singularity/proof.py) in parallel when the GPU is active on AC, the package is at most 73 °C and at least 3,000 MiB is available. It checks one published group per eligible sample, starting at the beginning of the movie. It compares encoded file sizes and hashes, source timestamps, frame indices and sample counts. It flags black or repeated source frames outside the fades, including across group boundaries. Read `renders/singularity/queue/four/proof.log` for the coverage and any warnings. This check may lag the renderer or finish before it reaches the last group. The producer still decodes every master group before publication. Run `python3 singularity/test_proof.py` to test the monitor checks.

Use `./run.sh queue status four` for the latest sample and `renders/singularity/queue/four/governor.log` for history. Frame indices in the producer log start at zero. The throttle counter is cumulative since boot. Check its change over a run. To exercise the control logic independently, run `python3 cinematic/test_governor.py` and `python3 cinematic/test_pace.py`.

## Live jobs

Run `./watch-render` in this directory for the live terminal dashboard. It refreshes every four seconds. Press **L** to alternate between the overview and recent raw log lines. Press **Q** or **Ctrl+C** to close the dashboard while rendering continues. Use `./run.sh queue progress four` for a snapshot or `./run.sh queue watch screen` to monitor a different profile. Follow the full producer log with `tail -F renders/singularity/queue/four/run.log`.

The top bar tracks saved frames across the film. The smaller bar tracks the current group. Film time uses minutes, seconds and frames. The chapter is the one at the next frame boundary. The frame-time graph reads left to right, with taller bars for slower frames. The activity table keeps the producer's zero-based frame IDs. The overview uses one-based frame numbers.

Duty is the scheduler's target. GPU busy is measured over a separate sampling interval of roughly four seconds, so the two can differ during a cooling hold. The system header shows the controller sample time. Throttles accumulate since boot. Available RAM is in MiB and RSS is the producer's resident memory. QC counts frames covered by the separate group checker. When cooling, the forecast assumes work can resume immediately. A larger terminal also shows monitor uptime and battery charge.

The dashboard counts distinct stamped frames across finished groups and the current raw spool. It reads metadata without rehashing the large media files. The ETA uses up to 30 recent frame timings and the average encoding time of up to six recent groups. Once a master run has five fresh frame timings, the dashboard prefers those over earlier runs. The estimate assumes uninterrupted operation at a similar pace. Future scenes, power interruptions and the final file assembly can change the actual finish time.

The active job is independent of the chat. The host user service is transient. Closing a browser is harmless. A reboot or ending the user session can stop it. Sleep suspends progress. There is no privileged service or boot-time installation. Run these individually from the project root.

~~~bash
./run.sh queue status screen
tail -f renders/singularity/queue/screen/run.log
./run.sh queue pause screen
./run.sh queue resume screen
./run.sh queue stop screen
singularity/sequence.sh status
singularity/sequence.sh stop
~~~

Pause and stop take effect at the next safe boundary. Stop leaves the work on disk. To cancel all future work, stop the sequence and the active profile. Resume the interrupted profile using its own name. If the sequence stopped while the preview was in progress, start it again after starting or completing the preview. `sequence.sh start` waits for a successful screen job, decodes and checks it, runs science on AC, checks science and the chapter hashes, tests the 4K 10-bit codec, checks free space and starts four. It will exit after requesting four. To restart four directly after a reboot, use its own resume command. Do not run two queues at once.

~~~bash
./run.sh queue resume screen
singularity/sequence.sh start
./run.sh queue status science
./run.sh queue status four
./run.sh queue resume four
~~~

| Profile | Grid | Rate | Settings |
|---|---|---:|---|
| pilot | 342 × 180 | 6 | Early camera, 1 sample, 48 frames/group |
| screen | 608 × 320 | 30 | 1 sample, 2 from 50–106 and 214–231 seconds, 150 frames/group |
| science | 380 × 200 | 6 | 1 sample, full disk shift, 48 frames/group |
| four | 4096 × 2160 | 30 | 4 samples, 30 frames/group |
| eight | 8192 × 4320 | 30 | 6 samples, 30 frames/group |

Every profile traces its own rays. No frame generation or spatial enlargement is used for delivery. Multi-sample frames have a 0.58-frame shutter. The SDR masters encode 10-bit 4:2:0 x264 from 16-bit RGB, CRF 12, with independent closed groups. These intermediates are lossy. They are not lossless HDR masters. 8K is a separate opt-in job. After four has finished and the 8K preflight passes, the commands follow.

~~~bash
python3 cinematic/pace.py --duty .65 python3 singularity/preflight.py eight
./run.sh queue start eight
./run.sh queue status eight
./run.sh queue pause eight
./run.sh queue resume eight
./run.sh queue stop eight
~~~

One 30-frame raw group takes 1.48 GiB at 4K and 5.93 GiB at 8K. The complete uncompressed 4K sequence would take about 356 GiB. Groups retain only verified video and frame records once encoded. The guard allows double scratch plus at least 4 GiB free, and checks projected compressed delivery plus assembly space. The estimate will change with shot complexity. The present internal disk may be insufficient for 8K. No automatic removal of earlier films is authorized. The 4K approach took 67 seconds as a still including PNG verification. A 7,200-frame run can take days. Check actual progress instead of extrapolating a single shot.

Per-frame checksums, configuration and group hashes live in `renders/singularity/queue/PROFILE`. A restart verifies settings and reuses valid groups and any valid raw frames left in the current group. An invalid group is regenerated. A temporary video is checked for clocks and, for master groups, decoded before publication. The completed MP4 appears at `renders/singularity/PROFILE.mp4`. To inspect a completed file run `python3 singularity/review.py four` or substitute its profile. These checks cover stream clocks, decode errors, repeated images, luma and the crossing neighborhood. They do not prove an artifact-free movie. The original pilot source hashes differ from the revised renderer. Preserve it and use a new job name for another preview.

## Rebuild individual stages

After [building the renderer](EVENTRAY_4.md) and while the production queue is idle, use these commands in a separate checkout for experiments. The sample fetch requires network access only when recordings are missing.

~~~bash
python3 singularity/validate.py
python3 singularity/samples.py
python3 cinematic/pace.py --duty .7 python3 singularity/music.py
singularity/listening.sh
python3 singularity/cues.py
python3 cinematic/pace.py --duty .78 python3 singularity/plates.py chapters
python3 cinematic/pace.py --duty .77 python3 singularity/plates.py hero
python3 cinematic/pace.py --duty .78 python3 singularity/produce.py pilot --job revised
python3 cinematic/pace.py --duty .78 python3 singularity/produce.py screen
python3 singularity/review.py screen
python3 singularity/inventory.py
~~~

Use `git show be82e1e:singularity/edition.json` to inspect first-pass settings. Exact first-pass regeneration needs that whole revision and its original shader build, plus the final WAV before muxing. The [manifest](SINGULARITY_MANIFEST.json) records the release snapshot. After future files finish, rebuild the inventory, commit the updated manifest and run `scripts/distribute-v4.sh` to create a new revision-specific archive.

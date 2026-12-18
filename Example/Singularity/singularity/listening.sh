#!/bin/bash
# Recompose surround from the stereo bus, pulse, horns and room return.
set -euo pipefail
cd -- "$(dirname -- "$0")/../renders/singularity"
ffmpeg -loglevel error -nostdin -y -filter_complex_threads 1 -i score.wav -i stems/brass.wav -i stems/pulse.wav -i stems/room.wav \
  -filter_complex '[0:a]channelsplit=channel_layout=stereo[l][r];[1:a]pan=mono|c0=.65*c0+.65*c1[c];[2:a]pan=mono|c0=.5*c0+.5*c1,lowpass=f=82,lowpass=f=82[b];[3:a]volume=1.5,channelsplit=channel_layout=stereo[rl][rr];[l][r][c][b][rl][rr]join=inputs=6:channel_layout=5.1:map=0.0-FL|1.0-FR|2.0-FC|3.0-LFE|4.0-BL|5.0-BR,afade=out:st=232:d=8[out]' \
  -map '[out]' -threads 1 -compression_level 3 -sample_fmt s32 -c:a flac surround.part.flac
ffmpeg -v error -xerror -threads 1 -i surround.part.flac -f null -
ffprobe -v error -show_entries stream=duration,channels,sample_rate,channel_layout,bits_per_raw_sample surround.part.flac
mv surround.part.flac surround.flac

#!/bin/bash
set -eu
cd -- "$(dirname -- "$0")/.."
ffmpeg -v error -nostdin -xerror -y -i renders/descent/scout3.mp4 -i renders/last-light.wav \
  -map 0:v -map 1:a -c:v copy -af volume=-3.8dB -c:a aac -b:a 224k -threads:a 1 \
  -metadata 'title=The Last Light · Scout III' -movflags +faststart renders/last-light-preview.part.mp4
mv renders/last-light-preview{.part,}.mp4
ffprobe -v error -show_entries stream=codec_name,duration,nb_frames,width,height,avg_frame_rate renders/last-light-preview.mp4

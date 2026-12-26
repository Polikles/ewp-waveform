"""Silent opaque companion to a validated, constant-rate alpha master."""

from __future__ import annotations

import json
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path


@dataclass(frozen=True)
class ViewingCopy:
    width: int
    height: int
    frames: int
    fps: Fraction

    def encode(self, ffmpeg: Path, source: Path, scratch: Path) -> list[str]:
        if min(self.width, self.height, self.frames) <= 0 or self.fps <= 0:
            raise ValueError("invalid master geometry or duration")
        background = f"color=c=0x081018:s={self.width}x{self.height}:r={self.fps}"
        overlay = ("[0:v]format=rgba[fg];[1:v][fg]overlay=alpha=straight:format=auto:"
                   "shortest=1,format=yuv420p[v]")
        return [
            str(ffmpeg), "-nostdin", "-n", "-v", "error", "-xerror", "-i", str(source),
            "-f", "lavfi", "-i", background, "-filter_complex", overlay, "-map", "[v]",
            "-frames:v", str(self.frames), "-an", "-c:v", "libx264", "-preset", "fast",
            "-crf", "12", "-pix_fmt", "yuv420p", "-threads", "2", "-movflags", "+faststart",
            str(scratch),
        ]

    def probe(self, ffprobe: Path, scratch: Path) -> list[str]:
        return [
            str(ffprobe), "-v", "error", "-count_frames", "-show_streams", "-of", "json",
            str(scratch),
        ]

    def validate(self, output: bytes) -> None:
        stream, = json.loads(output)["streams"]
        if not (
            stream["codec_name"] == "h264" and stream["pix_fmt"] == "yuv420p"
            and stream["width"] == self.width and stream["height"] == self.height
            and Fraction(stream["avg_frame_rate"]) == self.fps
            and int(stream["nb_read_frames"]) == self.frames
            and int(stream["nb_frames"]) == self.frames
            and Fraction(stream["start_time"]) == 0
            and abs(Fraction(stream["duration"]) - self.frames / self.fps) <= Fraction(1, 1000000)
        ):
            raise ValueError("preview does not match the master")

"""Put each voice clip at the moment its scene starts, and save video/tutorial.mp4."""
import json
import subprocess

import imageio_ffmpeg

t = json.load(open("video/timeline.json"))
lead = t["lead"]
scenes = [s for s in t["scenes"] if s["scene"] != "end"]
end = [s for s in t["scenes"] if s["scene"] == "end"][0]["start"]

cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
       "-ss", f"{lead:.3f}", "-i", "video/raw.webm"]
for s in scenes:
    cmd += ["-i", f"video/audio/{s['scene']}.mp3"]
parts = [f"[{i + 1}:a]adelay={int(s['start'] * 1000)}:all=1[a{i}]" for i, s in enumerate(scenes)]
mix = "".join(f"[a{i}]" for i in range(len(scenes)))
parts.append(f"{mix}amix=inputs={len(scenes)}:normalize=0[aout]")
cmd += ["-filter_complex", ";".join(parts), "-map", "0:v", "-map", "[aout]",
        "-t", f"{end:.3f}", "-c:v", "libx264", "-preset", "slow", "-crf", "28", "-pix_fmt", "yuv420p",
        "-r", "25", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", "video/tutorial.mp4"]
subprocess.run(cmd, check=True)
print("saved video/tutorial.mp4")

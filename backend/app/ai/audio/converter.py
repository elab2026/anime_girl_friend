import shutil
import subprocess
from pathlib import Path
import imageio_ffmpeg


def get_ffmpeg_bin() -> str:
    return shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()


def to_wav_16k_mono(input_path: Path, output_path: Path) -> Path:
    cmd = [
        get_ffmpeg_bin(),
        "-y",
        "-i", str(input_path),
        "-ar", "16000",
        "-ac", "1",
        "-c:a", "pcm_s16le",
        str(output_path),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return output_path

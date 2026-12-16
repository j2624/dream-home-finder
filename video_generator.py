
import argparse
import subprocess
import math
import os
import wave
import struct
import tempfile
from pathlib import Path


def run(command):
    subprocess.run(command, check=True)


def get_duration(file_path):
    result = subprocess.check_output([
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(file_path)
    ])

    return float(result.decode().strip())


def generate_music(file_path):
    sample_rate = 22050
    chord_duration = 3

    chords = [
        (130.81, 164.81, 196.00),
        (110.00, 130.81, 164.81),
        (87.31, 130.81, 174.61),
        (98.00, 146.83, 196.00)
    ]

    with wave.open(str(file_path), "w") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(sample_rate)

        samples = bytearray()

        for chord in chords:
            for i in range(sample_rate * chord_duration):
                t = i / sample_rate

                envelope = math.sin(
                    math.pi * t / chord_duration
                ) ** 2

                sound = sum(
                    math.sin(2 * math.pi * f * t)
                    for f in chord
                ) / len(chord)

                value = int(
                    32767 * 0.25 * envelope * sound
                )

                samples.extend(
                    struct.pack("<h", value)
                )

        audio.writeframes(samples)


def create_video(
    image_path,
    output_path,
    duration=30,
    voice_path="voice.mp3",
    music_path="music.mp3",
    images=None,
    business="",
    website="",
    phone="",
    video_format="vertical",
    background_music=True
):
    fps = 25

    image_list = [image_path] + (images or [])

    for image in image_list:
        if not os.path.isfile(image):
            raise FileNotFoundError(image)

    has_voice = os.path.isfile(voice_path)

    # Automatic narration duration
    if has_voice:
        voice_duration = get_duration(voice_path)

        duration = max(
            duration,
            math.ceil(voice_duration + 2)
        )

    # Video formats
    if video_format == "landscape":
        width, height = 1920, 1080

    elif video_format == "square":
        width, height = 1080, 1080

    else:
        width, height = 1080, 1920

    with tempfile.TemporaryDirectory() as folder:

        folder = Path(folder)

        # Automatic background music
        if background_music:
            if not os.path.isfile(music_path):
                music_path = folder / "background.wav"
                generate_music(music_path)

        total_frames = max(
            round(duration * fps),
            len(image_list) * fps
        )

        duration = total_frames / fps

        base_frames, extra = divmod(
            total_frames,
            len(image_list)
        )

        clips = []

        # Generate clips from all images
        for index, image in enumerate(image_list):

            frames = base_frames + (
                1 if index < extra else 0
            )

            clip_duration = frames / fps

            clip_path = folder / f"clip_{index}.mp4"

            # Slow, smooth Ken Burns zoom. The image is scaled up 3x first
            # so the zoom does not shake or flicker.
            zoom_step = 0.12 / max(frames, 1)
            filters = (
                f"scale={width*3}:{height*3}:"
                "force_original_aspect_ratio=increase,"
                f"crop={width*3}:{height*3},"
                f"zoompan=z='1+{zoom_step:.6f}*on':"
                "x='iw/2-iw/zoom/2':"
                "y='ih/2-ih/zoom/2':"
                f"d=1:s={width}x{height}:fps={fps}"
            )

            if len(image_list) > 1:
                fade = min(1.0, clip_duration / 4)

                filters += (
                    f",fade=t=in:st=0:d={fade},"
                    f"fade=t=out:"
                    f"st={clip_duration-fade}:d={fade}"
                )

            run([
                "ffmpeg", "-y",
                "-loop", "1",
                "-i", str(image),
                "-vf", filters,
                "-frames:v", str(frames),
                "-c:v", "libx264",
                "-preset", "fast",
                "-pix_fmt", "yuv420p",
                "-an",
                str(clip_path)
            ])

            clips.append(clip_path)

        # Combine clips
        concat_file = folder / "clips.txt"

        concat_file.write_text(
            "\n".join(
                f"file '{clip.name}'"
                for clip in clips
            )
        )

        silent_video = folder / "silent.mp4"

        run([
            "ffmpeg", "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_file),
            "-c", "copy",
            str(silent_video)
        ])

        command = [
            "ffmpeg", "-y",
            "-i", str(silent_video)
        ]

        filters = []
        audio_tracks = []
        input_index = 1

        # Add narration
        if has_voice:

            command += ["-i", str(voice_path)]

            filters.append(
                f"[{input_index}:a]"
                "volume=1.0,apad[voice]"
            )

            audio_tracks.append("[voice]")
            input_index += 1

        # Add background music
        if background_music:

            command += [
                "-stream_loop", "-1",
                "-i", str(music_path)
            ]

            filters.append(
                f"[{input_index}:a]"
                "volume=0.12[music]"
            )

            audio_tracks.append("[music]")

        # Business contact information
        video_map = "0:v"

        contact_details = [
            value for value in
            [business, website, phone]
            if value
        ]

        if contact_details:

            contact_file = folder / "contact.txt"

            contact_file.write_text(
                "\n".join(contact_details),
                encoding="utf-8"
            )

            filters.append(
                "[0:v]drawtext="
                f"textfile='{contact_file}':"
                "expansion=none:"
                "fontcolor=white:"
                "fontsize=36:"
                "line_spacing=10:"
                "box=1:"
                "boxcolor=black@0.65:"
                "boxborderw=20:"
                "x=(w-tw)/2:"
                "y=h-th-70[v]"
            )

            video_map = "[v]"

        # Combine narration and music
        if audio_tracks:

            filters.append(
                "".join(audio_tracks)
                + f"amix=inputs={len(audio_tracks)}:"
                "duration=longest:"
                "normalize=0,"
                "alimiter=limit=0.95[a]"
            )

        if filters:
            command += [
                "-filter_complex",
                ";".join(filters)
            ]

        command += ["-map", video_map]

        if audio_tracks:
            command += [
                "-map", "[a]",
                "-c:a", "aac",
                "-b:a", "192k"
            ]

        if contact_details:
            command += [
                "-c:v", "libx264",
                "-preset", "fast",
                "-pix_fmt", "yuv420p"
            ]
        else:
            command += ["-c:v", "copy"]

        command += [
            "-t", str(duration),
            "-movflags", "+faststart",
            output_path
        ]

        run(command)

    print("Video generated successfully!")
    print(f"Duration: {duration} seconds")
    print(f"Format: {video_format}")
    print(f"Images: {len(image_list)}")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument("image_path")
    parser.add_argument("output_path")

    parser.add_argument(
        "--duration", type=float, default=30
    )

    parser.add_argument(
        "--voice", default="voice.mp3"
    )

    parser.add_argument(
        "--music", default="music.mp3"
    )

    parser.add_argument(
        "--images", nargs="*", default=[]
    )

    parser.add_argument("--business", default="")
    parser.add_argument("--website", default="")
    parser.add_argument("--phone", default="")

    parser.add_argument(
        "--format",
        choices=["vertical", "landscape", "square"],
        default="vertical"
    )

    parser.add_argument(
        "--no-music", action="store_true"
    )

    args = parser.parse_args()

    create_video(
        image_path=args.image_path,
        output_path=args.output_path,
        duration=args.duration,
        voice_path=args.voice,
        music_path=args.music,
        images=args.images,
        business=args.business,
        website=args.website,
        phone=args.phone,
        video_format=args.format,
        background_music=not args.no_music
    )

"""
voice_engine.py
Text-to-speech generation using Microsoft Edge TTS, plus the block
splitting logic ported from the original Termux script.

Note on merging: the desktop script used the ffmpeg CLI to concatenate
MP3 blocks. ffmpeg is not something Buildozer can reliably package for
Android without a large, fragile custom recipe, so this module merges
the generated MP3 blocks with a lightweight pure-Python approach
instead (see merge_mp3_files below). If you later add an ffmpeg
p4a recipe to your build, you can swap merge_mp3_files for a subprocess
call without changing anything else in the app.
"""

import os
import asyncio

import edge_tts

MIN_BLOCK_CHARS = 2500
MAX_BLOCK_CHARS = 3000

VOICE_OPTIONS = [
    ("English male documentary voice", "en-US-GuyNeural"),
    ("English female natural voice", "en-US-JennyNeural"),
    ("English female soft voice", "en-US-MichelleNeural"),
    ("British male voice", "en-GB-RyanNeural"),
    ("British female voice", "en-GB-SoniaNeural"),
    ("Australian male voice", "en-AU-WilliamNeural"),
]


def split_into_sentences(text):
    import re
    text = re.sub(r"\s+", " ", text.strip())
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def split_into_blocks(text, min_chars=MIN_BLOCK_CHARS, max_chars=MAX_BLOCK_CHARS):
    """
    Group sentences into blocks between min_chars and max_chars,
    never breaking a sentence apart.
    """
    sentences = split_into_sentences(text)
    blocks = []
    current = ""

    for sentence in sentences:
        candidate = f"{current} {sentence}".strip() if current else sentence

        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                blocks.append(current)
            if len(sentence) > max_chars:
                blocks.append(sentence)
                current = ""
            else:
                current = sentence

    if current:
        blocks.append(current)

    return blocks


async def _generate_one(text, voice, output_path):
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(output_path)


def generate_audio_block(text, voice, output_path):
    """Generate a single MP3 file from text using edge-tts (blocking call)."""
    asyncio.run(_generate_one(text, voice, output_path))


def generate_all_audio(blocks, voice, temp_dir, progress_cb=None):
    """
    Generate MP3 files for each block sequentially.
    progress_cb(done, total) is called after each block, if given.
    """
    file_paths = []
    total = len(blocks)

    for i, block in enumerate(blocks):
        index = i + 1
        filepath = os.path.join(temp_dir, f"{index:03d}.mp3")
        generate_audio_block(block, voice, filepath)
        file_paths.append(filepath)
        if progress_cb:
            progress_cb(index, total)

    return file_paths


def _strip_id3v2(data):
    """Strip a leading ID3v2 tag from an MP3 byte string, if present."""
    if data[:3] == b"ID3":
        # ID3v2 header: 10 bytes, size is a 4-byte synchsafe integer at offset 6
        size_bytes = data[6:10]
        size = (
            (size_bytes[0] & 0x7F) << 21
            | (size_bytes[1] & 0x7F) << 14
            | (size_bytes[2] & 0x7F) << 7
            | (size_bytes[3] & 0x7F)
        )
        return data[10 + size:]
    return data


def merge_mp3_files(file_paths, final_output_path):
    """
    Concatenate MP3 blocks into a single file without re-encoding.
    Edge-TTS outputs constant-format MPEG frames, so raw concatenation
    (after stripping any leading ID3v2 tag from all but the first file)
    plays back correctly in effectively all Android and desktop players.
    This avoids depending on an ffmpeg binary, which Buildozer cannot
    easily package.
    """
    with open(final_output_path, "wb") as out_f:
        for i, path in enumerate(file_paths):
            with open(path, "rb") as in_f:
                data = in_f.read()
            if i > 0:
                data = _strip_id3v2(data)
            out_f.write(data)

"""
gemini_client.py
Handles all communication with the Gemini 2.5 Flash API.

This is a direct port of the chunking / truncation-detection / retry
logic from the original Termux script (my_voice.py), with no behavior
changes -- only reorganized into a class so the Kivy UI layer can call
it from a background thread and report progress via a callback.
"""

import re
import requests

GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"

GEMINI_INPUT_CHUNK_SIZE = 6000
MIN_OUTPUT_RATIO = 0.70


def split_into_sentences(text):
    """Split text into sentences without cutting mid-sentence."""
    text = re.sub(r"\s+", " ", text.strip())
    sentence_pattern = re.compile(r"(?<=[.!?])\s+")
    sentences = sentence_pattern.split(text)
    return [s.strip() for s in sentences if s.strip()]


def chunk_text_for_gemini(text, max_chars=GEMINI_INPUT_CHUNK_SIZE):
    """Split raw input into sentence-safe chunks before sending to Gemini."""
    sentences = split_into_sentences(text)
    chunks = []
    current = ""
    for sentence in sentences:
        candidate = f"{current} {sentence}".strip() if current else sentence
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
            current = sentence
    if current:
        chunks.append(current)
    return chunks


class GeminiError(Exception):
    """Raised for any unrecoverable Gemini API failure."""
    pass


class GeminiClient:
    def __init__(self, api_key, log=None):
        self.api_key = api_key
        self.log = log or (lambda msg: None)

    def call_once(self, chunk_text):
        """Send a single chunk to Gemini and return (result_text, finish_reason)."""
        instruction = (
            "You are a professional narration editor preparing text for "
            "text-to-speech voice-over.\n"
            "Rules you MUST follow strictly:\n"
            "- Keep the exact meaning and ALL information intact.\n"
            "- Do NOT summarize or shorten.\n"
            "- Do NOT add new information.\n"
            "- Only improve punctuation, rhythm, and readability.\n"
            "- Add natural commas, periods, and pauses for human-like narration.\n"
            "- Return the FULL text back, improved, with nothing omitted.\n"
            "- Return ONLY the final narration text, no explanations, "
            "no markdown, no commentary.\n\n"
            "Here is the script segment:\n\n"
            f"{chunk_text}"
        )

        payload = {
            "contents": [{"parts": [{"text": instruction}]}],
            "generationConfig": {
                "maxOutputTokens": 16384,
                "temperature": 0.3,
                "thinkingConfig": {"thinkingBudget": 0},
            },
        }
        params = {"key": self.api_key}

        try:
            response = requests.post(GEMINI_URL, params=params, json=payload, timeout=180)
            response.raise_for_status()
            data = response.json()
        except requests.exceptions.RequestException as e:
            raise GeminiError(f"Network/API failure: {e}")

        candidates = data.get("candidates", [])
        if not candidates:
            raise GeminiError(f"Gemini returned no candidates. Raw: {data}")

        finish_reason = candidates[0].get("finishReason", "")
        parts = candidates[0].get("content", {}).get("parts", [])
        result_text = "".join(p.get("text", "") for p in parts).strip()

        return result_text, finish_reason

    def process_chunk_with_retry(self, chunk_text, depth=0, max_depth=4):
        """
        Send a chunk to Gemini and verify the output isn't truncated.
        If truncated, split the chunk in half and retry recursively.
        """
        label = f"chunk (~{len(chunk_text)} chars, depth {depth})"
        result_text, finish_reason = self.call_once(chunk_text)

        input_len = len(chunk_text)
        output_len = len(result_text)
        ratio = (output_len / input_len) if input_len else 1.0

        truncated = (
            not result_text
            or finish_reason == "MAX_TOKENS"
            or ratio < MIN_OUTPUT_RATIO
        )

        if truncated:
            if depth >= max_depth or input_len < 300:
                self.log(
                    f"WARNING: possible truncation on {label} "
                    f"({input_len} -> {output_len} chars). Using output as-is."
                )
                return result_text if result_text else chunk_text

            self.log(f"NOTICE: {label} looked truncated. Splitting and retrying...")

            sub_chunks = chunk_text_for_gemini(chunk_text, max_chars=input_len // 2)
            if len(sub_chunks) < 2:
                mid = len(chunk_text) // 2
                sub_chunks = [chunk_text[:mid].strip(), chunk_text[mid:].strip()]

            results = []
            for sub in sub_chunks:
                if sub:
                    results.append(self.process_chunk_with_retry(sub, depth + 1, max_depth))
            return " ".join(results).strip()

        return result_text

    def improve_narration(self, text, progress_cb=None):
        """
        Send the script to Gemini in chunks, verifying each chunk's
        output against its input length to catch truncation, and
        stitch the results back together in order.

        progress_cb(done, total) is called after each chunk, if given.
        """
        chunks = chunk_text_for_gemini(text)
        improved_chunks = []

        for i, chunk in enumerate(chunks, start=1):
            self.log(f"Sending chunk {i}/{len(chunks)} to Gemini...")
            result = self.process_chunk_with_retry(chunk)
            improved_chunks.append(result)
            if progress_cb:
                progress_cb(i, len(chunks))

        final_text = " ".join(improved_chunks).strip()

        total_ratio = len(final_text) / len(text) if text else 1.0
        if total_ratio < MIN_OUTPUT_RATIO:
            self.log(
                f"WARNING: final improved narration is significantly shorter "
                f"than the original ({len(text)} -> {len(final_text)} chars)."
            )

        return final_text

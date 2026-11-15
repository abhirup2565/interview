"""Calls are in English: the bot speaks English, and both sides' words are transcribed as English.

Why: Pipecat 1.14 starts Gemini Live's transcription with an empty AudioTranscriptionConfig(), so
Gemini guesses the language of every utterance. Short replies were heard as other languages in
test calls ("Yes" → "Ja, soll ich das", "No" → "Não"), which left the analysis without a usable
answer, and the bot once said goodbye in Portuguese.

Pipecat has no setting for the transcription language, so `use_english_transcription()` replaces
the name `AudioTranscriptionConfig` inside Pipecat's Gemini Live module with one that always passes
`language_codes`. Checked against pipecat-ai 1.14.0 (llm.py builds both input and output
transcription configs from that name in `_connect`). Revisit when upgrading Pipecat: a test fails
if the name is no longer there.
"""

from google.genai import types

from pipecat.services.google.gemini_live import llm as gemini_live
from pipecat.transcriptions.language import Language

# Indian English first (the candidates' accent), then US English. VERBATIM (the default mode): the
# analysis quotes the candidate's exact words, so no "smart" clean-up of what they said.
LANGUAGE = Language.EN_IN
TRANSCRIPTION_LANGUAGES = ["en-IN", "en-US"]


def english_transcription_config(**kwargs) -> types.AudioTranscriptionConfig:
    return types.AudioTranscriptionConfig(**{"language_codes": TRANSCRIPTION_LANGUAGES, **kwargs})


def use_english_transcription() -> None:
    """Safe to call more than once."""
    if not hasattr(gemini_live, "AudioTranscriptionConfig"):
        raise RuntimeError("pipecat's Gemini Live module no longer has AudioTranscriptionConfig: update app/calls/english.py")
    gemini_live.AudioTranscriptionConfig = english_transcription_config

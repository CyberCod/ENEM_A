@echo off
title ENEM Service - Clara Voice Bridge
echo ============================================
echo   ENEM - Emotional Nuance Engine Model
echo   Service Mode: Voice relay to Clara
echo ============================================
echo.

cd /d "%~dp0"

set OUTPUT=%USERPROFILE%\.openclaw\workspace\emotional-state.txt

echo State file: %OUTPUT%
echo.
echo Starting ENEM service with TTS... (Ctrl+C to stop)
echo.

REM --tts enables Kokoro TTS playback of Clara's replies
REM --tts-voice sets the voice (bf_isabella, bf_emma, af_heart, am_adam, etc.)
REM Remove --tts to disable voice replies (text-only mode)
python main.py --service --tts --output "%OUTPUT%"

echo.
echo ENEM service stopped.
pause

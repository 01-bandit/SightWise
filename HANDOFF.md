# SightWise — handoff (2026-12-11) — read this first

Then read `CLAUDE.md` (working rules, commands) and `plans/pending/sightwise-v3-demo.md` (plan, decisions D1–D52).

## HARD RULE (user): ask before ANY change
Ask Hammad and wait for an explicit yes before changing code, docs, plan, Pi files, deleting/moving files.
Exception granted 2026-12-04: git commits as you go (one commit per logical change). Plans, questions, analysis
and read-only checks are fine.

## Status
- **Final demo done (Thu 2026-12-10). It went smoothly and the panel appreciated the work.** One false positive on
  stage: the currency model called a blank A4 sheet a 500 rupee note (see Known issues).
- Report submitted (Dec 6). Team: Anhar Munir, Muhammad Hammad ur Rehman, Ali Hamza; supervisor Ms. Zoya Sumbul
  Zaheer. Never state in the report that one member did the work; never mention the fitting shop.

## System as demoed
- Three systemd services on the Pi 4: `sw-reflex` (C++: 2 x VL53L0X + HC-SR04, beeps, owns the speaker),
  `sw-main` (Python: camera + YOLO NCNN + tracker + hazard scorer, voice, router, OCR, currency, GPS navigation),
  `sw-llm` (llama-server, Qwen2.5-0.5B-Instruct Q4, port 8090). ZeroMQ between sw-main and sw-reflex.
- Starts with safety OFF ("safety on" to enable beeps/warnings). Everyday objects only when asked; person, vehicles,
  pole and stairs warn from 0.40 confidence (others 0.50); stairs announced on sight with the side.
- **Voice:** Moonshine tiny first (`config.STT_ENGINE = "moonshine"`, `hardware/moonshine_stt.py`); if its text is a
  command / object question / small talk, or it is sure (mean log-prob >= -0.10), it is used at once, otherwise
  Whisper tiny.en re-transcribes the same audio; Vosk is the last fallback. Rollback: `STT_ENGINE = "whisper"`.
  VAD: start 2 frames, 200 ms min, noise-floor minimum 20.
- **LLM:** system prompt cached at start-up, answers streamed sentence by sentence.

## Measured (report material)
- Detection ~220 ms/frame indoor, ~300 ms outdoor (NCNN, 3 threads best when alone: 194 / 290 ms).
- Voice, live (32 sentences played into the glasses' mic): 31/32 heard; fast path median 0.7 s end-of-speech to
  reply; Whisper re-check ~4.5 s. Recorded-mic test: 45/52 commands vs Whisper alone 41/52.
- LLM first sentence 2.5-6.6 s after the question is understood (was ~19 s).
- OCR preprocessing 1.3 -> 0.5 s, char accuracy 99.4 -> 99.7 % (12 synthetic camera pages); currency ~0.4 s.
- Older: baseline 316 ms/frame indoor; capture 72 -> 5 ms; quantization tables in `models/*/pi_comparison.md`;
  side beep ~62 ms, front ~134 ms.
- Scripts used: `~/build/{stt_bench,stt_testset,live_test2,thread_bench,ocr_bench,llm_cache}.py` (laptop, not in git).

## Known issues / future work
- **Currency false positives on non-notes** (A4 sheet -> 500 rupees at the demo, above the 0.30 floor). Fix: add a
  "no note" class (paper, hands, background) to the classifier, or gate on a note detector first.
- Retrain the detectors on our own head-mounted frames (~3,100 in `pi_logs/`): weak classes (indoor AP50 medicine
  box 0.00, travel bag 0.02, medicine strip 0.16, person 0.29; outdoor speed_breaker 0.08) are a data problem.
- Moonshine tiny misses some accents/voices (falls back to Whisper, ~4 s); the 0.5B LLM can be confidently wrong
  when a name is misheard.
- The old 32 GB SD card gives bad reads; the Pi runs from the cloned 64 GB card.
- Room reconstruction: future work only (D44).

## Environment + gotchas
- Laptop: Fedora, `~/Desktop/SightWise/sightwise` (git, branch main, remote `SightWise` on GitHub, public). Test venv
  `~/.venvs/sw` (`env -u PYTHONPATH ~/.venvs/sw/bin/python -m pytest`: 212 passed); CAD venv `~/.venvs/cad`.
- Pi: `bandit@10.42.0.254` over the laptop's Ethernet share, passwordless sudo. Deploy: `SW_PI=bandit@10.42.0.254
  ./tools/deploy.sh`, then `sudo systemctl restart sw-main`. Pi gcc is broken (bad SD reads): cross-build sw-reflex
  on the laptop in podman `debian:trixie` with `crossbuild-essential-arm64`.
- `core/command_router.py` has CRLF line endings: edit with `newline=''` or restore CRLF, check `git diff --stat`.
- Never `pkill -f <pattern>` over SSH when the pattern appears in your own command line; use `pkill -f "nam[e]"`.

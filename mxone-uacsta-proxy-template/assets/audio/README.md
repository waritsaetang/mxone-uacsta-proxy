SIP INVITE status prompts
==========================

Optional WAV files for SIP phone status announcements:

- idle.wav: played when the monitored trunk is idle/free.
- busy.wav: played when the monitored trunk is seized/busy.

Recommended format: 8000 Hz, mono, 16-bit PCM WAV.

If these files are not present, the proxy sends a short fallback tone so SIP
INVITE status testing still works.

# Worker

Takes uploaded calls from the queue one at a time, finds who spoke when, writes down the words and scores them. Speech recognition runs on this computer, so no recording is sent to another company.

- Needs `ffmpeg` and the speech models: `sh apps/worker/get_models.sh ~/voice-models`.
- A recording must keep the caller and the agent on separate channels. Anything else gets a clear refusal.
- Room noise is mostly ignored. Other people talking near the caller can still count as the caller.
- In Hindi and Hinglish only timing is scored, because the speech model mishears too many words.
- Speed: about one minute for each minute of call on four shared processor cores.
- Each pass also deletes calls older than 30 days.

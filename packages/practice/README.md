# Practice

- `voice_practice/render.py` turns a written two-person call into a phone-quality recording with exact pauses.
- `caller/` is the automatic caller. It phones a live agent from a browser, says the same recorded words every time, and never uses the microphone. `driver.js` decides what to say next. `demo/build_caller.py` makes the page.

```sh
cd packages/practice/caller && npm install && npm test && npm run build
```

The caller's decisions are tested. The live connection has not been tested yet.

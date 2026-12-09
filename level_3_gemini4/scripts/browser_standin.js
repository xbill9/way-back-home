// Drive the real UI in Chrome with no camera and no voice. Paste into the page
// (DevTools console or a browser-automation javascript tool) BEFORE starting a
// round. It replaces:
//   * getUserMedia -> a canvas captureStream drawing the fixture hands
//     (tests/fixtures/hands, fetched from GitHub so the canvas stays untainted)
//   * SpeechRecognition -> a stand-in whose __say("scan") fires onresult
// and records every {"type":"match"} the backend sends. The app's own
// wake-word, scan-queue and socket code run unchanged.
//
//   await standin.ready;                 // fixtures loaded
//   standin.round({hold: 12000, poseToSay: 700, between: 7000})
//     -> clicks start, holds 1 finger, then for each target in the on-screen
//        sequence poses it, says "scan" poseToSay ms later, and waits.
//   standin.rounds(5, {...})             // the same, five times
//   standin.results()                    // [{round, shown, reported:[...]}]
(() => {
  const base =
    "https://raw.githubusercontent.com/xbill9/way-back-home/main/level_3_gemini4/tests/fixtures/hands/";
  const imgs = {};
  const ready = Promise.all(
    [1, 2, 3, 4, 5].map(
      (d) =>
        new Promise((ok, no) => {
          const im = new Image();
          im.crossOrigin = "anonymous";
          im.onload = () => ((imgs[d] = im), ok());
          im.onerror = no;
          im.src = `${base}hand_${d}.jpg`;
        }),
    ),
  );
  const cv = document.createElement("canvas");
  cv.width = 640;
  cv.height = 480;
  const cx = cv.getContext("2d");
  let pose = 1;
  setInterval(() => imgs[pose] && cx.drawImage(imgs[pose], 0, 0, 640, 480), 30);
  const stream = cv.captureStream(30);
  navigator.mediaDevices.getUserMedia = async (c) => {
    const s = new MediaStream(stream.getVideoTracks().map((t) => t.clone()));
    if (c && c.audio) {
      const ac = new AudioContext();
      s.addTrack(ac.createMediaStreamDestination().stream.getAudioTracks()[0]);
    }
    return s;
  };

  let rec = null;
  let idx = 0;
  class FakeRecognition {
    constructor() {
      rec = this;
    }
    start() {}
    stop() {}
    abort() {}
  }
  window.SpeechRecognition = window.webkitSpeechRecognition = FakeRecognition;
  const say = (word = "scan") => {
    const results = [];
    for (let i = 0; i < idx; i++) results.push([{ transcript: "x" }]);
    const r = [{ transcript: word }];
    r.isFinal = true;
    results.push(r);
    rec.onresult({ resultIndex: idx, results });
    idx++;
  };

  const log = [];
  let current = null;
  const NativeWS = window.WebSocket;
  window.WebSocket = function (...a) {
    const ws = new NativeWS(...a);
    ws.addEventListener("message", (e) => {
      if (typeof e.data !== "string") return;
      try {
        const m = JSON.parse(e.data);
        if (m.type === "match" && current) current.reported.push(m.digit ?? m.count ?? m.value);
      } catch {
        /* not JSON */
      }
    });
    return ws;
  };
  window.WebSocket.prototype = NativeWS.prototype;
  Object.assign(window.WebSocket, NativeWS);

  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const startButton = () =>
    [...document.querySelectorAll("button")].find((b) =>
      /INITIATE|SYNC|RETRY|AGAIN|RESTART/i.test(b.innerText),
    );
  const sequence = () => {
    const m = document.body.innerText.match(/NEURAL SYNC INITIALIZED\n((?:\d\n)+)/);
    return m ? m[1].trim().split("\n").map(Number) : null;
  };

  let roundNo = 0;
  window.standin = {
    ready,
    say,
    setPose: (d) => (pose = d),
    log,
    done: true,
    results: () => log,
    async rounds(n, opts) {
      for (let i = 0; i < n; i++) {
        await this.round(opts);
        this.done = false;
        await wait(4000);
      }
      this.done = true;
    },
    async round({ hold = 12000, poseToSay = 700, between = 7000 } = {}) {
      this.done = false;
      roundNo++;
      pose = 1;
      startButton()?.click();
      await wait(1500); // let the previous round's sequence leave the screen
      let seq = null;
      for (let i = 0; i < 40 && !(seq = sequence()); i++) await wait(250);
      await wait(hold);
      for (const d of seq || []) {
        current = { round: roundNo, shown: d, reported: [] };
        log.push(current);
        pose = d;
        await wait(poseToSay);
        say("scan");
        await wait(between);
      }
      current = null;
      this.done = true;
    },
  };
})();

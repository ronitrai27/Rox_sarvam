/** One voice call: opens the microphone, plays ROX's voice, and keeps the face and the page in step with the voice server. */
import { Room, RoomEvent, Track } from "livekit-client";
import type { Face } from "@/modules/face/createFace";
import { askForRoom, explain } from "./askForRoom";
import { measureLoudness } from "./loudness";
import type { CallView, Task, VoiceEvent } from "./types";

export const NO_CALL: CallView = {
  status: "off",
  muted: false,
  before: "",
  said: { who: "you", text: "", final: true },
  hint: "Ask ROX anything, in Hindi, English, Punjabi or another Indian language.",
  problem: "",
  tasks: [],
};

const MICROPHONE = {
  echoCancellation: true,
  noiseSuppression: true,
  autoGainControl: true,
};

const FALL_PER_SECOND = 2.5;
const ROOM_NOISE = 0.08;

const isActive = (task: Task) =>
  task.state === "running" || task.state === "waiting";

export function createCall(
  face: Face | null,
  show: (view: CallView) => void,
  fillMicrophone: (level: number) => void,
) {
  let view = NO_CALL;
  let room: Room | null = null;
  let audio: AudioContext | null = null;
  let awake: WakeLockSentinel | null = null;
  let you = () => 0;
  let rox = () => 0;
  let filled = 0;
  let lastFrame = 0;
  let talking = false;
  let resting = 0;
  let atRest = true;
  let frame = 0;

  function update(change: Partial<CallView>) {
    view = { ...view, ...change };
    show(view);
  }

  function listen() {
    clearTimeout(resting);
    atRest = false;
    face?.setMode("listening");
  }

  function rest(ms: number) {
    clearTimeout(resting);
    resting = window.setTimeout(() => {
      atRest = true;
      const working = view.tasks.some((task) => task.state === "running");
      face?.setMode(working ? "working" : "idle");
    }, ms);
  }

  function followVoices(now = performance.now()) {
    const fallen = ((now - lastFrame) / 1000) * FALL_PER_SECOND;
    lastFrame = now;
    const loudness = you();
    face?.setLoudness(talking ? rox() : loudness);
    filled = Math.max(
      view.muted ? 0 : (loudness - ROOM_NOISE) * 1.3,
      filled - fallen,
      0,
    );
    fillMicrophone(filled);
    frame = requestAnimationFrame(followVoices);
  }

  function hear(event: VoiceEvent) {
    switch (event.type) {
      case "speech":
        talking = false;
        listen();
        update({ hint: "Listening", problem: "" });
        break;
      case "resume":
      case "thinking":
        if (!talking) listen();
        break;
      case "text":
        update({
          before: "",
          said: { who: "you", text: event.text, final: event.final },
        });
        break;
      case "turn":
        update({
          said: { who: "you", text: event.text, final: true },
          hint: "",
        });
        rest(3000);
        break;
      case "noise":
        update({ hint: "Heard a sound, but no words." });
        rest(600);
        break;
      case "speaking":
        talking = true;
        atRest = false;
        clearTimeout(resting);
        face?.setMode("speaking");
        update({ hint: "" });
        break;
      case "agent":
        update({
          before: view.said.who === "you" ? view.said.text : view.before,
          said: { who: "rox", text: event.text, final: true },
        });
        break;
      case "quiet":
        talking = false;
        rest(200);
        break;
      case "job":
        update({ tasks: addTask(view.tasks, event) });
        if (atRest) rest(0);
        break;
      case "error":
        update({ problem: event.message });
    }
  }

  async function start(language: string) {
    update({ ...NO_CALL, status: "connecting", hint: "Connecting" });
    const mine = new Room({ audioCaptureDefaults: MICROPHONE });
    const speakers = new AudioContext();
    room = mine;
    audio = speakers;

    mine
      .on(RoomEvent.DataReceived, (bytes, _who, _kind, topic) => {
        if (topic === "ears") hear(JSON.parse(new TextDecoder().decode(bytes)));
      })
      .on(RoomEvent.TrackSubscribed, (track) => {
        if (track.kind !== Track.Kind.Audio) return;
        track.attach();
        rox = measureLoudness(speakers, track.mediaStreamTrack);
      })
      .on(RoomEvent.Reconnecting, () =>
        update({ problem: "Connection dropped. Reconnecting." }),
      )
      .on(RoomEvent.Reconnected, () => update({ problem: "" }))
      .on(RoomEvent.Disconnected, () => {
        if (room === mine) stop();
      });

    try {
      const { url, token } = await askForRoom(language);
      if (room !== mine) return;
      await mine.connect(url, token);
      await mine.startAudio().catch(() => {});
      await openMicrophone(mine, speakers);
      if (room !== mine) {
        mine.disconnect();
        return;
      }
      update({ status: "on", hint: "Say something. ROX is listening." });
      followVoices();
      const lock = await navigator.wakeLock
        ?.request("screen")
        .catch(() => null);
      if (room === mine) awake = lock ?? null;
      else lock?.release();
    } catch (error) {
      if (room === mine) stop(explain(error));
    }
  }

  async function openMicrophone(mine: Room, speakers: AudioContext) {
    const sent = await mine.localParticipant.setMicrophoneEnabled(true);
    const track = sent?.track?.mediaStreamTrack;
    if (track && speakers.state !== "closed") {
      you = measureLoudness(speakers, track);
    }
  }

  function stop(problem = "") {
    const old = room;
    room = null;
    talking = false;
    you = () => 0;
    rox = () => 0;
    cancelAnimationFrame(frame);
    filled = 0;
    old?.disconnect();
    audio?.close();
    audio = null;
    awake?.release();
    awake = null;
    update({
      ...NO_CALL,
      problem,
      tasks: view.tasks.filter((task) => !isActive(task)),
    });
    face?.setLoudness(0);
    rest(0);
  }

  async function mute(muted: boolean) {
    if (!room || !audio) return;
    if (muted) await room.localParticipant.setMicrophoneEnabled(false);
    else await openMicrophone(room, audio);
    update({ muted, hint: muted ? "Microphone is off." : "Microphone is on." });
  }

  function tell(message: object) {
    const bytes = new TextEncoder().encode(JSON.stringify(message));
    room?.localParticipant.publishData(bytes, { reliable: true });
  }

  return {
    start,
    stop: () => stop(),
    mute,
    speakIn: (code: string) => tell({ type: "language", code }),
    decide: (task: Task, yes: boolean) =>
      tell({ type: "decide", job: task.id, approval: task.approval?.id, yes }),
    remove() {
      show = () => {};
      if (room) stop();
      clearTimeout(resting);
    },
  };
}

export type Call = ReturnType<typeof createCall>;

function addTask(tasks: Task[], task: Task) {
  const known = tasks.some((old) => old.id === task.id);
  return known
    ? tasks.map((old) => (old.id === task.id ? task : old))
    : [task, ...tasks];
}

import { useEffect, useRef, useState } from "react";
import type { Push } from "./api";

const LEAD = 0.3;

/** The caller's own voice, asking the question. */
export function PlayBack({ code, push }: { code: string; push: Push }) {
  const audio = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [problem, setProblem] = useState("");

  useEffect(() => {
    const player = audio.current;
    if (!player) return;
    const stopAtEnd = () => {
      if (player.currentTime >= push.until + LEAD) player.pause();
    };
    player.addEventListener("timeupdate", stopAtEnd);
    return () => player.removeEventListener("timeupdate", stopAtEnd);
  }, [push]);

  async function toggle() {
    const player = audio.current;
    if (!player) return;
    if (playing) return player.pause();
    setProblem("");
    try {
      player.currentTime = Math.max(0, push.at - LEAD);
      await player.play();
    } catch {
      setProblem("The recording isn't ready yet. Try again in a moment.");
    }
  }

  return (
    <p className="playback">
      <audio
        ref={audio}
        preload="auto"
        src={`/api/calls/${code}/recording`}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
      />
      <button className="plain" onClick={toggle} data-demo="play">
        {playing ? "Stop" : "Hear yourself ask it"}
      </button>
      <span>{clock(push.at)} into the call</span>
      <span className="problem" role="alert">
        {problem}
      </span>
    </p>
  );
}

function clock(seconds: number) {
  return `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
}

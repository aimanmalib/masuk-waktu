"use client";

import { useEffect, useReducer } from "react";
import { demo, type Span } from "@/lib/config";

// One recorded run, replayed span by span. The same machine drives the hero and the stage.
export type Phase = "idle" | "running" | "done";
export type RunState = { phase: Phase; step: number; auto: boolean; runId: number };
export type RunAction = { type: "play" | "next" | "reset" | "tick" | "finish" };

export const idle: RunState = { phase: "idle", step: -1, auto: false, runId: 0 };

/** Complete the span in progress: move on, or finish after the last one. */
export function advance(state: RunState, spans: Span[]): RunState {
  if (state.phase !== "running") return state;
  const step = state.step + 1;
  return step >= spans.length ? { ...state, phase: "done", step } : { ...state, step };
}

export function reduce(state: RunState, action: RunAction, spans: Span[] = demo.probe.spans): RunState {
  const fresh = (auto: boolean): RunState => ({ phase: "running", step: 0, auto, runId: state.runId + 1 });
  switch (action.type) {
    case "play":
      return state.phase === "running" ? { ...state, auto: true } : fresh(true);
    case "next":
      return state.phase === "running" ? { ...advance(state, spans), auto: false } : fresh(false);
    case "tick":
      return state.auto ? advance(state, spans) : state;
    case "finish":
      return { phase: "done", step: spans.length, auto: false, runId: state.runId + 1 };
    case "reset":
      return { ...idle, runId: state.runId + 1 };
  }
}

/** The state a finished run rests in, before anything has played: what the hero shows on its first paint. */
export const rested = (spans: Span[] = demo.probe.spans): RunState => ({ ...idle, phase: "done", step: spans.length });

export function useRun(spans: Span[] = demo.probe.spans, start: RunState = idle) {
  const [state, dispatch] = useReducer((s: RunState, a: RunAction) => reduce(s, a, spans), start);
  useEffect(() => {
    if (state.phase !== "running" || !state.auto) return;
    const timer = setTimeout(() => dispatch({ type: "tick" }), spans[state.step].ms);
    return () => clearTimeout(timer);
  }, [state.phase, state.step, state.auto, state.runId, spans]);
  return { state, dispatch };
}

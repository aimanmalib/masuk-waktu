"use client";

import type { ReactNode } from "react";
import { motion } from "motion/react";
import { cn } from "cn";

type StampProps = { children: ReactNode; tone?: "accent" | "ink"; still?: boolean; className?: string };

/** The rubber stamp that lands when a run ends; `still` = already there on the first paint. Transform and opacity only (animated blur crashes WebKit). */
export function Stamp({ children, tone = "accent", still = false, className }: StampProps) {
  return (
    <motion.span
      initial={still ? false : { opacity: 0, scale: 1.7, rotate: -16 }}
      animate={{ opacity: 1, scale: 1, rotate: -7 }}
      transition={{ type: "spring", stiffness: 520, damping: 22 }}
      data-stamp={tone}
      className={cn(
        "inline-block rounded-md border-4 border-double px-3 py-0.5 text-xl font-extrabold tracking-stamp uppercase",
        tone === "accent" ? "border-primary text-primary" : "border-foreground text-foreground",
        className,
      )}
    >
      {children}
    </motion.span>
  );
}

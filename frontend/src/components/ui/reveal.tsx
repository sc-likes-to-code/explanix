"use client";

import { motion, type HTMLMotionProps } from "motion/react";

/**
 * Fade-and-rise on scroll into view. Respects reduced motion via MotionConfig.
 * Server-rendered hidden; the root layout's <noscript> rule shows it without JS.
 */
export function Reveal({ delay = 0, y = 18, ...props }: HTMLMotionProps<"div"> & { delay?: number; y?: number }) {
  return (
    <motion.div
      data-reveal=""
      initial={{ opacity: 0, y }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-60px" }}
      transition={{ duration: 0.6, delay, ease: [0.22, 1, 0.36, 1] }}
      {...props}
    />
  );
}

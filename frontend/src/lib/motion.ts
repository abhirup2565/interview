import type { MotionProps } from 'motion/react'

/** Shared animation presets. Spread onto a motion element: <motion.div {...fadeInUp} /> */
export const fadeIn = {
  initial: { opacity: 0 },
  animate: { opacity: 1 },
  transition: { duration: 0.2, ease: 'easeOut' },
} satisfies MotionProps

export const fadeInUp = {
  initial: { opacity: 0, y: 12 },
  animate: { opacity: 1, y: 0 },
  transition: { duration: 0.3, ease: 'easeOut' },
} satisfies MotionProps

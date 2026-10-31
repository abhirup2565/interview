/** Small inline icons for the demo's actions (the project has no icon library). */
const iconProps = {
  viewBox: '0 0 20 20',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.7,
  strokeLinecap: 'round' as const,
  strokeLinejoin: 'round' as const,
  width: 16,
  height: 16,
  'aria-hidden': true,
}

export function EyeIcon() {
  return (
    <svg {...iconProps}>
      <path d="M2 10s3-5.5 8-5.5S18 10 18 10s-3 5.5-8 5.5S2 10 2 10Z" />
      <circle cx="10" cy="10" r="2.5" />
    </svg>
  )
}

export function PencilIcon() {
  return (
    <svg {...iconProps}>
      <path d="m13.5 3.5 3 3L7 16H4v-3l9.5-9.5Z" />
    </svg>
  )
}

export function CheckIcon() {
  return (
    <svg {...iconProps}>
      <path d="m4 10.5 4 4 8-9" />
    </svg>
  )
}

export function TrashIcon() {
  return (
    <svg {...iconProps}>
      <path d="M3.5 5.5h13M8 5.5V4h4v1.5M5 5.5l1 11h8l1-11" />
    </svg>
  )
}

export function DownloadIcon() {
  return (
    <svg {...iconProps}>
      <path d="M10 3v9m0 0-3.5-3.5M10 12l3.5-3.5M4 15.5h12" />
    </svg>
  )
}

export function BrandMark({ className = 'h-7 w-7' }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 36 36"
      fill="none"
      aria-hidden="true"
      className={className}
    >
      {/* Minimal monochrome geometric dermal-lens / cortex monogram */}
      <rect
        x="1.5"
        y="1.5"
        width="33"
        height="33"
        rx="6"
        stroke="currentColor"
        strokeWidth="1.75"
      />
      <circle cx="18" cy="18" r="9.5" stroke="currentColor" strokeWidth="1.75" />
      <path
        d="M22.2 13.8A6 6 0 1 0 22.2 22.2"
        stroke="currentColor"
        strokeWidth="2.1"
        strokeLinecap="square"
      />
      <circle cx="18" cy="18" r="1.9" fill="currentColor" />
    </svg>
  );
}

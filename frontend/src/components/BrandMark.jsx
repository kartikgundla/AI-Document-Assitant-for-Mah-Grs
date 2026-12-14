// Renders the quiet page-with-check identity mark described in DESIGN.md.
// Uses currentColor so it automatically adapts between Neel accent and white on buttons.
// Kept simple and geometric so it reads clearly at small sizes in headers and sidebars.

export default function BrandMark({ size = 20 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M6 3.5H15L18.5 7V20.5H6V3.5Z"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinejoin="round"
      />
      <path
        d="M9.5 11H15M9.5 15L11.5 17L15.5 13"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

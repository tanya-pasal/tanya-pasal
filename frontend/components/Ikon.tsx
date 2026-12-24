import type { SVGProps } from "react";

type Props = SVGProps<SVGSVGElement>;

function dasar(props: Props) {
  return {
    width: 16,
    height: 16,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.8,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    "aria-hidden": true,
    ...props,
  };
}

export function IkonCentang(props: Props) {
  return (
    <svg {...dasar(props)}>
      <path d="M20 6 9 17l-5-5" />
    </svg>
  );
}

export function IkonSegitiga(props: Props) {
  return (
    <svg {...dasar(props)}>
      <path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" />
      <path d="M12 9v4" />
      <path d="M12 17h.01" />
    </svg>
  );
}

export function IkonSilang(props: Props) {
  return (
    <svg {...dasar(props)}>
      <circle cx="12" cy="12" r="9" />
      <path d="m15 9-6 6" />
      <path d="m9 9 6 6" />
    </svg>
  );
}

export function IkonTutup(props: Props) {
  return (
    <svg {...dasar(props)}>
      <path d="M18 6 6 18" />
      <path d="m6 6 12 12" />
    </svg>
  );
}

export function IkonKirim(props: Props) {
  return (
    <svg {...dasar(props)}>
      <path d="M12 19V5" />
      <path d="m5 12 7-7 7 7" />
    </svg>
  );
}

export function IkonHentikan(props: Props) {
  return (
    <svg {...dasar(props)}>
      <rect x="6" y="6" width="12" height="12" rx="1.5" fill="currentColor" stroke="none" />
    </svg>
  );
}

export function IkonPanah(props: Props) {
  return (
    <svg {...dasar(props)}>
      <path d="M5 12h14" />
      <path d="m13 6 6 6-6 6" />
    </svg>
  );
}

export function IkonTautan(props: Props) {
  return (
    <svg {...dasar(props)}>
      <path d="M15 3h6v6" />
      <path d="M10 14 21 3" />
      <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />
    </svg>
  );
}

export function IkonPlus(props: Props) {
  return (
    <svg {...dasar(props)}>
      <path d="M12 5v14" />
      <path d="M5 12h14" />
    </svg>
  );
}

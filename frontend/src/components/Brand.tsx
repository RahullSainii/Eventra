export function Brand() {
  return (
    <div className="brand inline-flex items-center gap-2.5">
      <svg
        aria-hidden="true"
        width="40"
        height="40"
        viewBox="0 0 40 40"
        fill="none"
      >
        <g transform="rotate(-13 20 20)">
          <path
            fill="currentColor"
            d="M2 11a5 5 0 0 1 5-5h26a5 5 0 0 1 5 5v5a4 4 0 0 0 0 8v5a5 5 0 0 1-5 5H7a5 5 0 0 1-5-5v-5a4 4 0 0 0 0-8z"
          />
          <path
            stroke="white"
            strokeWidth="3"
            strokeLinecap="round"
            d="M12 14h10m-10 6h7m-7 6h10"
          />
          <path
            stroke="white"
            strokeWidth="2"
            strokeLinecap="round"
            strokeDasharray="1 4"
            d="M28 10v21"
          />
        </g>
      </svg>
      Eventra
    </div>
  );
}

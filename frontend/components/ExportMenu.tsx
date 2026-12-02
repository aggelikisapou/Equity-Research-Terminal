"use client";

import { useEffect, useRef, useState, type MouseEvent as ReactMouseEvent } from "react";

import { EXPORT_STATEMENTS, type DcfParams, type ExportStatementKey, type TickerInfo } from "@/lib/types";

interface Props {
  tickerInfo: TickerInfo | null;
  buildExportUrl: (statements: ExportStatementKey[]) => string;
}

export default function ExportMenu({ tickerInfo, buildExportUrl }: Props) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, []);

  const ddmDisabled = !tickerInfo || !tickerInfo.hasDividend;

  return (
    <div className="export-menu" ref={containerRef}>
      <button className="btn secondary" onClick={() => setOpen((v) => !v)}>
        📑 Export Model...
      </button>
      {open && (
        <div className="export-menu-dropdown">
          {EXPORT_STATEMENTS.map(({ key, label }) => {
            const disabled = key === "ddm" && ddmDisabled;
            return (
              <a
                key={key}
                className="export-menu-item"
                title={disabled ? "N/A: Company does not issue dividends." : undefined}
                aria-disabled={disabled}
                href={disabled ? undefined : buildExportUrl([key])}
                onClick={(e: ReactMouseEvent<HTMLAnchorElement>) => { if (disabled) e.preventDefault(); else setOpen(false); }}
              >
                <span>{label}</span>
                {disabled && <span className="export-menu-item-tip">N/A</span>}
              </a>
            );
          })}
          <a
            className="export-menu-item"
            href={buildExportUrl(ddmDisabled
              ? EXPORT_STATEMENTS.filter((s) => s.key !== "ddm").map((s) => s.key)
              : EXPORT_STATEMENTS.map((s) => s.key))}
            onClick={() => setOpen(false)}
            style={{ borderTop: "1px solid var(--border)", marginTop: 4, paddingTop: 10, fontWeight: 600 }}
          >
            Export All (combined workbook)
          </a>
        </div>
      )}
    </div>
  );
}

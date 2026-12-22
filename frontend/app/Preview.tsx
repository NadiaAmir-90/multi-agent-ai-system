import { useState, useEffect, useRef } from "react";
import {
  ExternalLink,
  Monitor,
  Tablet,
  Smartphone,
  RotateCw,
  ChevronDown,
  Globe2,
  PanelsTopLeft,
} from "lucide-react";
import type { Pages } from "./client";
export function Preview({
  id,
  pages,
  revision,
  onPick,
}: {
  id: string;
  pages: Pages;
  revision: number;
  onPick: (id: string) => void;
}) {
  const [device, setDevice] = useState("Desktop"),
    [route, setRoute] = useState("index.html"),
    [version, refresh] = useState(0);
  const frame = useRef<HTMLIFrameElement>(null);
  const [picking, pick] = useState(false),
    [loaded, setLoaded] = useState(0);
  useEffect(() => {
    if (!picking) return;
    const doc = frame.current?.contentDocument;
    if (!doc) return;
    function select(e: MouseEvent) {
      e.preventDefault();
      const target = (e.target as Element)
        ?.closest?.('[data-edit="text"]')
        ?.getAttribute("data-element-id");
      if (target) {
        onPick(target);
        pick(false);
      }
    }
    doc.body?.classList.add("studio-select");
    doc.addEventListener("click", select, true);
    return () => {
      doc.body?.classList.remove("studio-select");
      doc.removeEventListener("click", select, true);
    };
  }, [picking, loaded, onPick]);
  const src = "/api/sites/" + id + "/" + route;
  const page = Object.keys(pages).find((p) => pages[p] === route);
  return (
    <section className="preview" aria-label="Website preview">
      <div className="bar">
        <label className="selector">
          <Globe2 size={16} />
          <span>{page?.replaceAll("_", " ")}</span>
          <ChevronDown size={15} />
          <select
            aria-label="Preview page"
            value={route}
            onChange={(e) => setRoute(e.target.value)}
          >
            {Object.entries(pages).map(([name, file]) => (
              <option key={name} value={file}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <div className="devices">
          {(
            [
              ["Desktop", Monitor],
              ["Tablet", Tablet],
              ["Phone", Smartphone],
            ] as const
          ).map(([label, Icon]) => (
            <button
              className="icon"
              key={label}
              aria-label={label}
              title={label}
              aria-pressed={device === label}
              onClick={() => setDevice(label)}
            >
              <Icon size={17} />
            </button>
          ))}
        </div>
        <div className="tools">
          {id !== "example" && (
            <button
              className="selectText"
              aria-pressed={picking}
              onClick={() => pick(!picking)}
            >
              {picking ? "Cancel" : "Select text"}
            </button>
          )}
          <button
            className="icon"
            title="Reload preview"
            aria-label="Reload preview"
            onClick={() => refresh((v) => v + 1)}
          >
            <RotateCw size={16} />
          </button>
          <a
            className="icon"
            title="Open preview"
            aria-label="Open preview"
            href={src}
            target="_blank"
            rel="noopener noreferrer"
          >
            <ExternalLink size={17} />
          </a>
        </div>
      </div>
      <div className="stage">
        <iframe
          ref={frame}
          key={version + "-" + revision}
          title="Website preview"
          sandbox="allow-same-origin"
          className={device}
          src={src}
          onLoad={(e) => {
            setLoaded((n) => n + 1);
            const path = e.currentTarget.contentWindow?.location.pathname
              .split("/")
              .pop();
            if (path && Object.values(pages).includes(path)) setRoute(path);
          }}
        />
      </div>
      <footer>
        <PanelsTopLeft size={15} />
        {id === "example"
          ? "Example site · Rupa Bangles"
          : picking
            ? "Click text to edit its style"
            : "Your website"}
        <span>{Object.keys(pages).length} pages</span>
      </footer>
    </section>
  );
}

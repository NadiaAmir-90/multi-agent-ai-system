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
import type { Pages, Edit } from "./client";
export function Preview({
  id,
  pages,
  revision,
  onPick,
  edit,
  onPage,
}: {
  id: string;
  pages: Pages;
  revision: number;
  onPick: (id: string) => void;
  edit?: Edit;
  onPage: (page: string) => void;
}) {
  const [device, setDevice] = useState("Desktop"),
    [route, setRoute] = useState("index.html"),
    [version, refresh] = useState(0);
  const frame = useRef<HTMLIFrameElement>(null);
  const scroll = useRef({route:"", y:0});
  const previous = useRef(revision);
  const destination = edit?.outcome === "applied" && edit.page_id && edit.revision === revision
    ? pages[edit.page_id] : undefined;
  const shown = (previous.current !== revision && destination) || (Object.values(pages).includes(route) ? route : "index.html");
  useEffect(() => {
    previous.current = revision;
    setRoute(shown);
  }, [revision, shown]);
  const [picking, pick] = useState(false),
    [loaded, setLoaded] = useState(0);
  useEffect(() => {
    if (!picking) return;
    const doc = frame.current?.contentDocument;
    if (!doc) return;
    function select(e: MouseEvent) {
      e.preventDefault();
      const target = (e.target as Element)
        ?.closest?.('[data-element-id]')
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
  const src = "/api/sites/" + id + "/" + (revision ? "v/" + revision + "/" : "") + shown;
  const page = Object.keys(pages).find((p) => pages[p] === shown);
  return (
    <section className="preview" aria-label="Website preview">
      <div className="bar">
        <label className="selector">
          <Globe2 size={16} />
          <span>{page?.replaceAll("_", " ")}</span>
          <ChevronDown size={15} />
          <select
            aria-label="Preview page"
            value={shown}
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
              {picking ? "Cancel" : "Select element"}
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
            const win = e.currentTarget.contentWindow;
            const current = Object.keys(pages).find(key => pages[key] === path);
            if (win && path && current) {
              setRoute(path);
              if (id !== "example") onPage(current);
              if (path === scroll.current.route) win.scrollTo(0,scroll.current.y);
              win.addEventListener("scroll", () => {scroll.current = {route:path,y:win.scrollY};});
              if (edit?.outcome === "applied" && edit.revision === revision) {
                const key = edit.targets.at(-1);
                const node = key ? win.document.querySelector('[data-element-id="' + CSS.escape(key) + '"]') : null;
                if (node) {
                  node.scrollIntoView({block:"nearest"});
                  node.animate([{outline:"3px solid #138b79"}, {outline:"3px solid transparent"}],1800);
                }
              }
            }
          }}
        />
      </div>
      <footer>
        <PanelsTopLeft size={15} />
        {id === "example"
          ? "Example site · Rupa Bangles"
          : picking
            ? "Choose text, an image or a section"
            : "Your website"}
        <span>{Object.keys(pages).length} pages</span>
      </footer>
    </section>
  );
}

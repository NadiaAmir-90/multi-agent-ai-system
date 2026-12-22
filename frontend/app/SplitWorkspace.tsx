import { useEffect, useRef, useState, type ReactNode } from "react";
import { GripVertical } from "lucide-react";

const storageKey = "loom-chat-width";
const minChat = 320;
const minPreview = 432;
const dividerWidth = 12;

function defaultWidth(total: number) {
  return total <= 1050 ? 330 : Math.max(350, Math.min(444, total * 0.295));
}

type Props = {
  className: string;
  children: [ReactNode, ReactNode];
};

export function SplitWorkspace({ className, children: [chat, preview] }: Props) {
  const workspace = useRef<HTMLDivElement>(null);
  const drag = useRef<{ pointer: number; x: number; width: number } | null>(null);
  const [total, setTotal] = useState(0);
  const [preferred, setPreferred] = useState<number | null>(null);
  const [dragging, setDragging] = useState(false);

  useEffect(() => {
    const element = workspace.current!;
    try {
      const saved = Number(localStorage.getItem(storageKey));
      if (Number.isFinite(saved) && saved >= minChat) setPreferred(saved);
    } catch {
      // Resizing also works without persistent browser storage.
    }
    const observer = new ResizeObserver(([entry]) => {
      setTotal(Math.floor(entry.contentRect.width));
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const maxChat = Math.max(minChat, total - minPreview - dividerWidth);
  const clamp = (value: number) =>
    Math.round(Math.min(maxChat, Math.max(minChat, value)));
  const width = clamp(preferred ?? defaultWidth(total));

  function commit(value: number | null) {
    setPreferred(value);
    try {
      if (value === null) localStorage.removeItem(storageKey);
      else localStorage.setItem(storageKey, String(value));
    } catch {
      // The width will still last until the next reload.
    }
  }

  function finish(pointer: number) {
    const start = drag.current;
    if (!start || pointer !== start.pointer) return;
    drag.current = null;
    setDragging(false);
    if (start.width !== width) commit(width);
  }

  return (
    <div
      ref={workspace}
      className={className + (dragging ? " resizing" : "")}
      style={total ? { gridTemplateColumns: `${width}px ${dividerWidth}px minmax(0, 1fr)` } : undefined}
    >
      {chat}
      <div
        className="splitter"
        role="separator"
        tabIndex={0}
        aria-label="Resize chat and website preview"
        aria-controls="builder-chat"
        aria-orientation="vertical"
        aria-valuemin={minChat}
        aria-valuemax={maxChat}
        aria-valuenow={width}
        aria-valuetext={`Chat width ${width} pixels`}
        aria-description="Use left and right arrows to resize. Press Enter to reset."
        title="Drag to resize · Double-click to reset"
        onPointerDown={(event) => {
          if (!event.isPrimary || event.button !== 0 || drag.current) return;
          event.currentTarget.setPointerCapture(event.pointerId);
          drag.current = { pointer: event.pointerId, x: event.clientX, width };
          setDragging(true);
        }}
        onPointerMove={(event) => {
          const start = drag.current;
          if (start?.pointer === event.pointerId) {
            setPreferred(clamp(start.width + event.clientX - start.x));
          }
        }}
        onPointerUp={(event) => finish(event.pointerId)}
        onPointerCancel={(event) => finish(event.pointerId)}
        onLostPointerCapture={(event) => finish(event.pointerId)}
        onDoubleClick={() => commit(null)}
        onKeyDown={(event) => {
          const step = event.shiftKey ? 50 : 10;
          switch (event.key) {
            case "ArrowLeft": commit(clamp(width - step)); break;
            case "ArrowRight": commit(clamp(width + step)); break;
            case "Home": commit(minChat); break;
            case "End": commit(maxChat); break;
            case "Enter": commit(null); break;
            default: return;
          }
          event.preventDefault();
        }}
      >
        <span><GripVertical size={15} aria-hidden="true" /></span>
      </div>
      {preview}
    </div>
  );
}

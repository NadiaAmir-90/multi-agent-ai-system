"use client";
import { useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  ArrowUpRight,
  Check,
  Download,
  Plus,
  LoaderCircle,
  MessagesSquare,
  PanelRight,
  Layers,
  Flower2,
  Coffee,
  Gem,
  Eye,
} from "lucide-react";
import { api, type Session, type Job, type Brand, type Edit } from "./client";
import { Preview } from "./Preview";
import { SplitWorkspace } from "./SplitWorkspace";

const examples = [
  {
    name: "Jewelry boutique",
    icon: Gem,
    prompt:
      "Build a website for Rupa Bangles, a jewelry boutique in Dhaka. We make handcrafted bangles that pair traditional details with everyday style.",
  },
  {
    name: "Local café",
    icon: Coffee,
    prompt:
      "Name: Patio Coffee | Niche: Neighborhood café | Description: We serve small-batch coffee and fresh pastries in Sylhet. Highlight our menu and story.",
  },
  {
    name: "Flower studio",
    icon: Flower2,
    prompt:
      "Name: Petal House | Niche: Floral design | Description: We create seasonal bouquets and wedding flowers in Dhaka. Showcase our arrangements and contact details.",
  },
];
function Review({
  brand,
  approve,
  disabled,
}: {
  brand: Brand;
  approve: () => void;
  disabled: boolean;
}) {
  return (
    <div className="review">
      <div className="kicker">Brand review</div>
      <h3>{brand.brand_name}</h3>
      <p>{brand.tagline}</p>
      <div className="colors">
        {brand.color_palette
          .filter((c) => /^#[0-9a-f]{6}$/i.test(c.hex_code))
          .map((c, i) => (
            <div
              key={i}
              style={{ backgroundColor: c.hex_code }}
              title={c.name + " " + c.hex_code}
            />
          ))}
      </div>
      <p>
        {brand.typography.heading_font} · {brand.typography.body_font}
      </p>
      <details>
        <summary>Full guidelines</summary>
        {Object.entries(brand).map(([key, value]) => (
          <div key={key} className="entry">
            <b>{key.replaceAll("_", " ")}</b>
            <br />
            {key === "color_palette"
              ? brand.color_palette
                  .map((c) => c.name + " " + c.hex_code)
                  .join(", ")
              : Array.isArray(value)
                ? value.join(", ")
                : typeof value === "object"
                  ? Object.values(value).join(", ")
                  : String(value)}
          </div>
        ))}
      </details>
      <button className="solid" disabled={disabled} onClick={approve}>
        <Check size={16} />
        Approve and build
      </button>
    </div>
  );
}
export default function Studio() {
  const [session, setSession] = useState<Session>(),
    [job, setJob] = useState<Job>(),
    [text, setText] = useState(""),
    [error, setError] = useState(""),
    [sending, setSending] = useState(false);
  const [tab, setTab] = useState("Chat"),
    [focus, setFocus] = useState(false);
  const [target, choose] = useState("");
  const [activePage, setPage] = useState("");
  const retry = useRef<{data:string; id:string} | null>(null);
  const editing = job?.edit?.outcome === "pending";
  const input = useRef<HTMLTextAreaElement>(null),
    end = useRef<HTMLDivElement>(null);
  const ready = job?.status === "ready",
    running = job?.status === "running",
    review = job?.status === "review";
  const canType =
    !!session &&
    !sending &&
    !editing && (!job || review || job.status === "clarify" || ready);
  const demo = session?.mode === "demo";
  useEffect(() => {
    let active = true;
    async function initialize() {
      const s = await api<Session>("session");
      const id = localStorage.getItem("loom-" + s.mode);
      if (id && /^[0-9a-f]{32}$/.test(id)) {
        try {
          const saved = await api<Job>("projects/" + id);
          if (active) setJob(saved);
        } catch {
          if (active)
            setError(
              "Could not restore the last project. Check your connection and refresh.",
            );
        }
      }
      if (active) {
        setSession(s);
        setFocus(new URLSearchParams(location.search).has("chat") && !id);
      }
    }
    initialize().catch(() =>
      setError("Start the FastAPI server, then refresh this page."),
    );
    return () => {
      active = false;
    };
  }, []);
  useEffect(() => {
    if (!job || (job.status !== "running" && !editing)) return;
    let active = true;
    const poll = async () => {
      try {
        const next = await api<Job>("projects/" + job.id);
        if (active) {
          setJob(next);
          setError("");
        }
      } catch {
        if (active) {
          setError("Connection interrupted. Reconnecting…");
          timer = setTimeout(poll, 2500);
        }
      }
    };
    let timer = setTimeout(poll, 850);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [job, editing]);
  useEffect(() => {
    if (job?.edit?.outcome === "applied") choose("");
  }, [job?.revision]);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
    if (ready) setFocus(false);
  }, [job?.messages.length, job?.status, ready]);
  async function send(
    action = review
      ? text.trim().toLowerCase() === "approve"
        ? "approve"
        : "revise"
      : job
        ? "clarify"
        : "start",
  ) {
    if (
      !session ||
      sending ||
      editing ||
      running ||
      (!text.trim() && !["approve","resume","undo"].includes(action))
    )
      return;
    setSending(true);
    setError("");
    try {
      if (ready) {
        const payload = {
          revision: job.revision, message: action === "undo" ? "Undo the last edit" : text.trim(),
          active_page_id: activePage || undefined,
          selected_element_id: action === "undo" ? undefined : target || undefined,
        };
        const data = JSON.stringify(payload);
        if (retry.current?.data !== data) retry.current = {data, id:crypto.randomUUID()};
        await api<Edit>("projects/" + job.id + "/edit",{...payload, request_id:retry.current.id});
        setJob(await api<Job>("projects/" + job.id));
        retry.current = null;
        if (action !== "undo") setText("");
        return;
      }
      const next = job
          ? await api<Job>("projects/" + job.id + "/reply", {
              revision: job.revision,
              action,
              text:
                action === "approve" || action === "resume" ? "" : text.trim(),
            })
          : await api<Job>("projects", { text: text.trim() });
      setJob(next);
      localStorage.setItem("loom-" + session.mode, next.id);
      setText("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to send.");
    } finally {
      setSending(false);
    }
  }
  function reset() {
    if (
      job &&
      !confirm(
        "Start a new project? This browser will stop showing your current project.",
      )
    )
      return;
    localStorage.removeItem("loom-" + session?.mode);
    setJob(undefined);
    setPage("");
    retry.current = null;
    choose("");
    setText("");
    setError("");
    setTab("Chat");
    input.current?.focus();
  }
  return (
    <main>
      <header>
        <div className="logo">
          <div>
            <Layers size={22} strokeWidth={2.4} />
          </div>
          Loom Studio
        </div>
        <div className="crumb">{job?.brief?.name || "Untitled project"}</div>
        <div className="actions">
          <button
            disabled={running || sending || !session}
            className="outline"
            onClick={reset}
          >
            <Plus size={16} />
            New project
          </button>
          {ready ? (
            <a href={"/api/projects/" + job.id + "/download"} className="solid">
              <Download size={16} />
              Export ZIP
            </a>
          ) : (
            <button
              disabled
              title="Available after website checks pass"
              className="solid"
            >
              <Download size={16} />
              Export ZIP
            </button>
          )}
        </div>
      </header>
      {ready && <nav className="tabs">
        {["Chat", "Preview"].map((t) => (
          <button
            key={t}
            aria-pressed={tab === t}
            onClick={() => {
              setTab(t);
              setFocus(false);
            }}
          >
            {t}
          </button>
        ))}
      </nav>}
      <SplitWorkspace className={"workspace " + (ready ? tab : "Chat") + (focus || !ready ? " focus" : "")}>
        <section className="chat" id="builder-chat">
          <div className="chathead">
            <MessagesSquare size={18} />
            Builder chat
            <span className="mode">
              {!session ? "Connecting" : demo ? "Demo mode" : "Live agents"}
            </span>
            <button
              className="icon toggle"
              hidden={!ready}
              disabled={!ready}
              title="Toggle preview"
              aria-label="Toggle preview"
              onClick={() => setFocus(!focus)}
            >
              <PanelRight size={17} />
            </button>
          </div>
          <div className="history">
            {!job ? (
              <div className="intro">
                <div className="mark">
                  <Layers size={25} />
                </div>
                <h1>What are we building?</h1>
                <p>
                  Tell me your business name, niche and what you offer in one
                  message. I’ll draft a brand for you to review before I build
                  your website.
                </p>
                <div className="kicker">Try an example</div>
                {examples.map((x) => (
                  <button
                    className="sample"
                    key={x.name}
                    onClick={() => {
                      setText(x.prompt);
                      input.current?.focus();
                    }}
                  >
                    <x.icon size={17} />
                    {x.name}
                    <ArrowUpRight size={16} />
                  </button>
                ))}
              </div>
            ) : (
              <>
                {job.messages.map((m, i) => (
                  <div className={"message " + m.role} key={i}>
                    {m.role === "assistant" && <Layers size={17} />}
                    <span>{m.text}</span>
                  </div>
                ))}
                {job.plan && (
                  <details className="qa plan">
                    <summary>
                      Build plan ·{" "}
                      {job.plan.filter((t) => t.status === "done").length} of{" "}
                      {job.plan.length} done
                    </summary>
                    {job.plan.map((t) => (
                      <p
                        key={t.agent}
                        title={
                          t.depends_on.length
                            ? "After " + t.depends_on.join(", ")
                            : "First task"
                        }
                      >
                        {t.label}
                        <span className={t.status}>{t.status}</span>
                      </p>
                    ))}
                  </details>
                )}
                {(running || editing || (ready && sending)) && (
                  <div className="working" role="status">
                    <LoaderCircle size={17} className="spin" />
                    {ready ? "Checking your request and keeping the current preview open" : job.phase}…
                  </div>
                )}
                {review && job.brand && (
                  <Review
                    brand={job.brand}
                    approve={() => send("approve")}
                    disabled={sending || !!text.trim()}
                  />
                )}
                {job.qa && (
                  <details className="qa">
                    <summary>
                      Quality checks · {job.qa.errors.length} errors,{" "}
                      {job.qa.warnings.length} warnings
                    </summary>
                    {[...job.qa.errors, ...job.qa.warnings].map((w, i) => (
                      <p key={i}>{w}</p>
                    ))}
                  </details>
                )}
                {job.status === "error" && (
                  <button
                    className="outline"
                    disabled={sending}
                    onClick={() => send("resume")}
                  >
                    Resume build
                  </button>
                )}
                {ready && (
                  <div className="editActions">
                  <button className="outline" disabled={sending || editing}
                    onClick={() => send("undo")}>Undo last edit</button>
                  <button
                    className="outline view"
                    onClick={() => setTab("Preview")}
                  >
                    <Eye size={16} />
                    View website
                  </button>
                  </div>
                )}
                {ready && job.edit && !editing && (
                  <details className="qa">
                    <summary>Revision {job.revision} · {job.edit.outcome} · {job.edit.latency_ms} ms</summary>
                    <p>Retrieval · {job.edit.retrieval}</p>
                    {!!job.edit.evidence.length && <p>Sources · {job.edit.evidence.join(", ")}</p>}
                    {!!job.edit.agents.length && <p>Specialists · {job.edit.agents.join(", ")}</p>}
                    {!!job.edit.changed_files.length && <p>Changed files · {job.edit.changed_files.join(", ")}</p>}
                  </details>
                )}
              </>
            )}
            <div ref={end} />
          </div>
          <div className="bottom">
            {error && (
              <div role="alert">
                {error}{" "}
                <button onClick={() => location.reload()}>Refresh</button>
              </div>
            )}
            {job?.status === "error" ? null : (
              <>
                {ready && target && (
                  <div className="target">
                    <b>{target}</b>
                    <button
                      onClick={() => {
                        choose("");
                        setText("");
                        setError("");
                      }}
                    >
                      Clear
                    </button>
                  </div>
                )}
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    send();
                  }}
                >
                  <textarea
                    aria-label="Message"
                    ref={input}
                    disabled={!canType}
                    maxLength={job ? 2000 : 4000}
                    value={text}
                    placeholder={
                      ready
                        ? editing ? "An edit is in progress…" : "Ask about the site or describe a change…"
                        : running
                          ? "Working on your request…"
                          : review
                            ? "Describe a change to the brand…"
                            : job
                              ? "Add missing details…"
                              : "Describe your business…"
                    }
                    onKeyDown={(e) => {
                      if (
                        e.key === "Enter" &&
                        !e.shiftKey &&
                        !e.nativeEvent.isComposing
                      ) {
                        e.preventDefault();
                        send();
                      }
                    }}
                    onChange={(e) => setText(e.target.value)}
                  />
                  <div className="sendline">
                    <span>
                      {ready
                        ? "Revision " + job.revision
                        : review
                          ? "Send to request changes"
                          : "Shift + Enter for a new line"}
                    </span>
                    <button
                      className="solid send"
                      disabled={!canType || !text.trim()}
                      aria-label="Send message"
                      title="Send message"
                    >
                      <ArrowUp size={20} />
                    </button>
                  </div>
                </form>
                {ready ? (
                  <small>
                    {target ? "Try a new heading, Georgia 48px #195342 or reset." : "Name a page or choose an element in the preview."}
                  </small>
                ) : (
                  demo && (
                    <small>
                      {review
                        ? "Try “dark green”, “sans serif” or “Tagline: Your words”."
                        : "Local templates only. No AI credits used."}
                    </small>
                  )
                )}
              </>
            )}
          </div>
        </section>
        {session && ready ? (
          <Preview
            key={job?.id || "example"}
            id={job?.id || "example"}
            pages={job?.pages || session.pages}
            revision={job?.revision || 0}
            edit={job?.edit}
            onPage={(page) => {
              if (page !== activePage) { setPage(page); choose(""); }
            }}
            onPick={(id) => {
              choose(id);
              setTab("Chat");
              setText("");
              setError("");
              setTimeout(() => input.current?.focus(), 50);
            }}
          />
        ) : (
          <div className="blank">
            <Layers size={34} />
            <h2>{job?.phase || "Opening preview"}</h2>
            <p>
              {review
                ? "Approve the brand in chat to generate your website."
                : job?.status === "error"
                  ? "Check the chat for recovery options."
                  : "Your preview will appear here after the build passes quality checks."}
            </p>
          </div>
        )}
      </SplitWorkspace>
    </main>
  );
}

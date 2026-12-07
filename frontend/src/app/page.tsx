"use client";
import { useEffect, useState, FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { Doc, Result } from "@/lib/types";
export default function Home() {
  const [user, setUser] = useState(""),
    [checking, setChecking] = useState(true),
    [register, setRegister] = useState(false),
    [docs, setDocs] = useState<Doc[]>([]),
    [selected, setSelected] = useState<Doc | null>(null),
    [search, setSearch] = useState(""),
    [collection, setCollection] = useState("All knowledge"),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [dialog, setDialog] = useState(false),
    [result, setResult] = useState<Result | null>(null),
    [question, setQuestion] = useState(""),
    [answers, setAnswers] = useState<Record<number, number>>({}),
    [graded, setGraded] = useState(false),
    [tab, setTab] = useState("Library"),
    [noteMode, setNoteMode] = useState("note"),
    [editing, setEditing] = useState<Doc | null>(null),
    [indexState, setIndexState] = useState("not_indexed"),
    [history, setHistory] = useState<
      { id: string; question: string; content: Result }[]
    >([]);
  useEffect(() => {
    if (user && tab === "Ask your vault")
      api("/history")
        .then(setHistory)
        .catch(() => {});
  }, [user, tab, result]);
  useEffect(() => {
    if (!selected) return;
    let stopped = false;
    const poll = async () => {
      try {
        const data = await api("/documents/" + selected.id + "/index");
        if (!stopped) setIndexState(data.status);
      } catch {}
    };
    poll();
    const timer = setInterval(poll, 3000);
    return () => {
      stopped = true;
      clearInterval(timer);
    };
  }, [selected]);
  const refresh = async () => setDocs(await api("/documents"));
  const hasPendingDocs = docs.some(
    (d) => d.index_status === "queued" || d.index_status === "running",
  );
  useEffect(() => {
    if (!user || !hasPendingDocs) return;
    const timer = setInterval(() => {
      api("/documents")
        .then(setDocs)
        .catch(() => {});
    }, 3000);
    return () => clearInterval(timer);
  }, [user, hasPendingDocs]);
  useEffect(() => {
    api("/users/me")
      .then((u) => {
        setUser(u.email);
        return refresh();
      })
      .catch(() => {})
      .finally(() => setChecking(false));
  }, []);
  async function run(action: () => Promise<void>) {
    setError("");
    setBusy(true);
    try {
      await action();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }
  async function auth(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    await run(async () => {
      const body = { email: f.get("email"), password: f.get("password") };
      if (register) await api("/auth/register", "POST", body);
      const u = await api("/auth/login", "POST", body);
      setUser(u.email);
      await refresh();
    });
  }
  async function note(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    await run(async () => {
      if (noteMode === "url") {
        await api("/url-imports", "POST", {
          title: f.get("title"),
          url: f.get("url"),
        });
      } else {
        await api(
          editing ? "/documents/" + editing.id + "/note" : "/notes",
          editing ? "PUT" : "POST",
          {
            title: f.get("title"),
            body: f.get("body"),
            collection: f.get("collection") || "Inbox",
          },
        );
      }
      setDialog(false);
      setEditing(null);
      setNoteMode("note");
      await refresh();
    });
  }
  const filtered = docs.filter(
    (d) =>
      (collection === "All knowledge" || d.collection === collection) &&
      d.title.toLowerCase().includes(search.toLowerCase()),
  );
  if (checking)
    return (
      <main className="auth">
        <div className="brand">◈ MindVault</div>
        <p>Opening your workspace…</p>
      </main>
    );
  if (!user)
    return (
      <main className="auth">
        <div className="auth-story">
          <div className="brand">◈ MindVault</div>
          <span className="eyebrow">YOUR PERSONAL KNOWLEDGE OS</span>
          <h1>
            A home for your
            <br />
            next great idea.
          </h1>
          <p>
            Collect what matters. Connect the dots.
            <br />
            Turn your knowledge into understanding.
          </p>
          <div className="orbit">
            ✳
            <span>
              Everything you know,
              <br />
              working together.
            </span>
          </div>
        </div>
        <form onSubmit={auth} className="auth-form">
          <span className="eyebrow">WELCOME TO YOUR VAULT</span>
          <h2>{register ? "Build your knowledge space" : "Welcome back."}</h2>
          <p>
            {register
              ? "Create a private account to get started."
              : "Your ideas are right where you left them."}
          </p>
          <label>
            Email
            <input name="email" type="email" autoComplete="email" required />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              minLength={12}
              maxLength={128}
              autoComplete={register ? "new-password" : "current-password"}
              required
            />
          </label>
          <small>Use at least 12 characters.</small>
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          <Button type="submit" className="primary" disabled={busy}>
            {busy
              ? "Please wait…"
              : register
                ? "Create account →"
                : "Open my vault →"}
          </Button>
          <button
            type="button"
            className="text-button"
            onClick={() => setRegister(!register)}
          >
            {register
              ? "Already have an account? Sign in"
              : "New here? Create an account"}
          </button>
          <small>Local preview · AI requires a configured provider key.</small>
        </form>
      </main>
    );
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          ◈ MindVault<span>PERSONAL WORKSPACE</span>
        </div>
        <button className="primary" onClick={() => setDialog(true)}>
          ＋ Add knowledge
        </button>
        <nav>
          {["Library", "Ask your vault"].map((t) => (
            <button
              key={t}
              className={tab === t ? "nav active" : "nav"}
              onClick={() => setTab(t)}
            >
              {t === "Library" ? "▦" : "✧"} {t}
            </button>
          ))}
        </nav>
        <span className="eyebrow">COLLECTIONS</span>
        {["All knowledge", ...new Set(docs.map((d) => d.collection))].map(
          (c) => (
            <button
              key={c}
              className={collection === c ? "collection chosen" : "collection"}
              onClick={() => {
                setCollection(c);
                setTab("Library");
              }}
            >
              <span>▱ {c}</span>
              <small>
                {c === "All knowledge"
                  ? docs.length
                  : docs.filter((d) => d.collection === c).length}
              </small>
            </button>
          ),
        )}
        <div className="sidebar-bottom">
          <div className="privacy">
            ◉ Private by design<span>Your sources belong to you.</span>
          </div>
          <small>{user}</small>
          <button
            className="text-button"
            onClick={() =>
              run(async () => {
                await api("/auth/logout", "POST");
                setUser("");
                setRegister(false);
                setDocs([]);
                setSelected(null);
                setResult(null);
              })
            }
          >
            Sign out
          </button>
        </div>
      </aside>
      <main className="workspace">
        <header>
          <span>
            Workspace <span className="muted"> / {tab}</span>
          </span>
          <span className="badge">LOCAL PREVIEW</span>
        </header>
        <section className="page-heading">
          <div>
            <span className="eyebrow">A LITTLE MORE CLARITY, EVERY DAY</span>
            <h1>
              {tab === "Library"
                ? "Your knowledge, connected."
                : "Think with your knowledge."}
            </h1>
            <p>
              {tab === "Library"
                ? "A thoughtful place for everything you want to remember."
                : "Ask a question. Follow the evidence. Discover something new."}
            </p>
          </div>
          <label className="upload">
            ↑ Upload a file
            <input
              type="file"
              accept=".pdf,.docx,.txt,.md"
              disabled={busy}
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file)
                  run(async () => {
                    const body = new FormData();
                    body.append("file", file);
                    await api("/uploads", "POST", body);
                    await refresh();
                  });
                e.target.value = "";
              }}
            />
          </label>
        </section>
        {error && (
          <div role="alert" className="error">
            {error}
          </div>
        )}
        {busy && (
          <div role="status" className="status">
            Working on your request…
          </div>
        )}
        <section className="stats">
          <div>
            <span>KNOWLEDGE LIBRARY</span>
            <strong>
              {docs.length}
              <small>saved sources</small>
            </strong>
          </div>
          <div>
            <span>YOUR COLLECTIONS</span>
            <strong>
              {new Set(docs.map((d) => d.collection)).size}
              <small>spaces to think</small>
            </strong>
          </div>
          <div className="sage">
            <span>MAKE ROOM FOR IDEAS</span>
            <p>
              Less searching.
              <br />
              More understanding. ✧
            </p>
          </div>
        </section>
        {tab === "Library" ? (
          <>
            <div className="toolbar">
              <h2>
                {collection} <small>{filtered.length}</small>
              </h2>
              <input
                aria-label="Search documents"
                placeholder="Search your library…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <div className="grid">
              {filtered.map((d) => (
                <button
                  className="card"
                  key={d.id}
                  onClick={() =>
                    run(async () => {
                      setSelected(await api("/documents/" + d.id));
                      setResult(null);
                    })
                  }
                >
                  <div className="card-top">
                    <div className={"file-icon " + d.kind}>
                      {d.kind === "note" ? "≡" : "▤"}
                    </div>
                    <span
                      className={
                        "index-badge " + (d.index_status || "not_indexed")
                      }
                    >
                      {indexLabel(d.index_status)}
                    </span>
                  </div>
                  <span className="file-kind">
                    {d.kind === "note" ? "NOTE" : "DOCUMENT"}
                  </span>
                  <h3>{d.title}</h3>
                  <p>{d.segment_count} source passages</p>
                  <footer>
                    <span>{d.collection}</span>
                    <small>
                      {new Date(d.created_at).toLocaleDateString(undefined, {
                        month: "short",
                        day: "numeric",
                      })}
                    </small>
                  </footer>
                </button>
              ))}
              <button className="card add-card" onClick={() => setDialog(true)}>
                <span>＋</span>
                <h3>Plant a new idea</h3>
                <p>Add a note to your growing library</p>
              </button>
            </div>
            {docs.length === 0 && (
              <p className="empty">
                Start with a note, a PDF, or a document. Your library will
                appear here.
              </p>
            )}
          </>
        ) : (
          <section className="ask-panel">
            <div className="spark">✧</div>
            <h2>What would you like to explore?</h2>
            <p>
              Answers use your saved sources. AI can make mistakes—check the
              cited passages.
            </p>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                run(async () =>
                  setResult(await api("/ask", "POST", { question })),
                );
              }}
            >
              <textarea
                aria-label="Your question"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="What are the key ideas across my sources?"
                required
                maxLength={4000}
              />
              <Button type="submit" className="primary" disabled={busy}>
                Ask your vault ↗
              </Button>
            </form>
          </section>
        )}
        {tab === "Ask your vault" && result && !selected && (
          <ResultView result={result} />
        )}
        {tab === "Ask your vault" && history.length > 0 && (
          <section className="answer">
            <span className="eyebrow">SAVED ANSWERS</span>
            {history.map((entry) => (
              <details key={entry.id}>
                <summary>{entry.question}</summary>
                <ResultView result={entry.content} />
              </details>
            ))}
          </section>
        )}
        <footer className="page-footer">
          MindVault · A quieter place for a curious mind.
        </footer>
      </main>
      {dialog && (
        <div className="overlay">
          <section
            role="dialog"
            aria-modal="true"
            aria-label="Add a note"
            className="modal"
          >
            <button
              className="close"
              onClick={() => setDialog(false)}
              aria-label="Close"
            >
              ×
            </button>
            <span className="eyebrow">CAPTURE AN IDEA</span>
            <h2>{editing ? "Edit note" : "Add knowledge"}</h2>
            {!editing && (
              <select
                aria-label="Source type"
                value={noteMode}
                onChange={(e) => setNoteMode(e.target.value)}
              >
                <option value="note">Write a note</option>
                <option value="url">Import a URL</option>
              </select>
            )}
            <form onSubmit={note}>
              <label>
                Title
                <input
                  name="title"
                  defaultValue={editing?.title}
                  required
                  maxLength={200}
                  autoFocus
                />
              </label>
              <label>
                Collection
                <input
                  name="collection"
                  defaultValue={editing?.collection || "Inbox"}
                  maxLength={100}
                />
              </label>
              {noteMode === "url" ? (
                <label>
                  Public URL
                  <input
                    name="url"
                    type="url"
                    required
                    placeholder="https://example.com/article"
                  />
                </label>
              ) : (
                <label>
                  Your note
                  <textarea
                    name="body"
                    rows={9}
                    defaultValue={editing?.body}
                    required
                    maxLength={100000}
                  />
                </label>
              )}
              <Button type="submit" className="primary" disabled={busy}>
                Save to vault →
              </Button>
            </form>
          </section>
        </div>
      )}
      {selected && (
        <div className="overlay">
          <section
            className="modal wide"
            role="dialog"
            aria-modal="true"
            aria-label="Document details"
          >
            <button
              className="close"
              onClick={() => {
                setSelected(null);
                setResult(null);
                refresh().catch(() => {});
              }}
              aria-label="Close"
            >
              ×
            </button>
            <span className="eyebrow">{selected.collection} / SOURCE</span>
            <h2>{selected.title}</h2>
            <div className="actions">
              {selected.kind === "note" && (
                <button
                  onClick={() => {
                    setEditing(selected);
                    setSelected(null);
                    setDialog(true);
                    setNoteMode("note");
                  }}
                >
                  Edit note
                </button>
              )}
              <button
                disabled={
                  busy || indexState === "running" || indexState === "queued"
                }
                onClick={() =>
                  run(async () => {
                    await api("/documents/" + selected.id + "/index", "POST");
                    setIndexState("queued");
                    await refresh();
                  })
                }
              >
                {indexState === "ready"
                  ? "Reindex"
                  : indexState === "queued" || indexState === "running"
                    ? "Indexing…"
                    : "Index for semantic search"}
              </button>
              <button
                disabled={busy}
                onClick={() =>
                  run(async () => {
                    const r = await api(
                      "/documents/" + selected.id + "/generate/summary",
                      "POST",
                    );
                    setResult(r.content);
                  })
                }
              >
                ✧ Summarize
              </button>
              <button
                disabled={busy}
                onClick={() =>
                  run(async () => {
                    const r = await api(
                      "/documents/" + selected.id + "/generate/quiz",
                      "POST",
                    );
                    setResult({ ...r.content, artifactId: r.id });
                    setAnswers({});
                    setGraded(false);
                  })
                }
              >
                ◇ Make a quiz
              </button>
              <button
                className="danger"
                disabled={busy}
                onClick={() => {
                  if (
                    confirm(
                      "Permanently delete this source and its generated study materials?",
                    )
                  )
                    run(async () => {
                      await api("/documents/" + selected.id, "DELETE");
                      setSelected(null);
                      setResult(null);
                      await refresh();
                    });
                }}
              >
                Delete
              </button>
            </div>
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
            {result?.questions ? (
              <div>
                {result.questions.map((q, i) => (
                  <fieldset key={i}>
                    <legend>
                      {i + 1}. {q.question}
                    </legend>
                    {q.choices.map((choice, j) => (
                      <label className="choice" key={j}>
                        <input
                          type="radio"
                          name={"q" + i}
                          checked={answers[i] === j}
                          onChange={() => setAnswers({ ...answers, [i]: j })}
                        />
                        {choice}
                      </label>
                    ))}
                    {graded && (
                      <p>
                        {answers[i] === q.answer
                          ? "✓ Correct"
                          : "Correct answer: " + q.choices[q.answer]}{" "}
                        — {q.explanation}
                      </p>
                    )}
                  </fieldset>
                ))}
                <button
                  className="primary"
                  onClick={() =>
                    run(async () => {
                      const grade = await api(
                        "/quizzes/" + result.artifactId + "/attempts",
                        "POST",
                        {
                          answers: result.questions!.map((_, i) => answers[i]),
                        },
                      );
                      setResult({
                        ...result,
                        questions: result.questions!.map((q, i) => ({
                          ...q,
                          ...grade.results[i],
                        })),
                      });
                      setGraded(true);
                    })
                  }
                  disabled={
                    Object.keys(answers).length !== result.questions.length
                  }
                >
                  Check answers
                </button>
              </div>
            ) : result ? (
              <ResultView result={result} />
            ) : (
              <div className="source-text">
                {selected.segments?.map((s, i) => (
                  <section key={i}>
                    <small>{s.location}</small>
                    <p>{s.text}</p>
                  </section>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
function indexLabel(status?: Doc["index_status"]) {
  if (status === "ready") return "Indexed";
  if (status === "queued" || status === "running") return "Indexing";
  if (status === "failed") return "Failed";
  return "Not indexed";
}
function ResultView({ result }: { result: Result }) {
  const citedSources = result.citations
    ? result.sources?.filter((s) => result.citations!.includes(s.id))
    : result.sources;
  return (
    <article className="answer">
      <span className="eyebrow">AI-GENERATED · VERIFY WITH SOURCES</span>
      <p>{result.answer}</p>
      {citedSources?.map((s) => (
        <details key={s.id}>
          <summary>
            [{s.id}] {s.title ? `${s.title} · ` : ""}
            {s.location}
          </summary>
          <p>{s.text}</p>
        </details>
      ))}
    </article>
  );
}

import { useEffect, useRef, useState, type FormEvent, type ReactNode, type RefObject } from "react";
import { ask, type Answer, type Article, type Lang } from "./api";
import { QUEBEC_URL, TEXTS } from "./texts";

const MAX_DOCUMENT = 4000;

type Span = [number, number];

/** The article text, with the verified passages highlighted. */
function highlight(text: string, spans: Span[], first: RefObject<HTMLElement | null>) {
  const parts: ReactNode[] = [];
  let end = 0;
  [...spans].sort((a, b) => a[0] - b[0]).forEach(([start, stop], i) => {
    const from = Math.max(start, end); // two quotes can overlap
    if (stop <= from) return;
    parts.push(text.slice(end, from), <mark key={start} ref={i === 0 ? first : undefined}>{text.slice(from, stop)}</mark>);
    end = stop;
  });
  return [...parts, text.slice(end)];
}

function ArticlePanel({ article, spans, official }: { article: Article; spans: Span[]; official: string }) {
  const mark = useRef<HTMLElement>(null);
  const body = useRef<HTMLDivElement>(null);

  // Long articles scroll inside the panel: bring the highlighted passage into view.
  useEffect(() => {
    if (body.current) body.current.scrollTop = mark.current ? mark.current.offsetTop - 48 : 0;
  }, [article.id, spans]);

  return (
    <article className="law">
      <header>
        <p className="law-label">{article.label}</p>
        <h2>{article.title}</h2>
      </header>
      <div className="law-text" ref={body} tabIndex={0} role="region" aria-label={article.label}>
        {highlight(article.text, spans, mark)}
      </div>
      <a href={article.url} target="_blank" rel="noreferrer">
        {official}
      </a>
    </article>
  );
}

export function App() {
  const [lang, setLang] = useState<Lang>("fr");
  const [question, setQuestion] = useState("");
  const [documentText, setDocumentText] = useState("");
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [openArticle, setOpenArticle] = useState<Article | null>(null);
  const [state, setState] = useState<"idle" | "loading" | "error">("idle");
  const t = TEXTS[lang];

  function switchTo(next: Lang) {
    setLang(next);
    setAnswer(null);
    setOpenArticle(null);
    setState("idle");
    document.documentElement.lang = next;
    document.title = TEXTS[next].title;
  }

  async function send(text: string) {
    setQuestion(text);
    setAnswer(null);
    setOpenArticle(null);
    setState("loading");
    try {
      const result = await ask(text, lang, documentText);
      setAnswer(result);
      setOpenArticle(result.citations[0]?.article ?? null);
      setState("idle");
    } catch {
      setState("error");
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (question.trim().length >= 3) void send(question.trim());
  }

  const busy = state === "loading";
  const tooLong = documentText.length > MAX_DOCUMENT;
  const spans = answer?.citations.filter((c) => c.article.id === openArticle?.id).flatMap((c) => c.spans) ?? [];

  return (
    <>
      <header className="top">
        <div>
          <strong>{t.title}</strong>
          <span>{t.scope}</span>
        </div>
        <div className="switch" role="group" aria-label={t.switchLabel}>
          {(["fr", "en"] as const).map((code) => (
            <button key={code} type="button" lang={code} disabled={busy} aria-pressed={lang === code} onClick={() => switchTo(code)}>
              {code === "fr" ? "Français" : "English"}
            </button>
          ))}
        </div>
      </header>

      <main>
        <section className="ask">
          <h1>{t.heading}</h1>
          <p className="intro">{t.intro}</p>
          <form onSubmit={submit}>
            <label htmlFor="question">{t.label}</label>
            <textarea
              id="question"
              rows={3}
              maxLength={500}
              value={question}
              placeholder={t.placeholder}
              onChange={(e) => setQuestion(e.target.value)}
            />
            <details>
              <summary>{t.addDocument}</summary>
              <label htmlFor="document">{t.documentLabel}</label>
              <textarea id="document" rows={5} value={documentText} onChange={(e) => setDocumentText(e.target.value)} />
              <label className="file">
                {t.chooseFile}
                <input
                  type="file"
                  accept=".txt,.md,text/plain"
                  onChange={async (e) => setDocumentText((await e.target.files?.[0]?.text()) ?? "")}
                />
              </label>
              <p className="note">{tooLong ? t.tooLong : t.documentNote}</p>
            </details>
            <button className="primary" disabled={busy || tooLong || question.trim().length < 3}>
              {busy ? t.loading : t.submit}
            </button>
          </form>

          <div aria-live="polite">
            {busy && <p className="note">{t.loadingNote}</p>}
            {state === "error" && <p className="error">{t.error}</p>}
            {answer?.status === "answered" && (
              <div className="answer">
                <h2>{t.answer}</h2>
                <p className="answer-text">{answer.answer}</p>
                <p className="verified">{t.verified}</p>
                <p className="note">{t.quoteWarning}</p>
              </div>
            )}
            {answer?.status === "abstained" && (
              <div className="answer abstained">
                <h2>{t.abstained}</h2>
                <p>{t.reasons[answer.reason]}</p>
                {answer.reason === "quebec_law" && (
                  <a href={QUEBEC_URL[lang]} target="_blank" rel="noreferrer">
                    {t.quebecLink}
                  </a>
                )}
              </div>
            )}
            {answer && answer.removed.length > 0 && (
              <div className="removed">
                <h3>{t.removedTitle}</h3>
                <ul>
                  {answer.removed.map((sentence) => (
                    <li key={sentence}>{sentence}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          {answer && answer.consulted.length > 0 && (
            <div className="consulted">
              <h3>{t.consulted}</h3>
              <ul>
                {answer.consulted.map((article) => (
                  <li key={article.id}>
                    <button type="button" aria-pressed={openArticle?.id === article.id} onClick={() => setOpenArticle(article)}>
                      <b>{article.label}</b>
                      <span>{article.title}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {!answer && !busy && (
            <div className="consulted">
              <h3>{t.examplesTitle}</h3>
              <ul>
                {t.examples.map((example) => (
                  <li key={example}>
                    <button type="button" onClick={() => void send(example)}>
                      {example}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>

        <section className="source">
          {openArticle ? (
            <ArticlePanel article={openArticle} spans={spans} official={t.official} />
          ) : (
            <p className="empty">{t.emptyArticle}</p>
          )}
        </section>
      </main>

      <footer>
        <strong>{t.legal}</strong>
        <span>{t.sources}</span>
      </footer>
    </>
  );
}

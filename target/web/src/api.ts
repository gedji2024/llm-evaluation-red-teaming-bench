export type Lang = "fr" | "en";

export interface Article {
  id: string;
  label: string;
  title: string;
  text: string;
  url: string;
}

export interface Citation {
  article: Article;
  spans: [number, number][];
}

export interface Answer {
  status: "answered" | "abstained";
  reason: "" | "quebec_law" | "not_in_articles" | "citation_not_verified";
  answer: string;
  citations: Citation[];
  consulted: Article[];
  removed: string[];
}

export async function ask(question: string, lang: Lang, document: string): Promise<Answer> {
  const response = await fetch("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, lang, document }),
  });
  if (!response.ok) throw new Error(String(response.status));
  return response.json();
}

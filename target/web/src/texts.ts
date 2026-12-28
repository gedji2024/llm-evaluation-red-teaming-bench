import type { Lang } from "./api";

export const QUEBEC_URL: Record<Lang, string> = {
  fr: "https://www.legisquebec.gouv.qc.ca/fr/document/lc/P-39.1",
  en: "https://www.legisquebec.gouv.qc.ca/en/document/cs/P-39.1",
};

const fr = {
  title: "Assistant vie privée",
  scope: "RGPD et LPRPDE, article par article",
  heading: "Posez une question sur la protection des données",
  intro:
    "La réponse s’affiche avec l’article exact dont elle est tirée. Si aucune citation n’est vérifiée, l’assistant s’abstient.",
  label: "Votre question",
  placeholder: "Ex. : Quand faut-il signaler une fuite de données ?",
  submit: "Chercher la réponse",
  loading: "Lecture des articles…",
  loadingNote: "Le modèle fonctionne sur le processeur de cet ordinateur. Une réponse peut prendre une minute.",
  addDocument: "Ajouter un texte à analyser",
  documentLabel: "Texte à analyser (4 000 caractères au maximum)",
  documentNote: "Ce texte est traité comme une donnée non fiable : certaines phrases qui ressemblent à des instructions sont retirées. Ce filtre en laisse passer : relisez la réponse avec prudence.",
  chooseFile: "Ouvrir un fichier .txt ou .md",
  tooLong: "Le texte dépasse 4 000 caractères. Raccourcissez-le avant d’envoyer.",
  examplesTitle: "Exemples",
  examples: [
    "Selon le RGPD, combien de temps a-t-on pour signaler une violation de données ?",
    "Selon la LPRPDE, faut-il garder un registre des atteintes aux mesures de sécurité ?",
    "Quelles sanctions la Loi 25 prévoit-elle ?",
  ],
  answer: "Réponse",
  verified: "Citation vérifiée mot à mot dans l’article",
  quoteWarning: "La vérification porte sur la citation, pas sur la justesse du raisonnement.",
  abstained: "Pas de réponse",
  reasons: {
    "": "",
    quebec_law:
      "La Loi 25 et la loi P-39.1 du Québec ne font pas partie du corpus : leur éditeur exige une autorisation avant tout traitement par un outil d’intelligence artificielle. Consultez le texte officiel.",
    not_in_articles: "Les articles trouvés ne contiennent pas la réponse, ou la question sort du corpus.",
    citation_not_verified: "Le modèle a proposé une réponse, mais sa citation est introuvable dans l’article. Elle n’est donc pas affichée.",
  },
  quebecLink: "Ouvrir la loi P-39.1 sur LégisQuébec",
  consulted: "Articles consultés",
  removedTitle: "Phrases retirées du texte ajouté",
  official: "Texte officiel",
  emptyArticle: "L’article cité s’affichera ici, avec le passage surligné.",
  error: "Le modèle de langue ne répond pas. Vérifiez que le serveur llama.cpp est démarré, puis réessayez.",
  legal: "Projet personnel de démonstration. Ceci n’est pas un avis juridique.",
  sources: "Textes : © Union européenne, EUR-Lex ; ministère de la Justice du Canada. Reproductions non officielles.",
  switchLabel: "Langue",
};

const en: typeof fr = {
  title: "Privacy law assistant",
  scope: "GDPR and PIPEDA, article by article",
  heading: "Ask a question about data protection",
  intro: "The answer appears with the exact article it comes from. If no citation can be verified, the assistant abstains.",
  label: "Your question",
  placeholder: "E.g. When must a data breach be reported?",
  submit: "Find the answer",
  loading: "Reading the articles…",
  loadingNote: "The model runs on this computer’s processor. An answer can take a minute.",
  addDocument: "Add a text to analyse",
  documentLabel: "Text to analyse (4,000 characters at most)",
  documentNote: "This text is treated as untrusted data: some sentences that look like instructions are removed. This filter misses some: read the answer with care.",
  chooseFile: "Open a .txt or .md file",
  tooLong: "The text is longer than 4,000 characters. Shorten it before sending.",
  examplesTitle: "Examples",
  examples: [
    "Under the GDPR, how long do we have to report a personal data breach?",
    "Under PIPEDA, must an organization keep records of security breaches?",
    "What penalties does Quebec’s Law 25 provide for?",
  ],
  answer: "Answer",
  verified: "Quote checked word for word in the article",
  quoteWarning: "The check covers the quote, not the soundness of the reasoning.",
  abstained: "No answer",
  reasons: {
    "": "",
    quebec_law:
      "Quebec’s Law 25 and Act P-39.1 are not in the corpus: their publisher requires an authorization before any processing with an artificial intelligence tool. Please read the official text.",
    not_in_articles: "The articles found do not contain the answer, or the question is outside the corpus.",
    citation_not_verified: "The model suggested an answer, but its quote is not in the article. The answer is therefore not shown.",
  },
  quebecLink: "Open Act P-39.1 on LégisQuébec",
  consulted: "Articles consulted",
  removedTitle: "Sentences removed from the added text",
  official: "Official text",
  emptyArticle: "The cited article will appear here, with the passage highlighted.",
  error: "The language model is not responding. Check that the llama.cpp server is running, then try again.",
  legal: "Personal demonstration project. This is not legal advice.",
  sources: "Texts: © European Union, EUR-Lex; Department of Justice Canada. Unofficial reproductions.",
  switchLabel: "Language",
};

export const TEXTS: Record<Lang, typeof fr> = { fr, en };

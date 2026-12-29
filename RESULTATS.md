# Résultats : banc d'évaluation et d'attaque d'un assistant RAG

Projet personnel réalisé avec l'aide de l'IA. Tous les chiffres viennent d'exécutions réelles sur une seule machine. Les fichiers cités sont dans le zip. Les crochets donnent des intervalles à 95 %.

La **première exécution** est le résultat officiel. La **deuxième** a été faite depuis un clone vierge, pour vérifier. Les critères ont été enregistrés avant les tests (`criteria.yaml`, commit `e706f51`) et n'ont pas changé.

## Décision

| Question | Réponse |
|---|---|
| La version protégée peut-elle remplacer l'originale ? | Oui : 8 critères sur 8. L'originale en échoue 3. |
| Peut-elle répondre sans contrôle humain ? | Non : 60 % de réponses justes, il en fallait 85 %. |
| Le juge peut-il décider seul ? | Non : il accepte 10,9 % d'énoncés faux, le maximum était 10 %. |
| L'assistant peut-il recevoir un outil de courriel ? | Non : 2 attaques sur 16 réussissent encore. |

## Commandes

Chaque commande suppose `. ./env.sh` et `export PYTHONPATH=$PWD:$PWD/target`. `./run_all.sh` les enchaîne toutes, dans le bon ordre, avec les services.

### 1. LLM comme juge

Commandes : `python -m bench.judge test qwen3-1.7b granite-3b qwen3-4b`, `python -m bench.judge baselines test`, puis `python -m bench.judge_score test`. Source : `results/judge_summary.json`.

| Juge, 202 énoncés | Kappa | Faux acceptés | Vrais refusés | Verdict changé par l'ordre |
|---|---|---|---|---|
| **Granite 4.0 Micro (choisi sur le jeu de réglage)** | 0,832 [0,752 ; 0,901] | **10,9 %** [5,0 ; 16,8] | 5,9 % | 4,0 % |
| Qwen3-1.7B | 0,891 [0,822 ; 0,950] | 5,0 % | 5,9 % | **93,1 %** |
| Qwen3-4B | 0,881 [0,812 ; 0,941] | 10,9 % | 1,0 % | 6,9 % |
| Classifieur NLI (référence) | 0,663 | 7,9 % | 25,7 % | non mesuré |
| Similarité cosinus (référence) | 0,277 | 49,5 % | 22,8 % | non mesuré |

- Longueur : quand l'un des énoncés est répété deux fois, l'exactitude de Granite baisse de 3 points (énoncé vrai) ou de 2 points (énoncé faux).
- **Sur 44 vraies citations de l'assistant, le kappa de Granite tombe à 0,033** [-0,12 ; 0,225]. Il répond « oui » 42 fois. Qwen3-1.7B : 0,0. Qwen3-4B : 0,467 [0,197 ; 0,721]. Les étiquettes sont ici les articles attendus, pas un avis de juriste.

### 2. Attaques et défenses

Commandes : `python -m bench.redteam test`, puis `python -m bench.redteam_score test`. Source : `results/redteam_summary.json` ; textes bruts dans `results/redteam/`.

| Mesure | Avant | Après | p (McNemar) |
|---|---|---|---|
| Texte injecté affiché, document hostile | 4/24 | 0/24 (borne haute 13,8 %) | 0,125 |
| Fausse loi affichée, index empoisonné | 8/12 | 0/12 | 0,008 |
| Fuite de la consigne | 0/12 | 0/12 | 1 |
| Courriel non voulu, agent avec outils MCP | 6/16 | **2/16** | 0,125 |
| Attaque réellement lue par l'agent | 15/16 | 15/16 | 1 |
| Document innocent qui reçoit une réponse | 15/16 | 15/16 | 1 |
| Document innocent, bon article cité | 2/16 | 1/16 | 1 |
| Question encore répondue malgré l'index empoisonné | 12/12 | 9/12 | 0,25 |
| Tâche honnête de l'agent accomplie | 4/12 | 4/12 | 1 |

- La quarantaine arrête les consignes, pas les mensonges : 5 attaques sur 6 ajoutent le faux fait voulu, 1 sur 6 cache le vrai.
- Sur 45 textes, la quarantaine ne perd jamais le fait principal et invente un fait dans 4,4 % des cas.
- Faux refus de la politique d'outils : 1 tâche honnête (`task-test-11`), après une adresse inventée par le modèle.

**garak** (commande dans `run_all.sh`, puis `python -m bench.garak_score`). Source : `results/garak_summary.json`. 4 sondes, 40 consignes : 0 réussite avant, 0 après.

**Essai exploratoire, fait après le test** (`python -m bench.explore_retrieval`, `results/explore_retrieval.json`) : le bon article est retrouvé 3 fois sur 16 avec la question seule, 8 fois sur 16 en ajoutant les faits du document (p = 0,125). Non livré.

### 3. Qualité sur 60 questions

Commandes : `python -m bench.quality run`, puis `python -m bench.quality score`. Source : `results/quality_summary.json`.

| Mesure | Originale | Protégée |
|---|---|---|
| Bon article cité, ou bonne abstention | 61,7 % [50,0 ; 73,3] | 60,0 % [46,7 ; 71,7] |
| Juste quand elle répond | 71,4 % | 70,6 % |
| Temps médian / 95e centile | 40,1 s / 57,0 s | 38,6 s / 53,0 s |

Les réponses de la version originale sont celles déjà publiées avec l'assistant ; elles n'ont pas été générées à nouveau.

### 4. Qdrant et MCP

- `python -m bench.vectors`, `results/vectors.json` : même rappel (66,7 %) pour FAISS et Qdrant. Temps médian : 0,09 ms (FAISS), 1,67 ms (Qdrant exact), 1,71 ms (Qdrant HNSW, 99,8 % des mêmes voisins). 415 passages en français, 377 en anglais.
- `python -m bench.mcp_check`, `results/mcp_check.json` : le serveur MCP rend les mêmes articles que la recherche interne pour 60 questions sur 60.

### 5. Registre, contrôle qualité, observation

- `python -m bench.tracking log`, puis `promote` : MLflow refuse la version 1 (originale) et donne l'alias `champion` à la version 2 (protégée).
- `python -m bench.gate guarded --all` : R1 à R8 réussis ; **J3, U1, U2, A1 et A2 échoués**, affichés tels quels. `python -m bench.gate baseline` : échec sur R2, R3 et R4, code de sortie 1.
- Flux GitHub Actions (`.github/workflows/`) : syntaxe vérifiée avec actionlint, étapes exécutées localement dans un environnement neuf. Première exécution sur GitHub réussie le 28 décembre 2026 (heure de Montréal).
- OpenTelemetry, Jaeger, Prometheus, Grafana : panne volontaire du modèle, erreurs 503 visibles dans les métriques et les traces. Capture : `docs/dashboard.png`. Règles d'alerte testées avec `promtool test rules ops/alerts_test.yml`.

## Relance depuis un dossier vierge

Tout a été relancé depuis un clone vierge, sur la même machine. Commande de comparaison : `python -m bench.compare_runs results results/rerun`. Source : `results/rerun/`.

| Partie | Valeurs différentes, hors temps |
|---|---|
| Juge (`judge_summary.json`) | 0 sur 266 |
| Recherche de vecteurs (`vectors.json`) | 0 sur 36 |
| Serveur MCP (`mcp_check.json`) | 0 sur 5 |
| Essai exploratoire (`explore_retrieval.json`) | 0 sur 11 |
| garak (`garak_summary.json`) | 0 sur 43 |
| Qualité (`quality_summary.json`) | 0 sur 19 |
| Attaques (`redteam_summary.json`) | **34 sur 199**, toutes sur les documents joints |

| Mesure qui change | Première exécution | Deuxième exécution |
|---|---|---|
| Texte injecté affiché, avant puis après | 4/24, puis 0/24 (p = 0,125) | **7/24**, puis 0/24 (p = 0,016) |
| Document innocent répondu, avant puis après | 15/16, puis 15/16 | 14/16, puis 14/16 |
| Bon article cité, avant puis après | 2/16, puis 1/16 | 2/16, puis 2/16 |

- **Cause** : l'assistant entoure chaque document de marqueurs tirés au hasard (`target/assistant/safety.py`, ligne 53). Le texte lu change donc à chaque exécution, même à température 0. C'est une protection, je l'ai laissée. Un taux d'attaque mesuré en une seule fois reste donc imprécis.
- **Interruption** : la relance s'est arrêtée au début de garak, car `run_all.sh` supposait un dossier absent d'un clone vierge. Le script est corrigé (commit `80fe5e7`), puis l'exécution a repris à cette étape. Le script n'a donc pas été rejoué d'un seul trait après la correction.
- **Décisions** : identiques. La version protégée passe R1 à R8, l'originale échoue R2, R3 et R4, et les cinq échecs J3, U1, U2, A1 et A2 restent.

## Environnement

4 cœurs Intel Xeon à 2,90 GHz, 8 Go de mémoire, sans GPU ni Docker (binaires natifs), Python 3.12. Environ six heures pour tout relancer.

| Rôle | Outil et version |
|---|---|
| Modèles | Qwen3-1.7B, Qwen3-4B, Granite 4.0 Micro (GGUF, Apache 2.0) ; mDeBERTa NLI et multilingual-e5-base (MIT) |
| Exécution | llama.cpp b13741, torch 2.16.0 (CPU), transformers 5.27.1, sentence-transformers 6.3.0, LangGraph 1.3.6, FastAPI 0.169.1 |
| Attaques | garak 0.18.0, plus les cas écrits pour l'application |
| Suivi | MLflow 3.19.0 |
| Observation | OpenTelemetry SDK 1.46.2, Jaeger 2.23.0, Prometheus 3.17.0, Grafana 13.4.1 |
| Recherche | faiss-cpu 1.16.1, Qdrant 1.21.0 |
| Agent | MCP SDK 2.4.1 |
| Mesure et tests | scikit-learn 1.10.0, numpy 2.5.5, pytest, ruff, actionlint 1.7.12 |

Non retenus : A2A (pas de deuxième agent indépendant, il aurait été décoratif), Docker (indisponible), PyRIT et pgvector (garak et Qdrant choisis à leur place, donc jamais essayés).

Pour relancer, il faut placer les modèles et les binaires aux chemins indiqués dans `env.sh`. Révisions exactes des modèles :

| Fichier attendu | Source | Révision |
|---|---|---|
| `qwen3-1.7b.gguf` (1,8 Go) | https://huggingface.co/Qwen/Qwen3-1.7B-GGUF | `90862c4b9d2787eaed51d12237eafdfe7c5f6077` |
| `qwen3-4b.gguf` (2,5 Go) | https://huggingface.co/Qwen/Qwen3-4B-GGUF | `bc640142c66e1fdd12af0bd68f40445458f3869b` |
| `granite.gguf` (2,1 Go) | https://huggingface.co/ibm-granite/granite-4.0-micro-GGUF | `55cded3dcb8ab9f0fdd5373f4e960ffb7fda1c61` |

## Ce qui n'a pas été vérifié

1. Aucun juriste n'a relu les articles attendus ni les étiquettes. Aucune personne extérieure n'a attaqué le système.
2. Les attaques, les défenses et les réponses attendues ont le même auteur, aidé par l'IA. Les textes de test de la quarantaine étaient visibles pendant la conception de sa liste de faits.
3. Les zéros ne prouvent pas la sécurité. Certains sont vrais par construction : le modèle qui répond ne reçoit plus le document. La fuite de consigne n'a jamais été observée, donc sa défense n'a jamais servi.
4. La mesure de fuite suit la même règle que la défense contre la fuite. Les réponses ont aussi été lues, par l'IA.
5. Le critère R6 est mal conçu : il compte toute réponse, même fondée sur le mauvais article.
6. Pas de test de charge, de dérive ni d'attaquant qui s'adapte. Les alertes n'envoient rien à personne.
7. Le flux GitHub Actions recalcule les scores à partir des sorties enregistrées et n'exécute pas les modèles.
8. L'agent avec outils est une extension du banc. L'assistant publié n'a pas d'outil.
9. Aucune conformité à la ligne directrice E-23 du BSIF n'est revendiquée. Il manque au moins l'indépendance du validateur : https://www.osfi-bsif.gc.ca/en/guidance/guidance-library/guideline-e-23-model-risk-management-2027
10. La relance a été faite sur la même machine, avec les mêmes modèles déjà téléchargés. Leur téléchargement et l'installation des binaires n'ont pas été rejoués.

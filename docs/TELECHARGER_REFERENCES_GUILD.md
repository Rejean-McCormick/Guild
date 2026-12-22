# Guild — collecteur de référentiels (v1.0.0)

## Objectif

Acquérir un corpus **candidat** pour définir la guilde professionnelle, en commençant par la guilde médicale hospitalière. Le corpus concerne la culture juste et restaurative, la confidentialité, l'analyse systémique des erreurs, l'évaluation par les pairs, la formation continue, le signalement des incidents, la gouvernance clinique et les systèmes apprenants.

Ce n'est ni un outil clinique, ni un avis juridique, ni un dispositif de surveillance des médecins. Il ne recueille aucun dossier de patient, aucune donnée de médecin et n'envoie pas de données institutionnelles. Les requêtes contiennent exclusivement des termes bibliographiques; ne pas y introduire d'information confidentielle.

## Installation sur Windows

Extraire le contenu du paquet à la racine existante `C:\mycode\Guild` (ne pas écraser de fichier existant non identique). Python 3.10 ou plus récent est nécessaire; aucune bibliothèque à installer.

```powershell
cd C:\mycode\Guild
.\Telecharger-references-Guild.bat --list
.\Telecharger-references-Guild.bat
```

Le lanceur fonctionne depuis un autre répertoire courant également. Variante multiplateforme :

```text
python scripts/download_guild_references.py --help
```

### Commandes utiles

```powershell
# Index des références présélectionnées, sans connexion.
.\Telecharger-references-Guild.bat --offline

# Téléchargements des références officielles préconfigurées, sans Europe PMC.
.\Telecharger-references-Guild.bat --no-discovery

# Cibler les documents québécois.
.\Telecharger-references-Guild.bat qc-governance-law qc-medical-code qc-health-info-law cmq-evaluation-acte

# Un domaine et une recherche plus large (métadonnées + textes OA au format JATS).
.\Telecharger-references-Guild.bat --topic peer-review --per-query 50 --max-articles 30

# Tous les thèmes, métadonnées seulement.
.\Telecharger-references-Guild.bat --no-download

# Ajouter une requête personnalisée.
.\Telecharger-references-Guild.bat --query '"restorative just culture" AND healthcare'

# Emplacement des données indépendant du dépôt.
.\Telecharger-references-Guild.bat --dest C:\mycode\Guild-References
```

Les identifiants positionnels limitent la sélection au catalogue, sauf requêtes personnalisées explicites. Les thèmes sont répétables. Un échec est consigné, le reste de la collecte continue; le code de sortie vaut 1 s'il existe une erreur, 130 en cas d'interruption. Une source inaccessible reste une notice avec erreur; aucun contournement de contrôle d'accès.

## Ce qui est acquis

- **23 références présélectionnées**, dont **11 liens de téléchargement PDF** (CMQ, Excellence en santé Canada, HAS, OMS, Springer OA et textes officiels du Québec).
- Les ouvrages commerciaux (Dekker, Reason, Marder, Edmondson, etc.) restent des notices et des liens vers l'éditeur, jamais des copies piratées.
- **9 requêtes thématiques** modifiables via `scripts/guild_reference_catalog.json`, utilisant l'[API officielle Europe PMC](https://europepmc.org/RestfulWebService). Par défaut : 12 résultats maximum par requête et jusqu'à 18 tentatives de téléchargement de textes intégraux d'articles marqués OA et dotés d'un identifiant PMC. Les textes scientifiques sont récupérés en **XML JATS** via l'API (pas forcément en PDF). Il ne s'agit pas d'une revue systématique exhaustive.
- Une source présélectionnée reflète une référence utile au projet, pas la confirmation que sa version est encore en vigueur. Des liens publics peuvent changer, être soumis à robots.txt ou être temporairement bloqués. Les licences détaillées doivent être vérifiées dans les publications originales.

Thèmes : `just-culture`, `human-factors`, `incident-learning`, `peer-review`, `psychological-safety`, `learning-health`, `governance`, `confidentiality`, `training`, et thèmes utilisés dans le catalogue (`quality`, `accountability`, `disclosure`, `patient-safety`).

## Arborescence des données

```text
Guild/
  Telecharger-references-Guild.bat
  scripts/
    download_guild_references.py
    guild_reference_catalog.json
  docs/
    TELECHARGER_REFERENCES_GUILD.md
  tests/
    test_guild_references.py
  guild-reference-data/           # créé au lancement; données locales
    .gitignore                    # ne pas publier les documents automatiquement
    objects/<préfixe>/<sha256>/document.pdf
    objects/<préfixe>/<sha256>/document.xml
    runs/<date-id>/catalog.json   # manifeste complet, provenance, erreurs
    runs/<date-id>/catalog.csv    # lecture dans Excel (UTF-8 BOM)
    runs/<date-id>/INDEX.md
    latest.json                  # pointeur vers le dernier rapport de collecte
```

Chaque téléchargement est contrôlé, identifié par SHA-256 et conservé sous son empreinte; une révision différente crée un nouvel objet. À la relance, les documents identiques ne sont pas dupliqués, mais la requête HTTP est refaite. Les notices découvertes sont fusionnées lorsque leurs DOI, PMID ou PMCID correspondent; les révisions de livres et les traductions distinctes restent séparées si elles sont identifiables. Les exports sont propres à chaque collecte. Les objets sans reçu de collecte (p. ex. interruption) ne sont pas considérés comme admis. Une collecte partielle reste signalée par le reçu et le code de sortie.

Le JSON conserve notamment URL demandée, URL finale, horodatage UTC, type de contenu, taille, empreinte, indicateurs de version HTTP s'ils sont disponibles, sources et requêtes de découverte, statut et erreurs. Le SHA-256 atteste l'intégrité locale de copie, pas l'authenticité scientifique du contenu.

## Garde-fous et étapes ultérieures

1. **Acquisition** : uniquement des URL configurées ou le service API documentaire, HTTPS, délai par hôte, robots.txt pour les téléchargements sur sites éditeurs, limite de taille et tentatives bornées. Une interdiction n'est pas contournée. Aucun identifiant ni cookie privé.
2. **Revue des droits** : l'accès gratuit n'est pas nécessairement une autorisation de réutilisation commerciale ou de redistribution; conserver les conditions/attributions. Les XML OA contiennent les informations de licence lorsqu'elles sont fournies par l'éditeur. Pas de publication du corpus sans revue explicite.
3. **Revue épistémique** : vérifier sources, date, fiabilité, statut de rétractation (l'indicateur de type de publication ne constitue pas une vérification exhaustive), juridiction et pertinence. Ne pas appliquer automatiquement des normes d'un autre pays au Québec.
4. **Admission** : aucune référence n'est automatiquement normative, recommandée cliniquement ni ajoutée à Kristal. Le format est un manifeste d'acquisition, pas un contrat Kristal adopté.

Le catalogue est extensible; toute nouvelle URL de téléchargement doit provenir d'un éditeur légitime et être autorisée pour cette acquisition. Ne pas ajouter d'agrégateurs de livres non autorisés.

## Tests

```powershell
python -m unittest discover -s tests -v
```

Les tests utilisent des fixtures synthétiques : contrôle PDF/XML, déduplication binaire et bibliographique, absence de réseau en mode hors ligne, relance, gestion d'un échec partiel et interruption. Les sites distants restent indépendants du logiciel.

Validation initiale : 8 tests réussis. Une collecte réelle de vérification a récupéré le PDF du guide du CMQ sur l’évaluation de l’acte et un article Europe PMC OA au format XML. Les autres téléchargements n’ont pas été exécutés en intégralité.

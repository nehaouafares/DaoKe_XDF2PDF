it is WORK 100%
https://www.google.com/url?sa=t&source=web&rct=j&url=https%3A%2F%2Fwusheji.net%2Fexplore%2Fbird%2Fdownload.html&ved=0CBcQjRxqFwoTCPii27aLrpgDFQAAAAAdAAAAABA3&opi=89978449
https://www.doc88.com/
https://reader.doc88.com/
# DocBox XDF → PDF

Convertit les documents DocBox (`.xdf`, ou dossiers du cache `AppData\Local\DocBox\<id>`) en **PDF vectoriel**
(+ texte brut). Le texte reste sélectionnable / recherchable dans le PDF quand la source le permet.

## Utilisation
1. `pip install -r requirements.txt`
2. `python xdf_gui.py` (ou `lancer_gui.bat`)
3. *Ajouter des .xdf…* ou *Ajouter un dossier…* (dossier de document, racine du cache DocBox, ou dossier de .xdf),
   choisir le dossier de sortie, *Convertir*.

### Choisir les pages à convertir
* **Tous les documents** : champ *Pages* (vide = toutes) — ex. `1-5, 8, 10-` (`10-` = de 10 à la fin, `-3` = jusqu'à 3).
* **Un document** : double-clic sur sa colonne *Pages*, bouton *Choisir les pages…* ou clic droit. Le sélecteur
  affiche la liste des pages, une plage à saisir, Tout / Aucune / Inverser et un **aperçu** (image si `pymupdf`
  est installé, texte sinon). Le choix individuel remplace le champ global pour ce document.
* Les numéros sont ceux du document. Un PDF partiel est nommé `… (p. 3-5,47-48).pdf` : il n'écrase pas le PDF complet.

### Ligne de commande
* `python xdf2pdf.py entrée [sortie.pdf] [--pages "1-5,8,10-"]`
* `python xdf_extract.py fichier.xdf [dossier]` : extraction brute (docSrc.xml, .ebt, .swf/.bin).
* Exécutable Windows autonome : `build_exe.bat` (PyInstaller) -> `dist\DocBoxXDF2PDF.exe`.

## Sources abîmées (corrigé)
Certaines pages d'un `.xdf` peuvent avoir une somme de contrôle invalide (CRC du conteneur, Adler32 zlib).
Les outils **n'abandonnent plus** : la page est décodée tout de même et signalée par `⚠` dans le journal et le statut.
Si le contenu SWF de la page est lui-même endommagé (structure invalide), le rendu est partiel : ré-exportez le `.xdf`
depuis DocBox ou utilisez le cache `Local\DocBox`, en général intact.

## Limites
* Seules les pages **présentes dans la source** sont converties (un .xdf n'embarque que les pages déjà chargées).
* **Texte non extractible** : certains documents (ex. ISO 9001:2026) ont des polices sans table Unicode (tous les glyphes
  valent `?`). Le rendu visuel est intact mais il n'y a pas de couche texte ; le `.txt` l'indique.
* Dégradés SWF rendus en aplat ; pas d'animations ni de liens cliquables.

## Format (résumé)
`.xdf` = conteneur `xdf4` (table + entrées : LZMA ou stockage brut). `.ebt` = [en-tête 32 o (+ `YBD`... pour h.ebt)] + zlib
-> fragments SWF (formes, `DefineText2`, polices `DefineFont2/3`, bitmaps).

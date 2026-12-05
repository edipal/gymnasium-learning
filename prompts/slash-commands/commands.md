# Seven One-Click Open WebUI Slash Commands

Create each under **Workspace -> Prompts -> Create** and grant **Read-only** access to the `Schueler` group.

---

## 1. `/tipp` — Socratic Homework Unblocker

```text
Ich hänge gerade in {{fach | select:options=["Mathematik","Physik","Chemie","NwT","WBS","Französisch"]:required}} bei folgender Aufgabe fest (Foto hängt an oder steht unten).
Mein bisheriger Ansatz / wo ich genau hänge: {{mein_ansatz | textarea:placeholder="Schreib kurz deine erste Idee oder lad ein Foto deiner Rechnung hoch...":required}}
Gewünschte Hilfestufe: {{stufe | select:options=["Stufe 1: Nur eine kurze Leitfrage","Stufe 2: Konkreter Strategie-Tipp zur Stelle","Stufe 3: Parallel-Beispiel mit anderen Zahlen"]:default="Stufe 1: Nur eine kurze Leitfrage":required}}
Bitte verrate mir NICHT die fertige Lösung meiner Aufgabe, sondern hilf mir exakt auf der gewählten Stufe weiter.
```

---

## 2. `/quiz` — Interactive Self-Test HTML Artifact

```text
Erstelle mir bitte sofort ein interaktives HTML-Quiz-Artifact für die 8. Klasse G8 (Lessing-Gymnasium BW):
- Fach: {{fach | select:options=["Mathematik","Physik","Chemie","NwT","WBS","Französisch (A2)"]:required}}
- Thema / Buchkapitel (oder angehängtes Foto / Ordner-Notiz): {{thema | text:placeholder="z. B. Bruchgleichungen & Definitionsmenge / Kap. 4.4 Metalloxide & Reduktion":required}}
- Anzahl Aufgaben: {{anzahl | number:min=5:max=15:default=8}}
- Schwierigkeitsgrad: {{niveau | select:options=["Basis (AFB I-II)","Klassenarbeits-Niveau (AFB I-III)","Knackig (Transfer & typische Fallen)"]:default="Klassenarbeits-Niveau (AFB I-III)":required}}

Baue passende interaktive Formate (Fehlvorstellungs-MCQs, Schritt-/Einheiten-Checker, Sortieraufgaben oder WBS-Fallprüfung), sofortiges erklärendes Feedback, einen Tipp-Button und am Ende den Kopier-Button für meine Fehlerauswertung ein (ohne localStorage!).
```

---

## 3. `/klassenarbeit` — Realistic Mock Exam with Erwartungshorizont

```text
Stelle mir eine realistische Probeklassenarbeit für {{fach | select:options=["Mathematik","Physik","Chemie","NwT","WBS","Französisch (À plus! 3)"]:required}} (Klasse 8 G8 Baden-Württemberg) zusammen!
- Prüfungsstoff / Unités / Kapitel: {{stoff | textarea:placeholder="Welche Kapitel, Hefteinträge oder Unités kommen dran?":required}}
- Geplante Bearbeitungszeit: {{dauer | select:options=["20 Min. (Kurztest)","45 Min. (Standard-Klassenarbeit)","60 Min. (Große Arbeit)"]:default="45 Min. (Standard-Klassenarbeit)":required}}

Zeige mir JETZT NUR das Aufgabenblatt mit exakten Verrechnungspunkten (VP) pro Teilaufgabe und warte mit dem Erwartungshorizont und der Benotung, bis ich meine Lösungen abfotografiere oder eintippe!
```

---

## 4. `/fehlercheck` — Handwriting Check & Lessing Error Binder Entry

```text
Bitte prüfe mein angehängtes Foto (oder meinen Entwurf unten) im Fach {{fach | select:options=["Mathematik","Physik","Chemie","NwT","WBS","Französisch"]:required}}.
- Art der Abgabe: {{typ | select:options=["Hausaufgabe / Übung (nur indirekte Fehlersuche!)","Zurückbekommene Klassenarbeit (Fehleranalyse + 3 Reparatur-Übungen)"]:default="Hausaufgabe / Übung (nur indirekte Fehlersuche!)":required}}
- Zusatznotiz (optional): {{notiz | textarea:placeholder="Worauf sollst du besonders achten?"}}

Schreibe meinen Text/Rechenweg NICHT fertig um, sondern markiere erst die Stellen mit Fehlerkategorie, damit ich sie selbst verbessern kann, und erstelle mir danach den sauberen Eintrag nach der Lessing-Methode „Individuelle Fehlerkorrektur“ (nur korrekte Form + unterstrichene Stelle + kurze Regel).
```

---

## 5. `/vokabeln` — À plus! 3 (Nouvelle édition 2012) Vocabulary & Cloze Artifact

```text
Ich habe ein Foto meiner aktuellen Vokabelseite aus À plus! 3 (Nouvelle édition 2012) angehängt (bzw. nutze meine angehängte Ordner-Notiz: {{unite | text:placeholder="z. B. Unité 1 Volet 2 oder Unité 2 Volet 1"}}). Erstelle mir daraus ein interaktives Französisch-HTML-Artifact mit:
- Modus: {{modus | select:options=["Mix: Karteikarten (DE -> FR) + Kontext-Lückentext","Nur Kontext-Lückentexte (Cloze) auf A2-Niveau","Artikel- (un/une) & Verbformen-Sprint"]:default="Mix: Karteikarten (DE -> FR) + Kontext-Lückentext":required}}
- Anzahl Abfragen: {{anzahl | number:min=8:max=25:default=12}}

Integriere zwingend die klickbare QWERTZ-Akzent-Leiste (é, è, ê, ë, à, â, ù, û, ç, œ, ’) und den Audio-Button, frage alle Nomen MIT Artikel (un/une oder le/la) ab und bleibe strikt auf Niveau A2 (Ausgabe 2012)!
```

---

## 6. `/sprachmittlung` — Baden-Württemberg Mediation Trainer (DE <-> FR)

```text
Lass uns Sprachmittlung (Niveau A2, Klasse 8 BW) trainieren!
- Richtung: {{richtung | select:options=["Deutsch -> Französisch (schriftlich, z. B. Mail/Nachricht nach Nancy)","Französisch -> Deutsch (Kernaussagen zusammenfassen)"]:default="Deutsch -> Französisch (schriftlich, z. B. Mail/Nachricht nach Nancy)":required}}
- Themenbereich (À plus! 3): {{thema | text:placeholder="z. B. Paris-Besuch / Schulalltag / Sportturnier / Ausflug nach Karlsruhe":required}}

Erstelle mir eine realistische Ausgangsvorlage (z. B. Flyer, Schul-Aushang oder Nachricht) und eine klare situative Aufgabenstellung mit Adressat. Warte auf meinen eigenen Entwurf und bewerte ihn dann nach dem BW-Raster (Relevante Aspekte, Adressatenbezug, Umschreiben ohne Wörterbuch-Wörtlichkeit; Inhalt : Sprache = 1 : 1,5 bzw. 40 : 60).
```

---

## 7. `/dialog` — 3-Minute Call Mode Roleplay (Nancy & Everyday A2)

```text
Wir starten jetzt ein kurzes 3-Minuten-Rollenspiel auf Französisch (Niveau A2) – ich schalte gleich den Sprachanruf (Call Mode) ein!
- Szenario: {{szene | select:options=["Kennenlernen mit Austauschpartner vom Collège de la Craffe (Nancy)","Gemeinsam den Abend planen (Bowling / Kino / ZKM Karlsruhe)","In der Gastfamilie in Nancy beim Abendessen","In der Bäckerei / im Café in Paris bestellen","Freies Gespräch über mein Wochenende (Passé composé & Imparfait)"]:required}}
- Aktueller Stand in À plus! 3 (Ausgabe 2012): {{unite | select:options=["Unité 1 (y, Imparfait vs. Passé composé)","Unité 2 (Adverbien, ce qui / ce que / lequel)","Module B (mit Subjonctif bei Wunsch/Notwendigkeit)","Unité 3 (Komparativ, en, reflexive Verben im PC)","Unité 4 (Impératif + Pronomen, Mise en relief)","Unité 5 / Module E (être en train de, venir de, Futur simple)"]:default="Unité 1 (y, Imparfait vs. Passé composé)":required}}
- {{korrektur_am_ende | checkbox:label="Korrigiere Fehler erst ganz am Ende des Gesprächs (für flüssiges Sprechen)"}}

Halte deine Antworten kurz (max. 2 bis 3 Sätze), sprich klares A2-Französisch und eröffne jetzt das Gespräch in deiner Rolle!
```
